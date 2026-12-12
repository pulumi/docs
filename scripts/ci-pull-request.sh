#!/bin/bash

set -o errexit -o pipefail

# Publishes a PR preview from the site `make ci_pull_request_build` already built
# into public/. pull-request.yml runs the build in a job with no credentials and
# this in one with them; the browser tests and Lighthouse run after it, again
# without credentials.

source ./scripts/common.sh

if [ ! -f public/index.json ]; then
    echo "No built site in public/. Run 'make ci_pull_request_build' first." >&2
    exit 1
fi

source ./scripts/ci-login.sh

SKIP_BROWSER_TESTS=true ./scripts/sync-and-test-bucket.sh preview

# public/search-index.json comes from the build (scripts/search/main.js).
destination_bucket="$(jq -r ".bucket" "$(origin_bucket_metadata_filepath)")"
aws s3 cp "./public/search-index.json" "s3://${destination_bucket}/search-index.json" --acl public-read --region "$(aws_region)"

./scripts/run-pulumi.sh preview
./scripts/make-s3-redirects.sh

# Temporarily disable 404 detection (too many false positives)
# ./scripts/detect-new-404s.sh
