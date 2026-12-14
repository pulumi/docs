#!/bin/bash
#
# Usage: invalidate-cloudfront-paths.sh <distribution-id> <path>...
#
# Invalidates paths on a CloudFront distribution in batches small enough to fit
# CloudFront's limit of 15 wildcard paths in progress per distribution.
# A single request with more wildcards than that is always rejected with
# TooManyInvalidationsInProgress, however long you wait. Each batch is
# submitted, then waited on until it completes, before the next one goes in.
#
# Each docs deploy (scripts/run-pulumi.sh) submits its own invalidation with
# 10 wildcard paths, so the default batch of 5 still fits while one of those is
# in progress. When a batch is rejected anyway, it is retried after a pause.
#
# Tunables (environment):
#   MAX_WILDCARDS_PER_BATCH  wildcard paths per request (default 5, at most 15)
#   SUBMIT_ATTEMPTS          tries per batch on TooManyInvalidationsInProgress (default 10)
#   SUBMIT_RETRY_SECONDS     pause between those tries (default 60)
#   POLL_SECONDS             pause between status checks (default 20)
#   MAX_POLLS                status checks per batch before giving up (default 90, 30 minutes)

set -o errexit -o pipefail -o noglob -o nounset

if [ "$#" -lt 2 ]; then
    echo "Usage: $0 <distribution-id> <path>..." >&2
    exit 2
fi

DISTRIBUTION_ID="$1"
shift

MAX_WILDCARDS_PER_BATCH="${MAX_WILDCARDS_PER_BATCH:-5}"
SUBMIT_ATTEMPTS="${SUBMIT_ATTEMPTS:-10}"
SUBMIT_RETRY_SECONDS="${SUBMIT_RETRY_SECONDS:-60}"
POLL_SECONDS="${POLL_SECONDS:-20}"
MAX_POLLS="${MAX_POLLS:-90}"

if [ "$MAX_WILDCARDS_PER_BATCH" -lt 1 ] || [ "$MAX_WILDCARDS_PER_BATCH" -gt 15 ]; then
    echo "MAX_WILDCARDS_PER_BATCH must be between 1 and 15 (got $MAX_WILDCARDS_PER_BATCH)." >&2
    exit 2
fi

exact_paths=()
wildcard_paths=()
for p in "$@"; do
    if [[ "$p" == *"*"* ]]; then
        wildcard_paths+=("$p")
    else
        exact_paths+=("$p")
    fi
done

# Exact paths don't count toward the wildcard limit, so they ride with the first batch.
batches=()
batch="${exact_paths[*]+${exact_paths[*]}}"
count=0
for p in "${wildcard_paths[@]+"${wildcard_paths[@]}"}"; do
    if [ "$count" -eq "$MAX_WILDCARDS_PER_BATCH" ]; then
        batches+=("$batch")
        batch=""
        count=0
    fi
    batch="${batch:+$batch }$p"
    count=$((count + 1))
done
if [ -n "$batch" ]; then
    batches+=("$batch")
fi

submit_batch() {
    local paths="$1" attempt output
    for attempt in $(seq "$SUBMIT_ATTEMPTS"); do
        # Word-splitting on paths is intentional (one arg per path); noglob keeps * literal.
        # shellcheck disable=SC2086
        if output=$(aws cloudfront create-invalidation --distribution-id "$DISTRIBUTION_ID" \
            --paths $paths --query Invalidation.Id --output text 2>&1); then
            echo "$output"
            return 0
        fi
        echo "$output" >&2
        if ! grep -q TooManyInvalidationsInProgress <<< "$output"; then
            return 1
        fi
        if [ "$attempt" -lt "$SUBMIT_ATTEMPTS" ]; then
            echo "Other invalidations are still in progress; retrying in ${SUBMIT_RETRY_SECONDS}s (attempt $attempt of $SUBMIT_ATTEMPTS)." >&2
            sleep "$SUBMIT_RETRY_SECONDS"
        fi
    done
    echo "Gave up after $SUBMIT_ATTEMPTS attempts while other invalidations were in progress." >&2
    return 1
}

wait_for_invalidation() {
    local id="$1" poll status
    for poll in $(seq "$MAX_POLLS"); do
        status=$(aws cloudfront get-invalidation --distribution-id "$DISTRIBUTION_ID" --id "$id" \
            --query Invalidation.Status --output text)
        if [ "$status" = "Completed" ]; then
            return 0
        fi
        if [ "$poll" -lt "$MAX_POLLS" ]; then
            sleep "$POLL_SECONDS"
        fi
    done
    echo "Invalidation $id was still $status after $MAX_POLLS checks." >&2
    return 1
}

total="${#batches[@]}"
for i in "${!batches[@]}"; do
    n=$((i + 1))
    echo "Batch $n of $total: ${batches[$i]}"
    id=$(submit_batch "${batches[$i]}")
    echo "Batch $n of $total submitted as invalidation $id; waiting for it to complete."
    wait_for_invalidation "$id"
    echo "Batch $n of $total completed."
done
