#!/usr/bin/env bash
# Dispatch a pulumi-test.io staging deploy of a PR head — the deploy whose
# run record (and the `staging/pulumi-test-io` status written from it) is
# the evidence Sentinel gate G4 verifies.
#
# Two callers: staging-deploy-command.yml (`/deploy-staging`), and
# staging-deploy-auto.yml, for every infra PR on open/push,
# unattended. It fires the deploy and gets out. Nobody is watching, so
# holding a runner for 45 minutes buys nothing, and a job that lives that
# long is a job that shows up cancelled on the PR when a newer push
# displaces it. A retry is a re-run of the dispatched "Build and deploy
# testing" run, or a fresh dispatch of that workflow at the head branch.
#
# ONE WRITER OF THE TERMINAL STATUS, AND IT IS NOT THIS SCRIPT.
# `.github/workflows/staging-status.yml` — a `workflow_run` listener on
# "Build and deploy testing" — writes success/failure/error when the
# dispatched run completes. Two writers of one context is noise, and the
# one that used to live inside the dispatched run was worse than noise,
# because a `workflow_dispatch` executes the workflow file from the ref it
# is dispatched at — so it silently did not exist for any PR branch cut
# before it merged. See that file's header for the rule.
#
# This script never checks out or executes the PR's code. It dispatches the
# existing "Build and deploy testing" workflow at the head BRANCH — that
# workflow does the checkout and build, in the testing account, exactly as
# it does for master. Keep it that way: the caller runs with write
# permissions.
#
# G4 also accepts the deploy RUN as evidence, so a lost status write no
# longer silently costs a PR its green gate. The status is still written
# because it is what shows in the merge box, linked to the deployed site.
#
# Requires: gh (authenticated via GH_TOKEN), a checkout of nothing in
# particular. Exits non-zero only when the dispatch itself could not be
# located (1), staging is held (3), or the dispatched run got no jobs (4) —
# a FAILED deploy is a successful run of this script, because reporting the
# deploy's outcome is the listener's job, not this one's.

set -euo pipefail

REPO=""; HEAD_SHA=""; HEAD_REF=""
while [ $# -gt 0 ]; do
  case "$1" in
    --repo)     REPO="$2"; shift 2 ;;
    --head-sha) HEAD_SHA="$2"; shift 2 ;;
    --head-ref) HEAD_REF="$2"; shift 2 ;;
    # Accepted and ignored: an open PR branch runs ITS copy of
    # staging-deploy-auto.yml against this base-branch script, and a branch
    # cut before the watch mode went away still passes both.
    --pr)            shift 2 ;;
    --dispatch-only) shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
for required in REPO HEAD_SHA HEAD_REF; do
  if [ -z "${!required}" ]; then
    echo "missing required argument: --$(echo "$required" | tr '[:upper:]_' '[:lower:]-')" >&2
    exit 2
  fi
done

# A PR labeled `staging:hold` owns the testing stack until the label comes
# off. Deploying another branch over it would wreck what they're testing, so
# refuse with exit 3 and a "staging is held by" line the callers report.
HOLD_SCRIPT="$(dirname "$0")/staging-hold.py"
if [ -f "$HOLD_SCRIPT" ]; then
  HOLD_STATUS=0
  HOLD_MSG=$(python3 "$HOLD_SCRIPT" check --repo "$REPO" --head-ref="$HEAD_REF") || HOLD_STATUS=$?
  if [ "$HOLD_STATUS" = "3" ]; then
    echo "::error::$HOLD_MSG"
    exit 3
  elif [ "$HOLD_STATUS" != "0" ]; then
    echo "::warning::the staging hold check failed (exit $HOLD_STATUS), so deploying without it"
  fi
fi

# The dispatch API returns nothing. Stamp the time first and select the
# first workflow_dispatch run on this branch created after it — `--limit 1`
# on the branch would happily pick up an earlier push or re-dispatched run
# and post ITS outcome as this head's status. Backed off 2 s: both sides are
# whole seconds and the compare is strict, so a run created in the stamp's
# own second would otherwise be excluded by its own timestamp.
SINCE=$(date -u -d '2 seconds ago' +%FT%TZ)
gh workflow run testing-build-and-deploy.yml --repo "$REPO" --ref "$HEAD_REF"

RUN_ID=""
for _ in $(seq 1 12); do
  sleep 5
  RUN_ID=$(gh run list --repo "$REPO" --workflow testing-build-and-deploy.yml \
             --branch "$HEAD_REF" --event workflow_dispatch --limit 10 \
             --json databaseId,createdAt \
             --jq "[.[] | select(.createdAt > \"$SINCE\")] | sort_by(.createdAt) | first | .databaseId // empty")
  # `if … break` rather than `[ … ] && break`: under set -e the falsy
  # AND-list as the loop's last command would make the `for` exit non-zero
  # and skip the diagnostic below.
  if [ -n "$RUN_ID" ]; then break; fi
done
if [ -z "$RUN_ID" ]; then
  echo "::error::could not locate the dispatched testing deploy run (no workflow_dispatch run on $HEAD_REF created after $SINCE within 60 s)"
  exit 1
fi
RUN_URL="https://github.com/$REPO/actions/runs/$RUN_ID"

# A healthy run lists its jobs a few seconds after it's created, even while
# they wait for a runner. A run that still has none is a ghost: GitHub created
# it while it still saw the workflow as disabled (a dispatch within a second
# or two of re-enabling it, GitHub Support ticket 5086521). It never starts,
# nobody can cancel it, and it isn't staging evidence, so fail now with a
# message the callers can report instead of leaving the PR waiting on it.
# A failed lookup counts as "has jobs": this check only fails on a proven 0.
JOB_COUNT=""
for _ in $(seq 1 "${STAGING_DEPLOY_JOB_CHECKS:-12}"); do
  JOB_COUNT=$(gh api "repos/$REPO/actions/runs/$RUN_ID/jobs?per_page=1" --jq '.total_count' 2>/dev/null || true)
  if [ "$JOB_COUNT" != "0" ]; then break; fi
  sleep 5
done
if [ "$JOB_COUNT" = "0" ]; then
  echo "::error::the dispatched staging deploy $RUN_URL has no jobs, so it will never start (a ghost run). Re-dispatch with /deploy-staging. If the run is still queued in an hour, report its id to GitHub Support: it can't be cancelled, and deploys skip it after an hour."
  exit 4
fi

# NO PENDING STATUS. This used to post `staging/pulumi-test-io` = pending,
# "staging deploy running", for `staging-status.yml` to finalize when the
# run completed. Twice now the finalizer has not run and the status stayed
# pending forever, telling every reader of the merge box that a deploy
# finished 40 minutes ago was still going:
#
#   1. #21676 — the finalizer was a job inside the dispatched run, and
#      `workflow_dispatch` executes the file from the ref it is dispatched
#      at, so a branch cut before that job merged never had it.
#   2. #21696 — the finalizer moved to a `workflow_run` listener, which
#      fixed (1). But GitHub does not emit a `workflow_run` cascade for a
#      run dispatched with GITHUB_TOKEN, which is what the auto lane
#      dispatches with. Every one of that listener's runs was a master
#      push; not one of the six dispatched PR-branch deploys after it
#      landed produced one.
#
# The status was never the deploy — it is a *report* of the deploy, written
# by a separate API call that can always be the thing that fails. The deploy
# itself is the run record, and `sentinel._staging_evidence` already reads
# it as witness (2), so nothing downstream needs this write. An absent
# status honestly says "no evidence recorded"; a stuck pending one says
# something false, and says it indefinitely. The terminal (green/failed)
# status is still written by `staging-status.yml` when its cascade does
# fire, which is upside without a failure mode: a status that never appears
# costs a reader nothing, and G4 falls through to the run record.
#
# If a pending status ever comes back, it needs a writer that CANNOT miss —
# a `schedule` sweep that finalizes any pending status whose run has
# completed, not an event cascade. Branch age and token provenance both
# have to stop mattering.

# Nothing is left pending on the PR. `staging-status.yml` writes a green
# `staging/pulumi-test-io` if its cascade fires; if it doesn't, Sentinel G4
# reads this run record directly and the merge box simply shows one check
# fewer. Either way nobody holds a runner open to watch.
echo "staging deploy dispatched for $HEAD_REF @ ${HEAD_SHA:0:9}: $RUN_URL"
