#!/bin/bash

set -o errexit -o pipefail

# Turns off install scripts for the rest of a CI job, including the cypress and
# puppeteer builds that package.json allows and a project's own postinstall:
# scripts/ensure.sh then installs with `--mode=skip-build`. Yarn's own setting
# for this doesn't cover packages marked `built: true`, so it isn't used.

: "${GITHUB_ENV:?must run in GitHub Actions}"
echo "DOCS_INSTALL_MODE=skip-build" >> "$GITHUB_ENV"
echo "Install scripts off for this job."
