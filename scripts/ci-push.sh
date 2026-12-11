#!/bin/bash

set -o errexit -o pipefail

source ./scripts/ci-login.sh

./scripts/build-site.sh
./scripts/sync-and-test-bucket.sh update

# Write the redirect objects into the new bucket before CloudFront is pointed at it.
# Hand-maintained redirects in scripts/redirects have no built object, so if this ran
# after run-pulumi.sh update they would return 404 until it finished. The script reads
# the bucket from the metadata file written above, not from the live origin.
./scripts/make-s3-redirects.sh

./scripts/generate-search-index.sh

# The deploy workflows publish in a separate job (`make ci_publish`), which waits
# its turn in a per-stack concurrency queue. A run with no jobs, like the ghosts
# GitHub creates for a dispatch right after a workflow is re-enabled, can't take a
# place in that queue. Older branches' copies of the workflows don't set this and
# still publish here.
if [ "${CI_PUBLISH_IN_SEPARATE_JOB:-}" = "true" ]; then
    echo "Built and synced. The publish job runs pulumi up."
    exit 0
fi

node ./scripts/await-in-progress.js

./scripts/run-pulumi.sh update
