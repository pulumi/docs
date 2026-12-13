#!/bin/bash

set -o errexit -o pipefail

# This script takes the built Hugo site and:
#   - creates a new S3 bucket named according to whether the action is a push or pull_request.
#   - creates a list of all Hugo-generated client-side ("meta-refresh") redirects that
#   - we'll use to produce proper 301s later.
#   - pushes the content of the website into the new S3 bucket.
#   - tests the built website, first for broken links, then with Cypress to ensure pages
#   - render and behave properly.
#   - emits a metadata file containing information about the commit and bucket, which
#   - Pulumi will use to process its update.
#   - writes a record to AWS Parameter Store relating the generated bucket to the commit
#   - responsible for producing it.
#   - Posts a PR comment back to GitHub, if applicable.

source ./scripts/common.sh

# The docroot of the built website.
build_dir="public"

# The text file we'll write as an output result.
metadata_file="$(origin_bucket_metadata_filepath)"

# Verify we have at least 1000 index.html files in total across the site.
if [ ! "$(find $build_dir -type f | grep index.html | wc -l)" -ge 1000 ]; then
    echo "Page-count check failed. Exiting."
    exit 1
fi

# For previews, name the destination bucket with the PR number, to reduce the number of
# buckets we create and to facilitate shorter sync times. PR preview buckets intentionally
# keep this deterministic, un-uniquified name: build-site.sh bakes it into the site's
# absolute baseURL at build time, so the same PR reuses the same bucket across pushes.
#
# For every other invocation (pushes to master, the scheduled and manual rebuilds in
# build-and-deploy.yml), use deploy_bucket_name(), which appends a short per-run token.
# That token is what keeps two runs at the same commit -- most commonly a scheduled
# rebuild with no intervening push -- from computing the identical bucket name and racing
# a destructive in-place sync against a bucket CloudFront may already be serving from. See
# deploy_bucket_name()'s definition in common.sh for the full rationale.
if [[ "$1" == "preview" ]]; then
    destination_bucket="$(origin_bucket_prefix)-$(build_identifier)"
else
    destination_bucket="$(deploy_bucket_name)"
fi
destination_bucket_uri="s3://${destination_bucket}"

# Translate Hugo redirects into a file we'll use for making 301 redirects later. Note that
# we do this before syncing the site, as having the redirects file available for reference
# can be helpful for debugging purposes.
node scripts/translate-redirects.js "$build_dir" "$(pulumi -C infrastructure config get redirectDomain 2>/dev/null || echo '')"

# Make the bucket. If this fails, there are two explanations, given the way we're naming
# our buckets: either a previous run failed at some point after creating the bucket, in
# which case we should simply proceed (to repopulate it), or the bucket was somehow
# created in another account, in which case subsequent operations on the bucket will also
# fail, causing this script to exit nonzero. In either case, it's okay to continue.
#
# For deploy-path (non-preview) builds, the destination bucket name already includes a
# per-run uniquifier (see deploy_bucket_name() in common.sh), so a genuine name collision
# with an unrelated, still-being-served bucket should no longer happen: the only way this
# `mb` can now fail with BucketAlreadyOwnedByYou is a retried run of *this same build*
# recreating a bucket it already made. That's exactly the case this swallowed error is
# meant to tolerate.
aws s3 mb $destination_bucket_uri --region "$(aws_region)" || true
# set `BlockPublicAcls` to false to enable setting the public-read ACL below.
aws s3api put-public-access-block --bucket "$destination_bucket" --public-access-block-configuration BlockPublicAcls=false
# set `ObjectOwnership=ObjectWriter`, since as of April 2023 the default has changed to `BucketOwnerEnforced` which
# disables bucket ACLs.
aws s3api put-bucket-ownership-controls --bucket "$destination_bucket" --ownership-controls="Rules=[{ObjectOwnership=ObjectWriter}]"
aws s3api put-bucket-acl --bucket "$destination_bucket" --acl bucket-owner-full-control

# Tag the bucket with ownership information for production buckets.
if [ "$(pulumi -C infrastructure stack --show-name)" == "production" ]; then
    aws s3api put-bucket-tagging --bucket $destination_bucket --tagging file://$(pwd)/scripts/bucket-tagging.json --region "$(aws_region)"
fi

# Make the bucket an S3 website.
aws s3 website $destination_bucket_uri --index-document index.html --error-document 404.html --region "$(aws_region)"

# Sync the local build directory to the bucket using s5cmd for massively parallel uploads.
# s5cmd uses hundreds of concurrent goroutines vs aws cli's ~10-16 concurrent requests,
# resulting in 10-50x faster uploads for large file counts.
# The --delete flag removes destination objects not present locally, keeping the bucket clean
# for PR preview buckets that get reused across commits.
echo "Synchronizing to $destination_bucket_uri..."
s5cmd --log error sync --delete --acl public-read \
    "$build_dir/" "$destination_bucket_uri/"

echo "Sync complete."
s3_website_url="http://${destination_bucket}.s3-website.$(aws_region).amazonaws.com"
echo "$s3_website_url"

# Set the content-type of latest-version explicitly. (Otherwise, it'll be set as binary/octet-stream.)
aws s3 cp "$build_dir/latest-version" "${destination_bucket_uri}/latest-version" \
    --content-type "text/plain" --acl public-read --region "$(aws_region)" --metadata-directive REPLACE
aws s3 cp "$build_dir/latest-dev-version" "${destination_bucket_uri}/latest-dev-version" \
    --content-type "text/plain" --acl public-read --region "$(aws_region)" --metadata-directive REPLACE
# Publishes static/esc/latest-version at https://www.pulumi.com/esc/latest-version.
# Required: pulumi/esc-action v1 and v2 fetch this URL at runtime to resolve which ESC
# version to install when a workflow doesn't pin a `version:` input. Removing it 404s
# that URL and breaks those (unpinned) actions. Keep until v1/v2 are fully sunset.
# (v3+ installs the Pulumi CLI and no longer reads this file.)
aws s3 cp "$build_dir/esc/latest-version" "${destination_bucket_uri}/esc/latest-version" \
    --content-type "text/plain" --acl public-read --region "$(aws_region)" --metadata-directive REPLACE
aws s3 cp "$build_dir/customer-managed-workflow-agent/latest-version" "${destination_bucket_uri}/customer-managed-workflow-agent/latest-version" \
    --content-type "text/plain" --acl public-read --region "$(aws_region)" --metadata-directive REPLACE

# Smoke test the deployed website. Specs are in ../cypress/integration.
echo "Running tests..."

# The PR build runs these in a later job that holds no credentials.
if [ "${SKIP_BROWSER_TESTS:-}" = "true" ]; then
    echo "SKIP_BROWSER_TESTS is set; browser tests run in a separate job."
else
    echo "Running browser tests on $s3_website_url..."
    ./scripts/run-browser-tests.sh "$s3_website_url"
fi

# At this point, we have a bucket that's suitable for deployment. As a result of this run,
# we leave a file in the project root indicating the name of the bucket that was generated
# and the associated commit SHA, and then we upload that file into the bucket as well, for
# reference. The Pulumi program will expect this file to exist, and will use the bucket
# name to set the CloudFront origin on the next Pulumi run.
#
# Why use a local file and not `pulumi config`, or some other persistence store? Because
# we need ensure that every CI job deploys only what it was responsible for building.
# Coupled with the locking we get from the Pulumi Service, using a local file is a safe
# way to ensure we're deploying what we just finished building and testing.
#
# The document also records the GitHub Actions run ID that produced it. That's the
# ordering key scripts/check-publish-ordering.js compares against the live bucket's copy
# of this same file, so an older run that reaches `pulumi up` after a newer one has
# already published is stopped instead of silently flipping the origin backwards. See
# render_origin_bucket_metadata() in common.sh for the document's shape and consumers.
echo "Writing result metadata."
render_origin_bucket_metadata \
    "$(current_time_in_ms)" \
    "$(git_sha)" \
    "$destination_bucket" \
    "$s3_website_url" > "$metadata_file"

# Copy the file to the destination bucket, for future reference.
aws s3 cp "$metadata_file" "${destination_bucket_uri}/metadata.json" --region "$(aws_region)" --acl public-read

# Set cors configuration on bucket.
aws s3api put-bucket-cors --bucket "$destination_bucket" --cors-configuration "file://scripts/cors/cors.json" --region "$(aws_region)"

# Finally, if it's a preview, post (or update) a comment on the PR with the resulting bucket URL.
if [[ "$1" == "preview" ]]; then
    pr_comment_api_url="$(cat "$GITHUB_EVENT_PATH" | jq -r ".pull_request._links.comments.href")"
    repo_api_url="$(cat "$GITHUB_EVENT_PATH" | jq -r ".pull_request.base.repo.url")"
    pr_number="$(cat "$GITHUB_EVENT_PATH" | jq -r ".number")"

    # Build a list of direct links to the pages this PR changed, to make reviewing
    # easier. The base branch isn't available locally (CI does a shallow checkout),
    # so we ask the GitHub API which files changed rather than diffing. We then map
    # each changed content file to its published URL and keep only those that
    # actually rendered to a page in this build (guards against removed files,
    # non-page content, and url:/permalinks overrides — anything that doesn't
    # resolve to a real page is simply left out rather than linked as a dead URL).
    max_listed_pages=50         # Cap the rendered list so huge PRs stay readable.
    max_files_pages=10          # Cap API pagination (10 * 100 = up to 1000 files).
    changed_pages=()
    for page in $(seq 1 "$max_files_pages"); do
        files_json=$(curl -s \
            -H "Authorization: token ${PULUMI_BOT_TOKEN}" \
            "${repo_api_url}/pulls/${pr_number}/files?per_page=100&page=${page}")

        # Collect non-removed content markdown files from this page.
        while IFS= read -r filename; do
            [[ -z "$filename" ]] && continue
            url="$(content_path_to_url "$filename")"
            if [[ -f "${build_dir}${url}index.html" ]]; then
                changed_pages+=("- [${url}](${s3_website_url}${url})")
            fi
        done < <(echo "$files_json" | jq -r 'if type == "array" then .[] else empty end | select(.status != "removed") | select(.filename | startswith("content/") and endswith(".md")) | .filename')

        # Stop once we hit a short (final) page, or if the response wasn't an
        # array (e.g. a transient API error), which yields 0 and breaks cleanly.
        page_count="$(echo "$files_json" | jq -r 'if type == "array" then length else 0 end')"
        [[ "$page_count" -lt 100 ]] && break
    done

    changed_pages_section=""
    if [[ "${#changed_pages[@]}" -gt 0 ]]; then
        listed=$(printf '%s\n' "${changed_pages[@]:0:$max_listed_pages}")
        changed_pages_section=$'\n\n'"**Changed pages:**"$'\n'"${listed}"
        if [[ "${#changed_pages[@]}" -gt "$max_listed_pages" ]]; then
            changed_pages_section+=$'\n'"- …and $(( ${#changed_pages[@]} - max_listed_pages )) more"
        fi
    fi

    preview_body="<!-- preview-link -->"$'\n'"Your site preview for commit $(git_sha_short) is ready! :tada:"$'\n\n'"${s3_website_url}${changed_pages_section}"
    preview_payload=$(jq -n --arg body "$preview_body" '{"body": $body}')

    # Look for an existing preview comment to update (handles CI re-runs).
    existing_comment_id=$(curl -s \
        -H "Authorization: token ${PULUMI_BOT_TOKEN}" \
        "$pr_comment_api_url" \
        | jq -r '[if type == "array" then .[] else empty end | select(.user.login == "pulumi-bot" and (.body | contains("<!-- preview-link -->")))] | last | .id // empty')

    if [[ -n "$existing_comment_id" ]]; then
        curl -s \
            -X PATCH \
            -H "Authorization: token ${PULUMI_BOT_TOKEN}" \
            -H "Content-Type: application/json" \
            -d "$preview_payload" \
            "${repo_api_url}/issues/comments/${existing_comment_id}" > /dev/null
    else
        curl -s \
            -X POST \
            -H "Authorization: token ${PULUMI_BOT_TOKEN}" \
            -H "Content-Type: application/json" \
            -d "$preview_payload" \
            "$pr_comment_api_url" > /dev/null
    fi
fi

echo "Done! The bucket website is now built and available at ${s3_website_url}."
