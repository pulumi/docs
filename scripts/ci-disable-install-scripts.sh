#!/bin/bash

set -o errexit -o pipefail

# Turns off dependency install scripts for the rest of a CI job, in whichever
# form the Yarn that runs here accepts: Yarn 1 reads YARN_IGNORE_SCRIPTS, and
# Yarn 4 rejects that name and reads YARN_ENABLE_SCRIPTS instead. Run it after
# checkout, so `yarn -v` reports the release the repo pins.

: "${GITHUB_ENV:?must run in GitHub Actions}"

version="$(yarn -v)"
case "$version" in
    1.*) echo "YARN_IGNORE_SCRIPTS=true" >> "$GITHUB_ENV" ;;
    [2-9].*) echo "YARN_ENABLE_SCRIPTS=false" >> "$GITHUB_ENV" ;;
    *) echo "::error::Unrecognized Yarn version '$version'" >&2; exit 1 ;;
esac
echo "Install scripts off for Yarn $version."
