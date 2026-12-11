#!/usr/bin/env bash
# Push a branch that a model built in an unprivileged job, after checking it.
#
# The model job hands over a git bundle of its commits. This runs in the
# credentialed job and refuses the branch unless:
#   - the bundle carries exactly one ref, refs/heads/<branch>;
#   - its tip descends from <base> (the commit the model job started from)
#     and adds at least one commit;
#   - every changed path matches <allow-regex> (an ERE), and nothing is added
#     as a symlink or submodule.
# Then it pushes without force, so an existing remote branch only moves if
# this is a fast-forward. Credentials for the push come from the caller's
# environment (GIT_CONFIG_* or a credential helper), never from argv.
#
# Usage: publish-agent-branch.sh <bundle> <branch> <base-sha> <allow-regex> <remote>
# Prints the pushed tip SHA on stdout.
set -euo pipefail

if [ "$#" -ne 5 ]; then
    echo "usage: $0 <bundle> <branch> <base-sha> <allow-regex> <remote>" >&2
    exit 2
fi
BUNDLE=$1 BRANCH=$2 BASE=$3 ALLOW=$4 REMOTE=$5

fail() { echo "publish-agent-branch: $*" >&2; exit 1; }

[ -n "$ALLOW" ] || fail "empty allowlist"

git check-ref-format "refs/heads/$BRANCH" || fail "invalid branch name: $BRANCH"
git cat-file -e "$BASE^{commit}" 2>/dev/null || fail "base $BASE is not in this checkout"
git bundle verify -q "$BUNDLE" >/dev/null || fail "bundle does not verify against this checkout"

HEADS=$(git bundle list-heads "$BUNDLE")
[ "$(printf '%s\n' "$HEADS" | wc -l)" -eq 1 ] || fail "bundle must carry exactly one ref"
[ "${HEADS#* }" = "refs/heads/$BRANCH" ] || fail "bundle ref is '${HEADS#* }', expected refs/heads/$BRANCH"

STAGE="refs/agent-handoff/$BRANCH"
git fetch -q --no-tags "$BUNDLE" "+refs/heads/$BRANCH:$STAGE"
TIP=$(git rev-parse "$STAGE^{commit}")

[ "$TIP" != "$(git rev-parse "$BASE^{commit}")" ] || fail "branch adds no commits"
git merge-base --is-ancestor "$BASE" "$TIP" || fail "branch does not descend from $BASE"

CHANGED=$(git diff --no-renames --name-only "$BASE" "$TIP")
[ -n "$CHANGED" ] || fail "branch changes no files"
# grep exits 1 when every path matches and 2 on a bad pattern.
RC=0
BAD=$(printf '%s\n' "$CHANGED" | grep -Ev -- "$ALLOW") || RC=$?
[ "$RC" -le 1 ] || fail "invalid allowlist pattern: $ALLOW"
[ -z "$BAD" ] || fail "branch touches paths outside the allowlist:"$'\n'"$BAD"
# --raw lines are ":<old mode> <new mode> ..."; 120000 is a symlink, 160000 a submodule.
MODES=$(git diff --no-renames --raw "$BASE" "$TIP" | awk '{print $2}')
if grep -qE '^(120000|160000)$' <<<"$MODES"; then
    fail "branch adds a symlink or submodule"
fi

git push -q "$REMOTE" "$TIP:refs/heads/$BRANCH" >&2
git update-ref -d "$STAGE"
echo "$TIP"
