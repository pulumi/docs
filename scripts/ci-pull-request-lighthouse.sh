#!/bin/bash

set -o errexit -o pipefail

# Runs the Lighthouse audit on a PR preview, but only when the PR contains changes
# that could meaningfully affect performance scores (layouts, CSS/JS bundles, Hugo
# config, etc.). Content-only changes are skipped. Sets the step output `ran`.

performance_paths=(
    "^layouts/"
    "^theme/"
    "^assets/"
    "^static/js/"
    "^static/css/"
    "^static/fonts/"
    "^static/icons/"
    "^static/images/"
    "^static/logos/"
    "^config/"
    "^hugo\."
)
performance_pattern="$(IFS="|"; echo "${performance_paths[*]}")"
pr_number="$(jq -r '.pull_request.number' "$GITHUB_EVENT_PATH")"
if ! changed_files="$(gh pr diff "$pr_number" --name-only)"; then
    echo "::warning::Couldn't list the PR's changed files; skipping Lighthouse."
    changed_files=""
fi

ran=false
if echo "$changed_files" | grep -qE "$performance_pattern"; then
    echo "Performance-relevant files changed. Running Lighthouse audit..."
    ./scripts/run-lighthouse-pr.sh || true
    [ -s "${LIGHTHOUSE_COMMENT_FILE:-}" ] && ran=true
else
    echo "No performance-relevant file changes detected. Skipping Lighthouse audit."
fi

if [ -n "${GITHUB_OUTPUT:-}" ]; then
    echo "ran=${ran}" >> "$GITHUB_OUTPUT"
fi
