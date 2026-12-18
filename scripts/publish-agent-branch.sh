#!/usr/bin/env bash
# Push a branch that a model built in an unprivileged job, after checking it.
#
# The model job hands over a git bundle of its commits. This runs in the
# credentialed job and refuses the branch unless:
#   - the bundle carries exactly one ref, refs/heads/<branch>;
#   - its tip descends from <base> (the commit the model job started from)
#     and adds at least one commit;
#   - every changed path matches <allow-regex>, none matches <deny-regex>
#     (both EREs), no path has a ".", ".." or ".git" component, and nothing
#     is added as a symlink or submodule;
#   - no changed path is under a dot directory or a dotfile, a CLAUDE.md or
#     AGENTS.md, package.json, a *.config.* file, or a
#     JavaScript or TypeScript file, Hugo content adapter (_content.*) or Go
#     template, unless it matches $ALLOW_CODE (an ERE, empty by default). The
#     PR build finds and runs files like these next to the content it checks.
# It then pushes one new commit holding the tip's tree on top of <base>, so
# only the validated tree lands, never the model's intermediate commits. The
# push is not forced, so an existing remote branch only moves if this is a
# fast-forward. Credentials for the push come from the caller's environment
# (GIT_CONFIG_* or a credential helper), never from argv. COMMIT_MESSAGE sets
# the commit message. Author and committer are pulumi-bot unless the caller's
# GIT_AUTHOR_* / GIT_COMMITTER_* say otherwise; nothing is taken from the
# model's commits, whose identity it controls. With DRY_RUN set it runs every
# check and stops before the push.
#
# Usage: publish-agent-branch.sh <bundle> <branch> <base-sha> <allow-regex> <remote> [<deny-regex>]
# Prints the pushed commit SHA on stdout. Exit 4 means the branch changes a
# path this won't push; any other failure exits 1.
set -euo pipefail
# In a UTF-8 locale grep hides lines with invalid UTF-8 as "binary", so a path
# with one bad byte would slip past both lists.
export LC_ALL=C

if [ "$#" -lt 5 ] || [ "$#" -gt 6 ]; then
    echo "usage: $0 <bundle> <branch> <base-sha> <allow-regex> <remote> [<deny-regex>]" >&2
    exit 2
fi
BUNDLE=$1 BRANCH=$2 BASE=$3 ALLOW=$4 REMOTE=$5 DENY=${6:-}

fail() { echo "publish-agent-branch: $*" >&2; exit 1; }
refuse_paths() { echo "publish-agent-branch: $*" >&2; exit 4; }

[ -n "$ALLOW" ] || fail "empty allowlist"

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

git check-ref-format "refs/heads/$BRANCH" || fail "invalid branch name: $BRANCH"
git cat-file -e "$BASE^{commit}" 2>/dev/null || fail "base $BASE is not in this checkout"
git bundle verify -q "$BUNDLE" >/dev/null || fail "bundle does not verify against this checkout"

HEADS=$(git bundle list-heads "$BUNDLE")
[ "$(printf '%s\n' "$HEADS" | wc -l)" -eq 1 ] || fail "bundle must carry exactly one ref"
[ "${HEADS#* }" = "refs/heads/$BRANCH" ] || fail "bundle ref is '${HEADS#* }', expected refs/heads/$BRANCH"

STAGE="refs/agent-handoff/$BRANCH"
git fetch -q --no-tags "$BUNDLE" "+refs/heads/$BRANCH:$STAGE"
TIP=$(git rev-parse "$STAGE^{commit}")
git update-ref -d "$STAGE"
BASE=$(git rev-parse "$BASE^{commit}")

[ "$TIP" != "$BASE" ] || fail "branch adds no commits"
git merge-base --is-ancestor "$BASE" "$TIP" || fail "branch does not descend from $BASE"

# NUL-separated and unquoted, so any byte in a path is matched as itself.
git -c core.quotePath=false diff -z --no-renames --name-only "$BASE" "$TIP" > "$WORK/changed"
[ -s "$WORK/changed" ] || fail "branch changes no files"

# A "." or ".." component would let a path that matches the allowlist point
# somewhere else; git won't check one out, but the push must not rely on that.
grep -zEi -- '(^|/)(\.|\.\.|\.git)(/|$)' "$WORK/changed" > "$WORK/bad" || true
[ ! -s "$WORK/bad" ] || refuse_paths "branch has a ., .. or .git path component:"$'\n'"$(tr '\0' '\n' < "$WORK/bad")"

# grep exits 1 when nothing is selected and 2 on a bad pattern.
RC=0
grep -zEv -- "$ALLOW" "$WORK/changed" > "$WORK/bad" || RC=$?
[ "$RC" -le 1 ] || fail "invalid allowlist pattern: $ALLOW"
[ ! -s "$WORK/bad" ] || refuse_paths "branch touches paths outside the allowlist:"$'\n'"$(tr '\0' '\n' < "$WORK/bad")"

if [ -n "$DENY" ]; then
    RC=0
    grep -zE -- "$DENY" "$WORK/changed" > "$WORK/bad" || RC=$?
    [ "$RC" -le 1 ] || fail "invalid denylist pattern: $DENY"
    [ ! -s "$WORK/bad" ] || refuse_paths "branch touches denied paths:"$'\n'"$(tr '\0' '\n' < "$WORK/bad")"
fi

# With -z, each --raw record is ":<old mode> <new mode> ..." then NUL then the
# path. 120000 is a symlink, 160000 a submodule.
git diff -z --no-renames --raw "$BASE" "$TIP" | tr '\0' '\n' | awk '/^:/ {print $2}' > "$WORK/modes"
if grep -qE '^(120000|160000)$' "$WORK/modes"; then
    refuse_paths "branch adds a symlink or submodule"
fi

CODE='(^|/)\.[^/]|(^|/)(CLAUDE|AGENTS)(\.local)?\.md$|(^|/)package\.json$|\.config\.[^/]*$|\.[cm]?[jt]sx?$|(^|/)_content\.[^/]*$|\.(gotmpl|tmpl)$'
grep -zEi -- "$CODE" "$WORK/changed" > "$WORK/code" || true
if [ -n "${ALLOW_CODE:-}" ]; then
    RC=0
    grep -zEv -- "$ALLOW_CODE" "$WORK/code" > "$WORK/bad" || RC=$?
    [ "$RC" -le 1 ] || fail "invalid ALLOW_CODE pattern: $ALLOW_CODE"
else
    cp "$WORK/code" "$WORK/bad"
fi
[ ! -s "$WORK/bad" ] || refuse_paths "branch touches code or tool config:"$'\n'"$(tr '\0' '\n' < "$WORK/bad")"

# gray-matter, which the PR build runs over content/, evaluates "---js" front
# matter as JavaScript. Any changed Markdown that opens with "---" must be
# plain "---".
while IFS= read -r -d '' path; do
    case "${path,,}" in *.md|*.markdown) ;; *) continue ;; esac
    git cat-file -e "$TIP:$path" 2>/dev/null || continue
    first=$({ git cat-file blob "$TIP:$path" || true; } | head -n 1 | sed $'s/^\xef\xbb\xbf//' | tr -d '\r')
    case "$first" in
        ---*) [[ "${first#---}" =~ ^[[:space:]]*$ ]] || fail "front matter must open with plain ---: $path" ;;
    esac
done < "$WORK/changed"

export GIT_AUTHOR_NAME GIT_AUTHOR_EMAIL GIT_COMMITTER_NAME GIT_COMMITTER_EMAIL
GIT_AUTHOR_NAME=${GIT_AUTHOR_NAME:-pulumi-bot}
GIT_AUTHOR_EMAIL=${GIT_AUTHOR_EMAIL:-bot@pulumi.com}
GIT_COMMITTER_NAME=${GIT_COMMITTER_NAME:-pulumi-bot}
GIT_COMMITTER_EMAIL=${GIT_COMMITTER_EMAIL:-bot@pulumi.com}
NEW=$(git commit-tree "$TIP^{tree}" -p "$BASE" -m "${COMMIT_MESSAGE:-Automated changes on $BRANCH}")

if [ -n "${DRY_RUN:-}" ]; then
    echo "$NEW"
    exit 0
fi

git push -q "$REMOTE" "$NEW:refs/heads/$BRANCH" >&2
echo "$NEW"
