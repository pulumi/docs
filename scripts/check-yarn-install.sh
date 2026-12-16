#!/bin/bash

set -o errexit -o pipefail

# Reinstalls any project whose node_modules was last installed by Yarn 1. Yarn 4
# can't run scripts from that tree ("Couldn't find the node_modules state file"),
# which is what a checkout from before the Yarn 4 move has, or one that has just
# been on an older branch. Yarn 1 leaves .yarn-integrity behind; Yarn 4 removes it
# and writes .yarn-state.yml instead. A project with no node_modules is left for
# `make ensure`.

projects=(. infrastructure theme theme/stencil)

for dir in "${projects[@]}"; do
    modules="${dir}/node_modules"
    [ -d "$modules" ] || continue
    if [ -f "${modules}/.yarn-integrity" ] || [ ! -f "${modules}/.yarn-state.yml" ]; then
        echo "${dir}/node_modules was installed by Yarn 1. Reinstalling it with Yarn 4..."
        yarn --cwd "$dir" install
    fi
done
