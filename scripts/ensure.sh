#!/bin/bash

set -o errexit -o pipefail

color_red=$(echo -e "\033[0;31m")
color_yellow=$(echo -e "\033[0;33m")
color_blue=$(echo -e "\033[0;34m")
color_end=$(echo -e "\033[0m")

# If mise is installed locally, install the tool versions pinned in
# mise.toml and put them on PATH for the remainder of this script. This
# block is a no-op in CI, which installs tools via its own actions
# (setup-node, peaceiris/actions-hugo, etc.).
if command -v mise &> /dev/null; then
    echo "${color_blue}Installing pinned tool versions via mise...${color_end}"
    mise install
    export PATH="$(mise bin-paths 2>/dev/null | tr '\n' ':')${PATH}"
fi

check_version() {
    tool_name="$1"
    executable="$2"
    version_string="$(eval $3)"
    required_version="$4"

    details="See the README at https://github.com/pulumi/docs for installation instructions."

    if ! command -v "$executable" &> /dev/null; then
        echo "${color_red}error${color_end} This project requires $1, but the '$2' executable is either not installed or not on your PATH."
        echo "$details"
        exit 1
    fi

    if [ ! $(echo ${version_string} | grep ${required_version}) ]; then
        printf "${color_yellow}warning${color_end} It looks like you're running %s %s, but this project uses version %s.\n" ${tool_name} ${version_string} ${required_version}
        echo "$details"
    fi
}
# The Hugo pin lives in mise.toml. A standalone assignment, so errexit stops the
# script if scripts/hugo-version.sh can't read it (a failing substitution inside
# a function argument would not, and an empty pin would match any version).
hugo_version="$(./scripts/hugo-version.sh)"
check_version "Node.js"  "node"  "node -v | sed 's/v\([0-9\.]*\).*$/\1/'"            "24"
check_version "Hugo"     "hugo"  "hugo version | sed 's/hugo v\([0-9\.]*\).*$/\1/'"  "${hugo_version}"
# Any Yarn on PATH hands off to the release committed under .yarn/releases
# (yarnPath in .yarnrc.yml), so this checks the version that actually runs.
check_version "Yarn"     "yarn"  "yarn -v | sed 's/v\([0-9\.]*\).*$/\1/'"            '^4\.'

# Jobs that hold secrets restore Yarn's cache from GitHub's Actions cache. Yarn 4 checks
# each archive it takes from the cache against the checksum in yarn.lock, but most
# platform-specific packages get no checksum there, so their archives would be used
# unchecked. In CI, delete those (the packages in scripts/yarn-conditional-packages.txt)
# and let Yarn fetch them fresh. scripts/check-yarn-lockfiles.js (`make lint`) keeps every
# other entry checksummed.
if [ -n "${CI:-}" ]; then
    archive_dir="$(yarn config get cacheFolder)"
    if [ -d "$archive_dir" ]; then
        # Yarn names an archive after its package, with "@scope/name" written "@scope-name",
        # then its protocol. The trailing slash makes find follow a symlinked cache folder.
        sed -e '/^#/d' -e '/^$/d' -e 's#/#-#' scripts/yarn-conditional-packages.txt |
            while read -r slug; do
                find "$archive_dir/" -maxdepth 1 \( -name "${slug}-npm-*.zip" -o -name "${slug}-patch-*.zip" \) -delete
            done
    fi
fi

# Install the Node dependencies for the website and the infrastructure. CI sets
# DOCS_INSTALL_MODE=skip-build (scripts/ci-disable-install-scripts.sh) to run no
# install scripts at all.
install_flags=()
if [ -n "${DOCS_INSTALL_MODE:-}" ]; then
    install_flags+=("--mode=${DOCS_INSTALL_MODE}")
fi
yarn install "${install_flags[@]}"
yarn --cwd infrastructure install "${install_flags[@]}"
yarn --cwd theme install "${install_flags[@]}"
yarn --cwd theme/stencil install "${install_flags[@]}"

# Warm up prettier cache for faster linting
echo ""
echo "${color_blue}Note:${color_end} Warming prettier cache (this will make 'make lint' faster)..."
./scripts/prettier.sh --check . --cache --loglevel warn

# theme/stencil's own postinstall. CI installs with --mode=skip-build, which skips
# a project's own lifecycle scripts too; the patch is idempotent, so run it here
# either way.
(cd theme/stencil && node scripts/patch-stencil-redux.js)
