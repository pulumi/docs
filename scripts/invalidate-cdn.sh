#!/bin/bash
#
# Usage: invalidate-cdn.sh <distribution-id>
#
# Invalidates everything on the CloudFront distribution with a single "/*" path. Both
# docs deploys and marketing-web deploys call this, and "/*" counts as one wildcard
# against CloudFront's limit of 15 in progress per distribution.
#
# Retries on TooManyInvalidationsInProgress, every SUBMIT_RETRY_SECONDS (default 60)
# up to SUBMIT_ATTEMPTS times (default 10). Any other error fails at once.

set -o errexit -o pipefail -o nounset

if [ "$#" -ne 1 ] || [ -z "$1" ]; then
    echo "Usage: $0 <distribution-id>" >&2
    exit 2
fi

DISTRIBUTION_ID="$1"
SUBMIT_ATTEMPTS="${SUBMIT_ATTEMPTS:-10}"
SUBMIT_RETRY_SECONDS="${SUBMIT_RETRY_SECONDS:-60}"

for attempt in $(seq "$SUBMIT_ATTEMPTS"); do
    if output=$(aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION_ID" \
        --paths "/*" --query Invalidation.Id --output text 2>&1); then
        echo "Invalidated /* on $DISTRIBUTION_ID as invalidation $output."
        exit 0
    fi
    echo "$output" >&2
    if ! grep -q TooManyInvalidationsInProgress <<< "$output"; then
        exit 1
    fi
    if [ "$attempt" -lt "$SUBMIT_ATTEMPTS" ]; then
        echo "Other invalidations are in progress; retrying in ${SUBMIT_RETRY_SECONDS}s (attempt $attempt of $SUBMIT_ATTEMPTS)." >&2
        sleep "$SUBMIT_RETRY_SECONDS"
    fi
done
echo "Gave up after $SUBMIT_ATTEMPTS attempts while other invalidations were in progress." >&2
exit 1
