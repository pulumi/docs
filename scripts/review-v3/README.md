# review-v3 — deterministic machinery for the v3 PR review workflow

Scripts here implement the v3 review surface: S3-resident evidence, the two
pinned comments (author card + reviewer brief), the Sentinel merge gate, lane
routing, and the SLA and stale-PR sweeps. Everything in this directory is
deterministic — no model calls. Model output enters only as validated
artifacts.

Covered by `make test-review-pipeline` (pytest + standalone `test_*.py`
harnesses + `--self-test` flags), same contract as `scripts/content-review/`
and `scripts/blog-review/`.

## The evidence object (system of record)

One JSON object per (PR, head SHA), written by the credentialed record job in
`claude-code-review.yml` — never by the model. Comments are renderings of it.

- Bucket: the content-review ledger bucket (versioned, private), resolved from
  the `contentReviewLedgerBucketName` stack output, passed as
  `PR_REVIEW_EVIDENCE_URI` (e.g. `s3://content-review-ledger-…/pr-review`).
- Keys: `pr-review/<pr>/<head_sha>.json` (immutable per SHA — bucket
  versioning is the history) and `pr-review/<pr>/latest.json` (pointer +
  current disposition state, mirrored one-way from the PR's REVIEW_STATE
  block; the PR is the disposition source of truth, S3 is the telemetry/audit
  mirror).
- Other prefixes: `pr-review/waives/` (waive log), `pr-review/state/<pr>.json`
  (SLA-sweep actions), `pr-review/runs/<date>/` (immutable run records),
  `pr-review/outcomes/<pr>.json` (finding outcomes at close; see
  `scripts/review-telemetry/`).
- Degradation contract (same as `scripts/content-review/record-review.py`):
  `PR_REVIEW_EVIDENCE_URI` unset ⇒ write local files + `::warning::`, never
  fail. The record job uploads the local copies as a workflow artifact either
  way (`if-no-files-found: error`), which is what the fork battery verifies.

Schema: `evidence-schema.json` in this directory is the documented contract;
`validate-evidence.py` is the enforcement (closed sets, evidence-required,
counts consistency). Bump `schema_version` on any breaking change and teach
readers both shapes for one transition window.

Downstream readers of `latest.json` beyond this directory: the glow-up lane's
`scripts/content-review/build-glowup-backlog.py` banks a content-review PR's
still-open / accepted-as-is / held findings and every `preexisting` row as
page debt (records reach its unprivileged worker via `select-glowup.py
--pr-review-dir`, which stamps them on the queue article).

### Finding IDs

`F<n>`, assigned by the composer in first-appearance order, monotonically
increasing per PR, never reused (the counter's high-water mark travels in the
evidence object). The update lane preserves existing IDs; new findings take
the next index. IDs are the join key across the author comment's checklist,
REVIEW_STATE, the evidence object, `/update-review` comments, and the
Sentinel's red messages.

A re-review continues above the prior high-water mark, read from the live
author card. `/new-review` clears that card first, so it reads the mark
beforehand and passes it as the `prior_high_water` dispatch input, which the
redispatch job forwards. If a forced run errors or times out before its card
publishes, its failure notice carries `<!-- REVIEW_HIGH_WATER n -->`, and the
next review takes the larger of the card and any such failure notice
(`<!-- CLAUDE_PROGRESS -->` from `github-actions[bot]`; other bot comments can
quote PR text) (`review_state.py high-water-marker`).

### Buckets

- `outstanding` (🚨 must fix or refute — blocks)
- `author-answer` (❓ only the author can answer — blocks)
- `reviewer-check` (⚠️ reviewer should look before approving — advisory)
- `preexisting` (💡 not this PR's fault — optional)

The ⚠️→❓/⚠️ split is verdict-driven in the composer: `unverifiable` →
`author-answer` (in a `content/blog/` file, the ordinary and turn-cap kinds go
to `reviewer-check` instead); `framing-drift`, low-confidence hunches, soft
cross-sibling mismatches → `reviewer-check`. The model may promote
(reviewer-check → author-answer → outstanding) with a stated reason, never
demote.

### Group questions (the new-feature carve-out)

A PR that documents a feature alongside its implementing change cites that
change in its body, and the verifier reads it. When the review's token can't
read that repository, every claim about the new behavior comes back
`unverifiable` for the same reason, and each used to become its own ❓ row and
Do-this block (pulumi/docs#22200: 85 of them, an 80 KB author card). Now:

- `verify-claims.py` probes each cited implementing ref's repository once and
  records the ones that 404 in `meta.impl_refs_unreadable`. Only a 404 counts.
- `compose-review.split_private_source_unverifiable` takes every `ordinary`
  unverifiable (not turn-cap, source-discipline, or outage) whose final route
  is pass1 (Pulumi's own product) and, when there are at least
  `GROUP_MIN_MEMBERS` (3), asks about them as one ❓: one `F<n>`, a Where cell
  of `—`, and a Do-this block the composer writes in full (Why, one Fix, and a
  collapsed per-file claim list). pass2/pass3 unverifiables keep their own
  rows, since a cited page or a public source can answer them.
- The finding's evidence record carries `members` (`{file, lines?, claim}` per
  claim). `build-evidence.refresh_facts_line` counts a group as its members, so
  the brief's **Facts** bullet doesn't call them settled. The author answers
  the group with one reply, and REVIEW_STATE holds one disposition for it.
- The block is composer-owned. The base record's `detail` holds its text, and
  `normalize-v3-draft.py` (rule 10) restores it before validation if the model
  edits or deletes it. An update-lane `retext` rebuilds Why/Fix and keeps the
  claim list.
- The verifier knows too. `build_user_message` names the unreadable refs
  instead of listing them to read, and `exec_gh_query` refuses a query against
  their repositories without running `gh`. On #22200, 98 of 236 claims had
  tried the private repo (4.3 turns each against 3.5 for other pass1 claims)
  and accounted for 60% of the run's uncached input tokens.
- A pass1 ordinary unverifiable whose own evidence or source names an
  `impl_refs_unreadable` ref (or its repo) is unverifiable only because that
  change is private. `compose-review.split_private_source_checks` puts it on
  the brief's ⚠️ list as one composed row naming the ref (several share a `—`
  row with `members`), not as a ❓ the author has to answer (#22397's F1).
- When `GH_TOKEN_IMPL_READ` is set, `verify-claims.py` retries a 404 probe
  with it, routes `gh_query` calls for those repos through it, and records
  them in `meta.impl_refs_private`; the verifier names only the ref the PR
  description gives for private evidence, with no path or quote. Absent, nothing changes.
  `claude-code-review.yml` doesn't set it: the review job runs the model and
  PR-head scripts, so it holds no `id-token` permission to fetch the token
  with.

## The card size budget

`pinned-comment.sh` refuses a card over 60,000 bytes and never splits a v3
card. `build-evidence.fit_author_card` measures the finished card in both
lanes (`build()` for the initial publish, `apply-update.py main()` for a
refresh) and, while it is over `CARD_BUDGET` (58,000, which leaves headroom for
the `%%EVIDENCE_URL%%` substitution), sheds in this order: ❓ row links, ✅
Resolved row links, ❓ Do-this blocks (never a group's), 🚨 row links, a group's
claim list (it becomes a pointer line), 🚨 Do-this blocks. Rows always stay.
A shed block leaves an italic note under its table. `fit_brief_card` does the
same for the brief's ⚠️ links.

The publish job fits both cards once more (`build-evidence.py --fit`) before
`pinned-comment.sh` sees them. `build()` runs from the PR head, so a branch cut
before the budget landed hands over a card nothing measured (#22287's was
110 KB). The publish job's copy comes from the default branch, and a card that
already fits comes back untouched.

Nothing is lost. `build()` mirrors every block into the evidence `detail`
before fitting, and the evidence page renders each finding's text, detail, and
members. When a refresh finds a fitted card (`was_fitted`),
`restore_shed_blocks` rebuilds the missing blocks from that evidence, and the
fit sheds again only what still doesn't fit. A card that shrinks gets its
blocks back.

## The REVIEW_STATE block (disposition source of truth)

Lives as an HTML comment in the bot-owned author comment:

```
<!-- REVIEW_STATE {"schema":1,"high_water":7,"findings":{"F3":{"disposition":"refuted","note":"flag exists in 3.261","actor":"cnunciato","sha":"abc123","bulk":false,"updated_at":"2026-08-31T17:00:00Z"}}} -->
```

- Dispositions: `fixed | refuted | deferred | accepted | not-applicable`
  (note required for `deferred`/`accepted`/`not-applicable` — same closed set
  as `review-worklist.py`).
- Completeness: every finding that has left the 🚨/❓ tables carries an
  entry — `resolve` → `fixed`, `hold` → `refuted`, `accept` → `accepted`,
  `concede` → `not-applicable` (note `conceded: <reason>`). An id with no
  entry is open. `concede` used to write nothing, so a card whose findings
  were all conceded shipped `{}` under a note calling them open (#21790);
  `apply-update.py` now backfills any ✅ row missing an entry on every
  refresh, so older cards heal on their next update.
- Writers: the full-review lane publishes the block with the card; only the
  update lane (`apply-update.py`) records dispositions in it. Runs of the two
  overlap routinely, so the update lane merges per finding-id (latest
  `updated_at` wins, never a whole-block overwrite) against a card re-fetched
  just before publish, and `pinned-comment.sh`'s stale-publish guard refuses
  an older composition. `bulk: true` marks an accept-everything answer
  (telemetry).
- Readers: Sentinel gate 2 (uncredentialed, fork-safe), `review-worklist.py`
  (`--body-file` / `--brief-file`), the record job's mirror into `latest.json`.
- Sentinel accepts the block only from the bot-authored comment.

## The Sentinel

`sentinel.py` + `.github/workflows/review-sentinel.yml` publish the one
blocking commit status ("Sentinel", via `publish_verdict.py` — a status,
not a check-run, because an API-created check-run can land in a check suite
GitHub later supersedes and hides). Deterministic, no model, no AWS, and —
because the workflow runs on `pull_request_target` — **never checks out or
executes PR code** (test-enforced). Beside it, one informational status per
gate (`Sentinel / review`, `Sentinel / findings`, `Sentinel / staging`)
carries that gate's one-line state, and its
"Details" link goes where you act: the author card for review and findings,
the failed or running deploy for staging, else the PR — never the Sentinel's own run page. Only
`Sentinel` is required. There is no pinned status comment any more (it
duplicated all of that and was the noisiest thing on a PR); every evaluation
deletes any copy a PR still carries (`remove_status_comments`). Gates, each
red message naming its fix:

| Gate | Green when | Red says |
|---|---|---|
| review | author card's `CLAUDE_REVIEW_HEAD` == head SHA; or mechanical (no *model* review required — branch protection still asks for an approval); or a legacy v2 review current at head (grandfather note); or, on a PR that never got a review, a lane the review pipeline skips by policy: `review:trivial` / `review:frontmatter-only` with a diff that really has that shape, or a bot author's PR on a branch the lane doesn't review. Never green on a PR that changes no files | No review yet: **pending** (the first review is usually still running; if nothing posts, `/new-review`), or red with `/new-review` once `review:error` says that run died. A stale one: push / `/update-review` / `/new-review` |
| findings | every 🚨/❓ row carrying a REVIEW_STATE disposition | the undecided ids + the `/update-review …` phrasing |
| staging | the PR changes no path on `staging_evidence.paths` (skip); or this exact head deployed to staging successfully at least once — either the `staging/pulumi-test-io` commit status is green, or a completed run of `testing-build-and-deploy.yml` at this head SHA succeeded; or, the same, at a commit the head has only merged the base into since (Base-only merges) | never "dispatch a workflow" (#22524: the staging and production deploys are one click apart). Running: **pending**, linking the run. Failed: open the linked run and click **Re-run failed jobs**, which can only redeploy staging. Workflow disabled: ask in `#docs`. Never ran: comment `/deploy-staging`. A failed dispatch's reason is quoted first |

On a `review:oversized` PR the review and findings gates skip and there is no other gate: the automated review doesn't run, so the approval branch protection requires is the only review it gets. The review gate's status and triage's `TRIAGE_OVERSIZED` comment both say so.

**There is no approver gate.** G3, as it was numbered, was the approver gate (which teams, which bots, a
repo admin, approval at the exact head), and it duplicated GitHub branch
protection's required-review rule while disagreeing with it at the edges:
it threw away an approval on every push, rebases included, and needed the
org-scoped token for team reads. Branch protection decides who can approve
and merge now, Eon included; `REVIEW.md` at the repo root tells an agent
reviewer what has to hold before it approves. The `approval:`,
`bot_approvers:` and `link_only:` config keys are hard errors with a reason.
The gate numbers are kept so status contexts and old comments still line
up. What that gives up, on purpose: branch protection here doesn't dismiss
stale approvals, so an approval survives later pushes, and a bot's approval
counts wherever GitHub counts it.

**the `staging` gate's two witnesses.** The commit status is a *report* of the deploy, not
the deploy: it is a separate API call made after the run completes, so a
cancelled runner, a lost token, or a dispatch whose `workflow_run` cascade
never fired all leave a green deploy with no status. `_staging_evidence`
therefore accepts either the status or a successful
`testing-build-and-deploy.yml` run at the same head SHA — the run record *is*
the deploy. The status is still written, because it is what shows in the
merge box with a link. A failed run-history read degrades to "no evidence"
(red), not `action_required`: red is already the conservative answer, and
escalating would misreport an API hiccup as a corrupt PR.

**What `staging` applies to.** `staging_evidence.paths` in
`.github/review-routing.yml` — a path list, NOT a subject. It used to be a
`staging_evidence: required` cell on the matrix's `infra` row, which made the
approver and the blast radius the same question and left "bend the path's
domain" as the only way to narrow the gate. The list is what can break `pulumi up`:
the Pulumi program, `run-pulumi.sh`, the `make ci_push` call chain into it,
`await-in-progress.js`, `generate-search-index.sh` (ci_push-only since PR builds
upload the index themselves), and the two deploy workflows. Everything else came
off on 2026-09-18, because a PR already runs the same pipeline in preview
mode (`make ci_pull_request_build`, then `make ci_pull_request`) — a build script is exercised for real on the
PR that changes it, and asking for a second ~9-minute deploy of the shared
stack to re-prove it is theater. What preview genuinely cannot do is
*apply*, and that gap is the whole gate. `routing.requires_staging_evidence()`
answers it per path; the matcher is segment-aware (`*` never crosses `/`)
because `fnmatch` would have made `scripts/*` match `scripts/redirects/`.

Evidence supply is `staging-deploy-auto.yml`: every same-repo, non-draft PR
that `route-pr.py` says needs staging evidence gets a deploy dispatched on
open / push, skipping when the head already has one. It calls
`staging-deploy.sh`, and so does `staging-deploy-command.yml`, the
`/deploy-staging` comment lane, so the two lanes can't drift on what they
dispatch. The comment lane deploys the PR's current head for a commenter
with write access when the head has no successful or running deploy, reacts
👀 then 🚀 (the staging gate's status links the run) or 😕 with a one-line
reason, and re-runs the Sentinel. Neither
lane holds a concurrency group across PRs: the dispatched deploys aren't
serialized, and when two overlap, the later head is the one the `staging`
gate asks about.

Conclusions are explicit about the fails-open trap: any gate ERROR (corrupt
REVIEW_STATE, a team-membership lookup failure) concludes `action_required`
— never `neutral`/`skipped`, which GitHub counts as passing for required
checks.
When the only gates still out are in flight (the first review hasn't
posted, a staging deploy is running), the conclusion is `pending` and the
`Sentinel` status posts as pending: a required status that's pending blocks
the merge exactly as a failure does, without a red X for something nobody
has to act on yet. Any red gate makes it `failure`.

**`review:waived` is authorized, not just labelled.** A waive skips every
gate, `staging` included, so applying one has to be at least as privileged as approving
something: `_waive_state` reads the actor off the label event and honors the
waive only when they are an **active member of any team in `teams:`** — any
of them, not just the one the PR routes to. Scoping it to the required team
would make a waive exactly as hard to get as the approval it bypasses, which
kills the case it most needs to cover (the required approver is the author).
It fails closed at every step — unreadable actor, failed membership lookup,
actor on no routing team — and an unauthorized waive is *refused out loud*
in the status title and the run summary rather than silently
ignored, so the same person doesn't try it twice. The membership lookup uses
the org-scoped token, which the workflow fetches from ESC only for a PR carrying `review:waived`, so an outage of that token refuses the waive
too; the summary then names a repo admin's merge as the way through. A waive over a red `staging` says so in the summary: the deploy change
hasn't been applied on staging, so the first production deploy is its first
real run.

`--update-strip` stays enforcing-only: the ⛔ strip edits the author
card and the reviewer brief, which are someone else's comments. External contributors (fork head repo — never the
author's permission level, which is `none` for GitHub Apps like workprentice)
skip `review`/`findings` per config — the approving reviewer's review is the review. The
same holds for the PRs the review lane skips by policy, as long as they never
got a review: a `review:trivial` or `review:frontmatter-only` PR whose diff
really has that shape (the Sentinel re-runs triage's `classify_pr` on the
diff rather than trust a label anyone with triage access can apply), and a
`pulumi-bot` PR on a branch the lane doesn't review (anything
but `content-review/`, `fix/broken-links-`, `vale/brand-sync-`). Renovate and
Dependabot PRs aren't governed at all (`not_governed`, below). Triage's
`<!-- TRIAGE_PROSE -->` comment rides along as advisory nits; it is required
only under `review:prose-flagged`, whose nits nobody can see without it.
Branch protection still asks for an approval in every case.

Every label the evaluator reads must also appear in `review-sentinel.yml`'s label-event filter, or it only takes effect on the next unrelated event. Rollout switch:
repo variable `REVIEW_V3_SENTINEL` is tri-state — unset = dark (no job, no
check-run, the review lanes skip their pokes; the state the file merges in),
`'report'` = report-only (conclusions `neutral` with "would be: …" in the
summary), `'1'` = enforcing. Dark is not an off switch once branch protection requires
the Sentinel status, as it does on `master` (for everyone but repo admins):
no status holds every PR. Stand the gate down with `'report'`.
`staging-deploy-auto.yml` follows the same switch. The
surface itself is `REVIEW_V3_COMMENTS` (repo-wide; the per-PR `surface:v3`
opt-in label and `REVIEW_V3_BOT_PRS` were retired 2026-09-14 once the
variable had soaked). The
check summary embeds the reviewer brief (merge-box delivery), and on red or
pending the sentinel PATCHes a strip into the author card.
With blocking findings it reads "⛔ N item(s) block merge" and names the reply
that answers them; with none, the card already says nothing blocks merge, so
the strip reads "⏳ Merge is waiting on" the red or pending gate (a deploy is
nothing the author can fix or answer), and points at the gate statuses.
A gate nobody on the PR can clear carries `Gate.stuck` (today: the staging
gate while the staging workflow is disabled). The author strip then says
"🚧 Nothing on this card needs you, but merge is still blocked", with the
reason and who can fix it, and the Sentinel writes a strip into the reviewer
brief too: "🚧 Your approval won't unblock this merge on its own". The brief
gets a strip only for stuck gates; everything else holding a merge is the
author's or already on its way. On #22959 both cards read as good to go
while the disabled workflow held the merge.

**SLA sweep** (`sla-sweep.py`, `review-sla-sweep.yml`, cron every 2 h): its own
switch is `REVIEW_V3_SLA` — the job runs only while it is `'1'` (a manual
dispatch defaults to `dry_run`). Clocks are derived fresh from the GitHub
timeline each sweep; only the actions taken are recorded, under
`pr-review/state/<pr>.json` (per-PR idempotency: warns, closes, escalations
keyed by clock epoch) and `pr-review/runs/<date>/<ts>.json` (immutable run
records the weekly digest reduces). **Before flipping the switch, create the
`review:author-stalled` label** (`.github/labels-pr-review.md` has the
`gh label create` line) — the sweep applies it on the first author warn.

**Stale PR sweep** (`stale-pr-sweep.py`, `stale-pr-sweep.yml`, daily): the
blunt backstop under the SLA sweep. Every open PR (drafts, bot PRs, and PRs
the review never ran on included) closes after `stale_prs.close_days` (30)
without movement, or `extended_close_days` (90) while it wears
`extended_label` (`review:long-running`). A heads-up comment lands
`notice_days` (7) before, and a close always waits until that heads-up is
that old, so the first run against a backlog only warns. Movement is any
commit or force-push, or a comment, review, reopen, draft/ready toggle, or
retitle by a human; bots (the routing config's `bots:`, `type: Bot`, `[bot]`
logins), labels, and review requests never count. No state of its own: the
heads-up comment carries `<!-- STALE_PR_SWEEP:warn close_days=N -->`, which
is enough to answer "warned since it last moved, for this window" from the
timeline alone. Its switch is `STALE_PR_SWEEP` (`'1'` on; a manual dispatch
defaults to `dry_run` and writes the would-be actions to the step summary).
**Before flipping it, create the `review:long-running` label** — the close
comment tells people to apply it. It runs as pulumi-bot so its closes fire
`pr-closed.yml` (cleanup and the review-outcome record), which is also why
its comment copy must never contain a review command or `@claude`.

One lane makes the `staging` gate's evidence, and a second records it.
`staging-deploy-auto.yml` dispatches a deploy for every same-repo PR on
`staging_evidence.paths` (not every `domain:infra` PR — the two sets are
deliberately different) on open/push, via `staging-deploy.sh`, which
dispatches the existing testing deploy at the PR head branch and exits
without writing any status. A retry is a re-run of that "Build and deploy
testing" run, or a fresh dispatch of it at the head branch by anyone with
write access (`gh workflow run testing-build-and-deploy.yml --ref <branch>`,
or `/pr-review --act --deploy N`); every lane below treats it exactly like
the automatic one. Nothing serializes deploys of the shared staging stack:
when two overlap, the later head is the one `staging` asks about.

`staging-status.yml` writes the *terminal* status — one writer, a
`workflow_run` listener on "Build and deploy testing" — and then pokes the
Sentinel so `staging` is re-scored against the finished deploy. It lives outside
the dispatched run on purpose: a `workflow_dispatch` executes the workflow
file from the ref it is dispatched at, so the in-run job this replaces
silently did not exist for a PR branch cut before it merged (#21676). **The
rule: anything that must work for a PR branch of any age belongs in a
default-branch-triggered workflow** — `workflow_run`, `schedule`,
`pull_request_target`, or a dispatch pinned to the default ref. Its
`workflow_dispatch` entry (`run_id`, optional `pr_number`) backfills a
status for a deploy that already finished.

## Base-only merges and rebases

`restamp-base-merge.py` carries a v3 review across a push that only merges
the base or rebases onto it: every commit after the card's
`CLAUDE_REVIEW_HEAD` is a merge or changes nothing (an empty "kick CI"
commit, same tree as its parent), or the reviewed head is gone from the
commit list because the branch was rebased (`history_allows_carry`), AND the
PR's `+`/`-` lines at the reviewed head equal the ones now (the same
test `/pr-review` uses in `collect.py`). The test lives in `sentinel.py`
(`history_allows_carry`, `same_diff`, `patchless_file_changed`), because the
Sentinel applies it too: `staging` carries a staging deploy from such a commit to
the head. Before that, clicking "Update branch" spent a second staging
deploy (#22506), an empty commit reset the review and the deploy (#22524),
and a rebase to clear a changelog conflict reset the review on a one-line
PR (#22397). Both reads happen only when the gate would otherwise
be red, and any read that fails leaves it red. `staging-deploy-auto.yml`
does not apply the carry, so it still dispatches a (redundant) deploy for
such a push; `staging` doesn't wait for it. It moves the card's head carriers —
the marker and the sub line's `head commit` — and nothing else, so the
composition stamp still orders it for the stale-publish guard. Callers:
`claude-code-review.yml`'s `mark-stale` (instead of staling; then pokes the
Sentinel) and `review-label-reconcile.yml` (before staling, and in its
un-stale sweep; it re-dispatches the Sentinel after either repair). Any read
it can't make answers "not base-only", and so does a large or binary file
(no `patch`) whose blob changed. It re-reads the card just before writing and
backs off if a refresh published in the meantime; a change confined to the
Sentinel's strip doesn't count (the Sentinel rewrites it on the same push),
and the restamp is written onto the fresh body. `update_strip` likewise
re-reads the card before its PATCH. Without both, the two writers raced on
every base merge and the loser left `review` red until the 2-hourly reconcile
sweep (caught fork-testing #22555). Before it,
#21673's master merge left a clean review at `review:stale` with nothing
scheduled to clear it.

**One-time cleanup.** `cleanup-review-leftovers.py --repo pulumi/docs`
(dry run; `--apply` to write, `--extra-pr 2` to also sweep the stray
Sentinel status comment the old `workflow_run` resolution posted on #2)
lists what the pre-fix loop left on open PRs: `review:stale` on a review that
is current (or current across a base merge), `Review errored` notices from
before the live card was composed (its `updated` stamp, not the comment's
edit time), and legacy v2 pages beside a v3 card. Meant to be run
once by a maintainer, not scheduled.

## Superseded handoffs

The model job hands its validated review to the credentialed publish job as
an artifact stamped with the SHA it checked out. `handoff_guard.py` compares
that SHA with the live PR head at publish time and returns one of three
actions; the workflow owns the side effects of each. `publish` is the normal
path. `redispatch` (head moved) rests the label at `review:stale`, cleans up
the spinner, check-run and any `/new-review` confirmation (a requested run's
👀 on the request stays for the re-run to own), and hands off to
the `redispatch` job, which waits for the head to be quiet for `SETTLE_S`
and dispatches a fresh review at it with `supersede_depth` incremented.
`rest` (head moved AND this run is already `MAX_DEPTH` re-dispatches deep)
stops there and rewrites the spinner (or, for a requested run, clears the 👀
and comments to the requester) to say how to refresh by hand. One full
review per supersession, never per push: re-triggering on `synchronize` and
letting `cancel-in-progress` sort it out would burn a partial model run for
every push in a train. Before this guard learned to reset the label (#21642)
a superseded publish exited 0 with `review:in-progress` still on the PR and
nothing scheduled to replace it; `review-label-reconcile.yml` now also sweeps
that orphan (in-progress for 30+ minutes with no live spinner comment and no
bot 👀 on a request).

## Lane routing

`.github/review-routing.yml` (repo root config, schema-versioned) maps
subject × change type → required approver team, with an ordered
`overrides:` list consulted first, per path. Subjects come from
`classify_path()` (shared with triage) applied to **live file lists**, never
labels. `routing.py` fails closed on any config it cannot validate.

**`classify_path()` says what a file IS; `overrides:` says who owns it.**
Keeping those separate is the rule two misroutes bought on 2026-09-18.
pulumi/docs#21723 fixed a Hugo bug blanking the Responses section of the
Cloud REST API reference: `layouts/` is `domain:frontend`, which routes to
marketing "who own how the site looks" — true of marketing chrome, false of
the templates that render the API docs. pulumi/docs#21718 fixed a Get
Started page: `content/docs/` is one subject with one owner, and Get Started
is part of the marketing funnel. Both are the same shape — a subject whose
path prefix spans more than one owner.

#21723 is why the fix belongs at the ownership layer rather than in the
classifier: its domain was *correct* (it is a template and wants the
Hugo/dark-mode review criteria) and only its approver was wrong.
Reclassifying it would have fixed the routing by breaking the review. An
override moves the approver and leaves the subject, and therefore the
criteria, alone — `resolve_lanes` records it in `overridden` (path → role)
with the subject still in `subjects`. So: do not bend `classify_path` to
answer an ownership question. Add an override, with the `why` the schema
requires.

The same resolution has two consumers. The Sentinel resolves it itself from
live API state to decide whether `staging` applies. Triage resolves it through
`route-pr.py` and *requests* those teams as PR reviewers — each team once
per PR, on open / ready **or on the push that first makes it required**.

The rule is "ask a team that has never been asked on this PR", and the
distinction from "not currently requested" is load-bearing. Assignments stay
sticky: a team that reviewed (GitHub drops it from `requested_teams` when it
does) or that a human un-requested is never re-pinged, because a re-request
on every push is the notification noise v3 exists to remove. The test is
therefore the timeline's `review_requested` events, not the PR's current
`requested_teams`.

What that buys is the case the open/ready-only version missed. The Sentinel
resolves from live paths on every evaluation, synchronize included, so a
push that WIDENS the path set — a docs PR that grows a `layouts/` file —
introduced a lane nobody had been told about. A first request for a
newly-routed team is not a re-request; it is the notification that was
missing.
Rollout switch: repo variable `REVIEW_V3_ROUTING` — `'1'` turns on both the
reviewer request and triage's synchronize label-delta pass; unset (how it
ships) means a push runs no triage pass and no team is ever requested, so
the matrix is enforced at the merge box without anyone having been told.
The request needs the **org-scoped** `PULUMI_BOT_TOKEN` (minted from ESC in
`claude-triage.yml`): the `requested_reviewers` endpoint resolves `org/slug`
against the org, which the repo-scoped `GITHUB_TOKEN` cannot do. Without it
the step logs the teams it would have requested and routes nobody — it is an
assist, never a gate.

Subjects (closed set, all seven required in the matrix): `docs`, `blog`,
`website`, `programs` (docs-guild, the blog team, or marketing per the
matrix), `infra` — exactly the build and deploy pipeline (`infrastructure/`,
`.github/workflows/`, `scripts/`, Makefile, bundler config): tools approves
(a staging run is a separate, path-keyed question — see `staging` above) —
`frontend` — the rendering layer (`layouts/`, `theme/`, `assets/`,
`static/`): reviewed under the infra criteria, approved
by marketing, never a staging run — and `other`, the classifier's fallback
(repo plumbing such as `.claude/`, `styles/`, generated `data/` files): tools
approves, so an infra PR that also touches plumbing dedupes to one team.
Content-serving `data/` files (docs nav, blog taxonomies, author bios, the
pricing matrix) classify with the content they serve; the map is
`CONTENT_DATA_EXACT` in `triage-classify.py`.

**Every governed PR is routed.** `none` matrix cells are a config error, so
`resolve_lanes` always returns at least one role and triage always has a
team to request. `mechanical` skips the *model* review at `review` and nothing
else. Who may *approve* is branch protection's call, not this config's: the
matrix picks who gets requested, who the SLA sweep chases, and who the brief
names.

The reason is worth keeping: the Sentinel was never the gate that decided
who can approve. GitHub's required-review rule is, and it
does not read `review-routing.yml`. So the two shortcuts that used to mean
"no human" — a `none` cell and the `auto_approve` clean-brief rule — never
removed the human. They removed the *reviewer request*, told the author
nobody was needed, and left a PR that read green and could not merge until
somebody stamped it by hand. Both are deleted; `auto_approve` is a hard
config error now, and nothing ever consumed the `auto_approved` verdict
field it set.

One optional config block still shapes what the Sentinel governs:

- `not_governed:` — the automated processes the Sentinel does not gate at
  all. The check concludes `success` titled "Not governed" with no gates
  evaluated and `governed: false` in the verdict JSON. `authors:` matches the
  PR author alone (the dependency bots, Renovate and Dependabot). `generated_updates:` is pulumi-bot's
  generators, decided per PR by `sentinel.generated_update_check`: the PR is
  pulumi-bot's, carries `automation/merge` applied by pulumi-bot, sits on a
  branch a lane names, changes only that lane's `paths`, has no push from
  outside `pushers`, and every push landed during a run of the lane's
  `workflow` on the default branch. What makes these safe is not that they are bots: it is
  that `auto-approve-for-auto-merge.yml` posts a real approval and the
  generating workflow arms `gh pr merge --auto`, so they satisfy the repo's
  required-review rule for real. That workflow asks the same function
  (`approve-generated-update.py`), approves the commit it checked, and
  dismisses its approval when a later event finds the PR no longer
  qualifies. A PR that claims a lane and fails the check is governed, and the
  Sentinel's summary says which part failed. pulumi-bot's content-review,
  glow-up, and broken-link PRs claim no lane and are governed, routed, and
  need a human — as are `workprentice[bot]`'s, `github-copilot[bot]`'s,
  `eon-pulumi-agent[bot]`'s, and `eon-pulumi[bot]`'s.
  The dependency bots in `authors:` are the exception: `pulumi-renovate-approve`
  approves the Renovate PRs that automerge, and a maintainer approves and
  merges the rest by hand. They're exempt because the review lane skips dependency bumps, and gating
  them on a review that never runs would leave them stuck.

`review:prose-flagged` (triage's Haiku + Vale pass on a short-circuited PR)
demotes a mechanical PR to substantive inside the Sentinel — the bar cannot
see labels. It reads the diff shape plus, in the Sentinel only, the head
version of each changed markdown file (fetched as data) to tell whether a hunk
starts inside a code fence, as triage does from its checkout; `analyze.py` and
`sla-sweep.py` read the diff alone, which errs toward substantive.
The bar itself also refuses edition-feature rewrites Layer A cannot see:
any change under `content/docs/support/faq/` or `content/what-is/`, and any
added line naming an edition ("the Enterprise edition") or pairing
"edition(s)" with a feature verb. Those reasons demote only; the marketing
claims overlay still keys on the `pricing-sensitive` paths alone.

## The /pr-review queue

The maintainer skill `/pr-review` (`.claude/commands/pr-review/SKILL.md`) is
a batch adjudication surface over every open PR. Its deterministic half lives
here so it is covered by `make test-review-pipeline`; the model writes only
the per-row judgment calls, as a JSON file the analyzer merges.

| Script | Role |
|---|---|
| `gh_client.py` | GitHub adapter: `gh` subprocess, REST with `GITHUB_TOKEN`/`GH_TOKEN`, or a snapshot directory (`<dir>/GET/<endpoint>.json`; writes go to `writes.jsonl`). `search_author_q()` owns the `author:app/<slug>` rewrite for GitHub App authors. `record_dir=` mirrors live reads into the snapshot layout. |
| `pr_review_config.py` | `~/.pr-review.yml` (`me:` lanes, `stamp_max_lines`, `stale_date_days`, `link_fixes`, and `board_url`, which the skill reads to republish one board); routing itself stays in `.github/review-routing.yml`. |
| `collect.py` | Facts → `.pr-review-queue.json`: PR metadata, files + patches, `mergeable_state` (re-asked while `unknown`), check rollup, reviews, the parsed pinned review (`review-worklist.py`, both surfaces), `REVIEW_STATE`, triage prose, reviewed-head SHA, preview URL + per-page links, trust axes / risk tier / AI-suspect (ported from the retired pr-review shell scripts). A legacy (v2) review too long for one comment is split across several, each stamped `<!-- CLAUDE_REVIEW k/N -->`; `sentinel.legacy_pages` collects every page and `_find_legacy_comment` returns them joined in page order (via `review-worklist.join_pages`), so `review.pages` / `review.pages_missing` say how many there were and which GitHub did not return. Reading page 1 alone hid every finding on a split review, because the findings sections are the tail of the document. Cache under `/.pr-review-cache/<pr>/` per (head SHA, updated_at). |
| `analyze.py` | One verdict per PR (`stamp` / `judge` / `route` / `blocked`), reason codes (`REASON_CODES`), row actions — every verdict carries one; cross-PR collision clusters (overlap vs same-file), directional link conflicts against the Hugo `aliases:` map (`frontmatter-validate.build_global_maps`), duplicates, stale blog dates, stale brief summaries. A PR whose requested reviewers are humans other than the approver (`GET /user`, or `--approver`) is `handed_off`: it keeps its verdict but the renderer folds it into a "Waiting on others" list, and collisions against it are advisory (`:theirs`). A PR the approver already sent back with nothing pushed since is `waiting_on_author` (`sent-back:<date>`) and folds into "Waiting on the author"; the approver's own PR is `author:self` (route only). `--judgments FILE` merges the model's judge output without lowering a verdict, except that judging every open 🚨 with a resolvable disposition and a note lifts a `blocked` row. A review that did not arrive whole — a missing page, or a card whose tally declares more findings than its sections parsed into (`counts_shortfall`) — is `blocked` with `review:unreadable:<why>` and a `--rerun` unblock, never `judge`, where `--force` would merge over findings nobody saw; a review that merely parsed into nothing with nothing to corroborate it gets the weaker `review:parse-confidence:low` stamp gate. Each cluster carries a recommendation (consolidate / chain / ignore / theirs), and `attach_cluster_actions` puts it on the row it belongs to as a decision: the chain (`--chain C1`, `covers: [next]`) on its lead, only where `only_collisions_hold()` — `gate_fails` records every stamp gate a row missed, and `--chain` approves the lead with `--force`, so a lead held by anything but the cross-PR gates gets no chain button; the consolidation on the newest sweep. `do_next` lists the same moves plus the send-back / close / route / stamp batches and a batch per mechanical unblock (`unblock` / `refresh` / `rerun` / `rerun-checks`), one command each; only `--terminal` prints it — the board has no batch strip. Two invariants hold over `do_next`: no entry names a row the board does not render (built from the same set `render_board` groups), and no entry offers an approval that needed a judgment call. A row a workflow opened (`author:generated`) that still carries open findings and whose branch `act.push_allowed` permits also gets a `handoffs` entry: `/address-review N`, an interactive run rather than an `act.py` fragment. |
| `render.py` | Board HTML (published as an Artifact), one PR's detail page, or `--terminal`. Server-side rendered, one `esc()`, queue inlined as JSON, no network. Rows are grouped owner → domain and ordered by PR number inside a group. The board's buttons compose one `--act` command (approve buttons fold into a single `--stamp` list, reasons are scoped as `--reason "N=…"`, no fragment repeats); a `handoffs` button composes on a second line of its own (`/address-review N`) and never joins `--act`. There is no batch strip: every decision is a row button, and a chain button (`data-covers`) marks the next link "covered" while it is lit and goes out if a decision is picked there. A blocked row with no unblock says "no action available" and is tallied. `--terminal` carries the same facts — wrapped reasons, blockers, open findings, judgments, every action's fragment, the `do_next` batch commands, cluster members, both waiting lists. Fenced code blocks in a finding render as `<pre>`. |
| `act.py` | Plan → preview → execute (plan schema 2: every comment, review body and suggestion is rendered into the step at plan time, and execute sends exactly that; identical fragments dedupe, two decisions on one PR are refused). A non-dry-run `--execute` moves the plan to `*.executed.json` before the first write, so a plan runs once, and planning refuses to overwrite an unrun plan under `relay.MAX_AGE_S` old unless `--replace-plan` (a second batch takes its own `--plan-out`). Every write is preceded by a preflight that re-reads the PR (open, head unchanged); a failed one skips that step and the batch continues; `--dry-run` runs the preflights and lists the writes, sending none and never running git. `--stamp` (repeatable, `N:merge` / `N:no-merge` per PR; per-PR preflight immediately before each squash-merge — mergeable, checks green with the Sentinel polled separately after the approval, no changes-requested by anyone else, no unanswered 🚨 on a live re-read of the cards; humans approve-only without `--merge-humans`; `--approve-note` appends a sentence), `--request-changes` (a changes-requested review from the row's judgments), `--chain C1` (the first link through `--stamp`'s own path, the next link's unblock `requires` that merge), `--route`, `--unblock` and `--fix` (a temporary detached worktree, `push HEAD:<branch>`, merge commits only, never the person's checkout; `--fix` re-reads the raw review comments, skips outdated suggestions, applies bottom-up), `--close` (repeatable; `--superseded-by M` or `N:M`), `--reason "N=text"`, `--ask-fix` (one `/update-review fix <ids>` comment naming the row's open findings — the batched counterpart to the `/address-review` handoff; refused when nothing is open), `--refresh`, `--rerun`, `--rerun-checks`, `--render` (`screenshot.mjs`), `--deploy`. A conflicted `--unblock` posts the conflicted files on the PR under `<!-- PR_REVIEW_UNBLOCK_CONFLICT -->`, keyed to the head it tried, so the abort is on the record rather than only in stdout; `collect.unblock_conflict` reads it back while it still describes the head, and the row then carries `unblock:refused:conflict` instead of re-offering a merge that will stop on the same files. Attribution footer on every posted comment except the approval body. |
| `relay.py` | The board's comment relay. Published with the `comments` capability, the board's **send to Claude**, **confirm & run**, **discard** and **refresh board** buttons post a relay comment to the watching Claude session; `parse()` is the closed grammar those comments are read against (`plan` + one `/pr-review --act` line, validated by `act.build_parser()` with the operator's flags — `--in`, `--plan-out`, `--execute`, `--backend`, `--snapshot-dir`, `--dry-run`, `--replace-plan` — refused; `confirm`/`cancel` + a 16-hex plan digest; `refresh`). `plan_digest()` hashes the plan file's bytes; `act.py --execute PLAN --expect-digest D` runs a plan only while it still hashes to D and is under `MAX_AGE_S` old, and moves it to `*.executed.json` before the first write, so a second Confirm runs nothing. `render.py --pending-plan/--pending-preview/--relay-thread/--last-run` puts the preview and the last report on the board. |
| `screenshot.mjs` | Playwright screenshot helper (`NODE_PATH=/opt/node22/lib/node_modules` on a web session). |

Tests: `test_gh_client.py`, `test_collect.py`, `test_analyze.py`,
`test_render.py`, `test_act.py`, `test_relay.py` (plus the jsdom harnesses `test_render_composer.js` and `test_render_relay.js`, run from `test_render.py`) — pytest, and each script's `--self-test`
runs the matching file's `run_standalone()`. Fixtures come from
`.claude/commands/docs-review/scripts/testdata/` (the v3 author/brief pair,
the legacy monolith, the normalize-pr* triples) plus in-module PR specs
expanded into a snapshot directory by `test_collect.make_snapshot()`, so
every suite sees exactly the record `collect.py` writes.

The queue never runs a local review refresh: a stale v3 review is a blocked
row with a `--refresh` action (`/update-review …`), and `pinned-
comment.sh upsert` is never called on a v3 PR.
