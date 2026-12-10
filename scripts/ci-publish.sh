#!/bin/bash
#
# Publish a build: point the stack's CloudFront origin at the bucket named in
# ./origin-bucket-metadata.json, which the build job wrote and uploaded as an
# artifact. Run by the deploy workflows' publish job, inside a per-stack
# concurrency queue, so only one publish per stack runs at a time.

set -o errexit -o pipefail

source ./scripts/ci-login.sh

./scripts/run-pulumi.sh update
