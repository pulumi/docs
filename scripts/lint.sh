#!/bin/bash

set -o errexit -o pipefail

if [ ! -d node_modules ]; then
    echo "error: node_modules is missing, so the linters can't run. Run \`make ensure\` first (a new worktree starts without it)." >&2
    exit 1
fi

node ./scripts/lint/lint-markdown.js
./scripts/hugo-version.sh --check > /dev/null
node ./scripts/check-yarn-lockfiles.js
node ./scripts/check-program-package-managers.js
./scripts/prettier.sh --check . --cache
