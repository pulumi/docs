const fs = require("fs");
const path = require("path");
// @octokit/rest is required lazily inside waitForInProgressRuns so that requiring
// this file (as scripts/await-in-progress.test.js does, to reach dropStaleRuns)
// does not need the dependency installed. Nothing at module scope talks to GitHub.

// How long to sleep between checks for other in-progress runs.
const pollIntervalMs = 60000;

// Stop waiting after this long. A deploy runs ~9 minutes, so a healthy queue
// never approaches it; hitting it means a predecessor is wedged.
const maxWaitMs = 45 * 60 * 1000;

// Ignore runs too old to still be executing.
//
// Sizing this needs care, because run age is not job runtime. GitHub kills a job
// at its timeout -- six hours by default -- but that clock starts when the job
// gets a runner, and time spent queued is not counted against it. So a run that
// waited a long time for a runner can be older than six hours while its deploy
// job is genuinely executing and holding the stack. Six hours would be the wrong
// number here, and calling it a guarantee would be wrong twice.
//
// 48 hours is the bound instead: comfortably beyond any plausible queue wait plus
// a full six-hour job, and still two orders of magnitude below the ages actually
// seen here (27 to 181 days). It is a heuristic, not a proof, so it is worth being
// precise about the worst case if it ever does skip a live run: the loop below
// already gives up after maxWaitMs and proceeds regardless, so the only thing this
// filter can change is *when* a run stops waiting, never *whether* it does. The
// downside is bounded by behavior that already exists.
//
// This exists because three wedged runs accumulated here by 2026-09, all reported
// by the API as `queued` and none of them ever started:
//
//     23509983446  build-and-deploy.yml          queued since 2026-03-24
//     31117840729  build-and-deploy.yml          queued since 2026-08-06 (cancelled)
//     32907599016  testing-build-and-deploy.yml  queued since 2026-08-25
//
// Two of them cannot be cleared at all: cancel, force-cancel and delete all refuse
// ("Cannot cancel a workflow run that has not been queued yet", HTTP 409/403), so
// filtering them here is the only available remedy.
//
// They are not a cosmetic problem. The sole early exit from the wait loop is
// `recent.length === 0`, and a run that never completes is permanently lower-id
// than every new run. So from 2026-09-18, when `queued` joined the status query and
// these became visible, every deploy waited out the full maxWaitMs and then
// proceeded regardless: 40 consecutive production runs went from ~9 minutes to a
// median of 54, and the serialization this script exists to provide was silently
// switched off for three days. Three 409 stack conflicts on 2026-09-21 were the
// first symptom anyone traced back here.
const maxRunAgeMs = 48 * 60 * 60 * 1000;

// A run that is still `queued` with no jobs at all after this long is a ghost, and
// is dropped without waiting out maxRunAgeMs.
//
// A healthy run has jobs from the moment GitHub expands the workflow file, a few
// seconds after the run is created. Waiting for a runner or for environment
// approval does not change that: those jobs are listed with status `queued` or
// `waiting`. The ghosts above are the other kind. Run 46595888111 sat `queued` with
// zero jobs from 2026-12-01T07:08Z, and every testing deploy behind it ran out the
// full maxWaitMs, because 48 hours is far too long to pay that toll on each deploy.
//
// The hour is there for a GitHub incident that slows workflow expansion. It is a
// judgment call: the API keeps no history of how long real runs spend at zero jobs.
// The cost of misjudging is bounded the same way as maxRunAgeMs: this filter only
// changes whether a deploy waits, never whether it deploys, and run-pulumi.sh
// retries the stack lock and refuses to publish over a newer run.
const ghostMinAgeMs = 60 * 60 * 1000;

function runStartedMs(run) {
    return Date.parse(run.run_started_at || run.created_at);
}

// Runs old enough to be ghosts if they turn out to have no jobs. Only these are
// worth a jobs lookup. Exported for tests.
function ghostCandidates(runs, nowMs) {
    return runs.filter(run => {
        const startedAt = runStartedMs(run);
        return run.status === "queued"
            && !Number.isNaN(startedAt)
            && nowMs - startedAt > ghostMinAgeMs;
    });
}

// Drop runs older than maxRunAgeMs, logging each one. Exported for tests.
//
// The logging is not incidental. The old line reported only a count -- "Found 5
// other job(s)" -- so a queue holding a run from March looked exactly like a busy
// afternoon. Naming what is being waited on is what makes the next wedged run take
// minutes to diagnose instead of three days.
//
// `warned` carries the run ids already announced, so a caller polling once a minute
// reports each wedged run once rather than on every pass. That is not just noise
// control: GitHub renders at most 10 warning annotations per step, and 45 repeats
// of the same run would push the "giving up on the queue and proceeding" warning --
// the one that actually explains a failed deploy -- off the end of the list.
//
// A run whose timestamp is missing or unparseable is treated as live: this filter
// should only ever remove a run it can prove is too old, and waiting needlessly is
// the safe direction to fail.
//
// `jobCounts` maps run id to its number of jobs, for the runs ghostCandidates
// returned. A run with no entry is never treated as a ghost, so a failed lookup
// falls back to the age bound alone.
function dropStaleRuns(runs, nowMs, log = console.log, warned = new Set(), jobCounts = new Map()) {
    const ghostIds = new Set(ghostCandidates(runs, nowMs)
        .filter(run => jobCounts.get(run.id) === 0)
        .map(run => run.id));
    return runs.filter(run => {
        const startedAt = runStartedMs(run);
        if (Number.isNaN(startedAt)) {
            return true;
        }
        const ageMs = nowMs - startedAt;
        if (ghostIds.has(run.id)) {
            if (!warned.has(run.id)) {
                warned.add(run.id);
                log(`::warning::Ignoring ${run.html_url} (status ${run.status}, created ` +
                    `${Math.round(ageMs / (60 * 1000))}m ago, 0 jobs): a run still queued ` +
                    `with no jobs after this long never started, so it is not holding the ` +
                    `stack. It should be cancelled, or reported to GitHub if it refuses to cancel.`);
            }
            return false;
        }
        if (ageMs <= maxRunAgeMs) {
            return true;
        }
        if (!warned.has(run.id)) {
            warned.add(run.id);
            log(`::warning::Ignoring ${run.html_url} (status ${run.status}, started ` +
                `${Math.round(ageMs / (60 * 60 * 1000))}h ago): far older than a job can ` +
                `run, so it is wedged rather than holding the stack. It should be ` +
                `cancelled, or reported to GitHub if it refuses to cancel.`);
        }
        return false;
    });
}

// Where we record the number of seconds this run spent parked in the queue. The
// build-duration alert (scripts/ci-build-duration-alert.sh) reads this file and subtracts
// the wait from the wall-clock time of the "Build and deploy" step, so a backed-up queue
// doesn't get reported in Slack as a slow build. A missing file means "no wait." Honors
// CI_BUILD_QUEUE_WAIT_FILE so the writer and the alert script's reader can't drift apart.
const queueWaitFile = process.env.CI_BUILD_QUEUE_WAIT_FILE
    || path.join(__dirname, "..", ".build-queue-wait-seconds");

// Wait for any in-progress run of the same workflow — on ANY branch — to complete before
// proceeding. What this serializes is the `pulumi up` in run-pulumi.sh, and the thing that
// needs serializing is the Pulumi stack it updates, which is a property of the workflow
// (one stack per workflow: www-testing for testing-build-and-deploy.yml, production for
// build-and-deploy.yml), NOT of the branch. Two runs of the same workflow on two different
// branches update the same stack.
//
// This used to pass `branch` to listWorkflowRuns, so it only ever waited for a run on the
// *same* branch. That made it blind to exactly the collision it exists to prevent: on
// 2026-09-17 a dispatched staging deploy for PR #21698 (branch fix/broken-links-2026-09-17,
// run 35266933458) and a master push (run 35266996109) overlapped by 39 seconds, each
// reported "Found 0 other job(s) running", and the second one into `pulumi refresh` died on
//
//     error: [409] Conflict: Another update is currently in progress.
//
// after having already built the site and synced the bucket — ~7 minutes in, and reported
// on the PR as failed staging evidence for a two-line redirect change.
//
// Dropping the branch filter is safe against deadlock because the wait is strictly
// ordered: a run only ever waits for runs with a LOWER id, so the oldest in-flight run
// never waits for anybody. Inspired by https://github.com/softprops/turnstyle.
async function waitForInProgressRuns() {

    // See https://docs.github.com/en/free-pro-team@latest/actions/reference/environment-variables
    // for an explanation of each of these variables.
    const githubToken = process.env.GITHUB_TOKEN;
    const currentRunID = parseInt(process.env.GITHUB_RUN_ID, 10);
    const workflowName = process.env.GITHUB_WORKFLOW;
    const [ owner, repo ] = process.env.GITHUB_REPOSITORY.split("/");
    // Both statuses that hold the stack. `in_progress` alone left a hole the
    // branch fix below did not close: a QUEUED run (waiting for a runner, or
    // waiting on environment approval) is not returned by
    // `status=in_progress`. Run 100 queued while 101 is running → 101 lists
    // in-progress runs, sees none, proceeds; 100 then starts, sees 101, and
    // discards it because 101 > 100 — both enter `pulumi up` on the same
    // stack and one takes the 409 this script exists to prevent. Queued runs
    // are the common case precisely when the queue is backed up.
    const statuses = ["in_progress", "queued", "waiting"];

    const { Octokit } = require("@octokit/rest");
    const octokit = new Octokit({
        auth: githubToken,
    });

    // Resolve the current workflow's ID from the run itself. Looking it up by name in
    // listRepoWorkflows was a paginated search that only ever read the first page of 30:
    // the repo has more workflows than that, and the API lists disabled workflows last,
    // so a workflow that was disabled while a run was in flight (or that simply sorted
    // past page 1) came back undefined and this script crashed after the bucket was built
    // but before `pulumi up`. The run already knows which workflow it belongs to.
    const currentRun = await octokit.rest.actions.getWorkflowRun({ owner, repo, run_id: currentRunID });
    const workflow_id = currentRun.data.workflow_id;

    let waitedMs = 0;

    // Shared across poll iterations so each wedged run is announced once per
    // deploy rather than once per minute. See dropStaleRuns.
    const warnedStaleRuns = new Set();

    while (true) {
        // Fetch every run of this workflow that is holding or about to hold
        // the stack. No `branch` filter: the stack is shared by every
        // branch's run of this workflow. See the header comment.
        const pages = await Promise.all(statuses.map(status =>
          octokit.paginate(
            octokit.rest.actions.listWorkflowRuns.endpoint.merge({
              owner,
              repo,
              workflow_id,
              status,
            })
          )
        ));
        const byId = new Map();
        for (const run of pages.flat()) {
            byId.set(run.id, run);  // a run can change status between calls
        }
        const now = Date.now();
        const jobCounts = await countJobs(octokit, owner, repo,
            ghostCandidates([...byId.values()], now).filter(run => run.id < currentRunID));
        const runs = dropStaleRuns([...byId.values()], now, console.log, warnedStaleRuns, jobCounts);

        // Sort in-progress runs descendingly, excluding the current one.
        const recent = runs
            .sort((a, b) => b.id - a.id)
            .filter(run => run.id < currentRunID);

        console.log(`Found ${recent.length} other ${workflowName} job(s) running or queued (all branches).`);

        if (recent.length === 0) {
            break;
        }

        const [ mostRecent ] = recent;
        if (waitedMs >= maxWaitMs) {
            // Proceeding is the lesser evil: a 409 fails one deploy loudly,
            // where an unbounded wait parks this job until the six-hour
            // default and fails it with nothing to read.
            console.log(`::warning::Waited ${Math.round(waitedMs / 60000)}m for ` +
                `${mostRecent.html_url}; giving up on the queue and proceeding. ` +
                `A [409] Conflict here means that run is still holding the stack.`);
            break;
        }
        console.log(`Waiting for ${mostRecent.html_url} to complete before continuing.`);
        await new Promise(resolve => setTimeout(resolve, pollIntervalMs)); // One minute.
        waitedMs += pollIntervalMs;
    }

    const waitedSeconds = Math.round(waitedMs / 1000);
    console.log(`Continuing. Waited ${waitedSeconds}s for other runs to finish.`);
    recordQueueWait(waitedSeconds);
}

// Looks up how many jobs each run has. Re-checked on every poll, so a slow run that
// gets its jobs later is waited on again. A failed lookup leaves the run out of the
// map, which keeps it in the queue.
async function countJobs(octokit, owner, repo, runs) {
    const counts = new Map();
    await Promise.all(runs.map(async run => {
        try {
            const { data } = await octokit.rest.actions.listJobsForWorkflowRun({
                owner, repo, run_id: run.id, per_page: 1,
            });
            counts.set(run.id, data.total_count);
        } catch (error) {
            console.log(`Unable to list jobs for ${run.html_url}: ${error.message}`);
        }
    }));
    return counts;
}

// Records the queue wait for the build-duration alert. Best-effort: failing to write this
// file must never fail the deploy, so we log and move on.
function recordQueueWait(seconds) {
    try {
        fs.writeFileSync(queueWaitFile, `${seconds}\n`);
    } catch (error) {
        console.log(`Unable to record the queue wait in ${queueWaitFile}: ${error.message}`);
    }
}

// Unhandled errors that happen within Promises yield warnings, but do not (yet) cause the
// process to exit nonzero. Since we want this script to fail loudly when something goes
// wrong, we listen for unhandledRejection events and rethrow, exiting 1.
// https://nodejs.org/api/process.html#process_event_unhandledrejection
process.on("unhandledRejection", (error) => {
    throw error;
});

// Only run when invoked directly (`node ./scripts/await-in-progress.js`, as
// scripts/ci-push.sh does), so the test file can require dropStaleRuns without
// the script trying to talk to GitHub on import.
if (require.main === module) {
    waitForInProgressRuns();
}

module.exports = { dropStaleRuns, ghostCandidates, countJobs, maxRunAgeMs, ghostMinAgeMs };
