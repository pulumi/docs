#!/usr/bin/env bash
# Push commits a model made on a PR or issue, from a job that runs no model.
#
# The model job holds no write credential. It hands over a git bundle of its
# commits plus the branch it was on and the commit it started from; all three
# are untrusted. This works out for itself where the commits may go, then has
# publish-agent-branch.sh check the changed paths and push:
#   - An open PR from a branch in this repo: its head branch, and only while
#     the head is still the commit the model started from. Never the default
#     branch or a protected branch.
#   - Anything else (an issue, a closed PR): a new claude/issue-<n>-<stamp> or
#     claude/pr-<n>-<stamp> branch, which is what claude-code-action names
#     them, starting from a commit on the default branch.
#
# Run it from a checkout of <base>. GH_TOKEN needs read access only. Git
# credentials for the push come from the environment, as
# publish-agent-branch.sh takes them, and COMMIT_MESSAGE passes through to it.
# PUSH_REMOTE overrides the remote, for tests.
#
# Usage: push-model-commits.sh <bundle> <repo> <number> <branch> <base-sha> <allow-regex> [<deny-regex>]
# Prints the pushed commit SHA on stdout. Exit 3 means the target was refused
# and nothing about the bundle was checked; $REASON_FILE, when set, gets one
# word saying why: moved, target, paths (a changed path isn't allowed), or
# failed (anything else, such as a push that isn't a fast-forward).
set -euo pipefail

if [ "$#" -lt 6 ] || [ "$#" -gt 7 ]; then
    echo "usage: $0 <bundle> <repo> <number> <branch> <base-sha> <allow-regex> [<deny-regex>]" >&2
    exit 2
fi
BUNDLE=$1 REPO=$2 NUMBER=$3 BRANCH=$4 BASE=$5 ALLOW=$6 DENY=${7:-}
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

reason() { if [ -n "${REASON_FILE:-}" ]; then echo "$1" > "$REASON_FILE"; fi; }
refuse() { reason "$1"; echo "push-model-commits: $2" >&2; exit 3; }

[[ "$NUMBER" =~ ^[0-9]+$ ]] || refuse target "not an issue or PR number: $NUMBER"
[[ "$BASE" =~ ^[0-9a-f]{40}$ ]] || refuse target "base is not a commit SHA"
git check-ref-format "refs/heads/$BRANCH" || refuse target "invalid branch name"

PR_JSON=$(gh api "repos/$REPO/pulls/$NUMBER" 2>/dev/null || true)
STATE=$(jq -r '.state // empty' <<< "$PR_JSON" 2>/dev/null || true)
HEAD_REF=$(jq -r '.head.ref // empty' <<< "$PR_JSON" 2>/dev/null || true)

if [ "$STATE" = "open" ] && [ "$BRANCH" = "$HEAD_REF" ]; then
    HEAD_REPO=$(jq -r '.head.repo.full_name // empty' <<< "$PR_JSON")
    HEAD_SHA=$(jq -r '.head.sha // empty' <<< "$PR_JSON")
    [ "$HEAD_REPO" = "$REPO" ] || refuse target "PR #$NUMBER comes from a fork"
    DEFAULT=$(gh api "repos/$REPO" --jq .default_branch 2>/dev/null) || refuse target "couldn't read the default branch"
    [ "$BRANCH" != "$DEFAULT" ] || refuse target "PR #$NUMBER's head is the default branch"
    PROTECTED=$(gh api "repos/$REPO/branches/$BRANCH" --jq .protected 2>/dev/null || echo unknown)
    [ "$PROTECTED" = "false" ] || refuse target "PR #$NUMBER's head branch is protected, or that couldn't be checked"
    [ "$HEAD_SHA" = "$BASE" ] || refuse moved "PR #$NUMBER moved from $BASE to $HEAD_SHA while the model ran"
else
    [[ "$BRANCH" =~ ^claude/(issue|pr)-${NUMBER}-[0-9]{8}-[0-9]{4}$ ]] \
        || refuse target "'$BRANCH' is neither PR #$NUMBER's open head branch nor a new claude/ branch for #$NUMBER"
    DEFAULT=$(gh api "repos/$REPO" --jq .default_branch) || refuse target "couldn't read the default branch"
    BEHIND=$(gh api "repos/$REPO/compare/$BASE...$DEFAULT" --jq .behind_by 2>/dev/null || echo unknown)
    [ "$BEHIND" = "0" ] || refuse target "base $BASE is not on $DEFAULT"
fi

RC=0
"$HERE/publish-agent-branch.sh" "$BUNDLE" "$BRANCH" "$BASE" "$ALLOW" "${PUSH_REMOTE:-https://github.com/$REPO.git}" "$DENY" || RC=$?
if [ "$RC" -ne 0 ]; then
    if [ "$RC" -eq 4 ]; then reason paths; else reason failed; fi
    exit "$RC"
fi
