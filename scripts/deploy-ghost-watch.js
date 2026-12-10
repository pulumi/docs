// Reports the deploy workflow problems nothing else in the repo can see:
// ghost runs and toggled workflows. Run hourly by .github/workflows/deploy-ghost-watch.yml,
// which posts the report to #docs-ops when there is one.
//
// A ghost is a run that GitHub created while it still saw the workflow as disabled:
// a dispatch within a second or two of re-enabling it (GitHub Support ticket 5086521).
// It sits in `queued` with no jobs forever, and cancel, force-cancel and delete all
// refuse it. await-in-progress.js stops waiting on one after ghostMinAgeMs, but only
// GitHub Support can clear it, and they need the run id. So this names each ghost
// once, in the hourly run after it becomes one, and again in the daily digest until
// it's gone.
//
// Toggling a deploy workflow is what makes ghosts, so a deploy workflow that is
// disabled, or whose state changed in the last hour, is reported the same way.
// Hold staging with the `staging:hold` label instead (BUILD-AND-DEPLOY.md).
//
// No dependencies: Node's fetch and GITHUB_TOKEN. Nothing at module scope talks to
// GitHub, so the test file can require the pure functions.

const fs = require("fs");
const { ghostCandidates, ghostMinAgeMs } = require("./await-in-progress.js");

const deployWorkflows = ["build-and-deploy.yml", "testing-build-and-deploy.yml"];

const hourMs = 60 * 60 * 1000;

// The minute past each hour that deploy-ghost-watch.yml's cron fires.
const cronMinute = 41;

// The UTC hour whose run is the daily digest: everything still wrong, new or not.
const digestHourUtc = 15;

// The hour an hourly run reports on: from the scheduled time of the previous run to
// the scheduled time of this one. Windows are pinned to the schedule rather than to
// when a run happened to start, so a late run neither repeats nor skips anything.
function reportWindow(nowMs) {
    const end = new Date(nowMs);
    end.setUTCMinutes(cronMinute, 0, 0);
    if (end.getTime() > nowMs) {
        end.setTime(end.getTime() - hourMs);
    }
    return { startMs: end.getTime() - hourMs, endMs: end.getTime() };
}

function inWindow(ms, { startMs, endMs }) {
    return ms > startMs && ms <= endMs;
}

// Builds the report from facts already gathered. Returns "" when there is nothing to
// say. Exported for tests.
//
// `workflows` is a list of { file, url, state, updatedAt, ghosts, error }, where each
// ghost is a run object (id, html_url, created_at) already confirmed to have no jobs,
// and `error` says why the workflow couldn't be checked.
function buildReport(workflows, nowMs, digest) {
    const window = reportWindow(nowMs);
    const lines = [];
    for (const wf of workflows) {
        if (wf.error) {
            lines.push(`• Couldn't check ${wf.file} for ghost runs: ${wf.error}`);
            continue;
        }
        const changedAt = Date.parse(wf.updatedAt);
        const changedRecently = !Number.isNaN(changedAt) && inWindow(changedAt, window);
        if (wf.state !== "active") {
            if (digest || changedRecently) {
                lines.push(`• <${wf.url}|${wf.file}> is \`${wf.state}\`. Deploys of it ` +
                    `aren't running. If it was disabled to hold the stack, re-enable it and ` +
                    `use the \`staging:hold\` label instead.`);
            }
        } else if (changedRecently) {
            lines.push(`• <${wf.url}|${wf.file}> was disabled or re-enabled at ` +
                `${wf.updatedAt}. A dispatch right after re-enabling a workflow makes a run ` +
                `that never starts, so don't toggle it to hold the stack: use the ` +
                `\`staging:hold\` label.`);
        }
        for (const run of wf.ghosts) {
            const ageMs = nowMs - Date.parse(run.created_at);
            const becameGhostAt = Date.parse(run.created_at) + ghostMinAgeMs;
            if (!digest && !inWindow(becameGhostAt, window)) {
                continue;
            }
            lines.push(`• <${run.html_url}|Run ${run.id}> of ${wf.file} has been queued ` +
                `with no jobs since ${run.created_at} (${Math.round(ageMs / hourMs)}h). ` +
                `It will never start and can't be cancelled. Deploys skip it, but only ` +
                `GitHub Support can clear it: open a ticket with run id ${run.id}.`);
        }
    }
    if (lines.length === 0) {
        return "";
    }
    return lines.join("\n");
}

function isDigestRun(nowMs) {
    return new Date(nowMs).getUTCHours() === digestHourUtc;
}

async function api(path) {
    const headers = {
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    };
    if (process.env.GITHUB_TOKEN) {
        headers.Authorization = `Bearer ${process.env.GITHUB_TOKEN}`;
    }
    const response = await fetch(`https://api.github.com/${path}`, { headers });
    if (!response.ok) {
        throw new Error(`GET ${path}: HTTP ${response.status}`);
    }
    return response.json();
}

// A run whose jobs can't be listed is left out: this only reports a proven 0.
async function findGhosts(get, repo, file, nowMs) {
    const { workflow_runs: runs } = await get(
        `repos/${repo}/actions/workflows/${file}/runs?status=queued&per_page=100`);
    const ghosts = [];
    for (const run of ghostCandidates(runs, nowMs)) {
        try {
            const { total_count: jobs } = await get(`repos/${repo}/actions/runs/${run.id}/jobs?per_page=1`);
            if (jobs === 0) {
                ghosts.push(run);
            }
        } catch (error) {
            console.log(`::warning::Unable to list jobs for ${run.html_url}: ${error.message}`);
        }
    }
    return ghosts;
}

// A workflow that can't be read is reported rather than thrown, so the watcher still
// posts when the API is the problem.
async function checkWorkflows(get, repo, nowMs) {
    const workflows = [];
    for (const file of deployWorkflows) {
        try {
            const wf = await get(`repos/${repo}/actions/workflows/${file}`);
            workflows.push({
                file,
                url: wf.html_url,
                state: wf.state,
                updatedAt: wf.updated_at,
                ghosts: await findGhosts(get, repo, file, nowMs),
            });
        } catch (error) {
            workflows.push({ file, error: error.message });
        }
    }
    return workflows;
}

async function main(env = process.env, get = api, nowMs = Date.now()) {
    const out = env.DEPLOY_GHOST_WATCH_REPORT || "deploy-ghost-watch.txt";
    const digest = env.DEPLOY_GHOST_WATCH_DIGEST === "true" || isDigestRun(nowMs);
    const workflows = await checkWorkflows(get, env.GITHUB_REPOSITORY, nowMs);
    const report = buildReport(workflows, nowMs, digest);
    fs.writeFileSync(out, report);
    console.log(report || `Nothing to report (${digest ? "digest" : "hourly"} run).`);
    return report;
}

if (require.main === module) {
    main().catch(error => {
        console.error(error);
        process.exit(1);
    });
}

module.exports = {
    buildReport,
    checkWorkflows,
    cronMinute,
    deployWorkflows,
    digestHourUtc,
    findGhosts,
    isDigestRun,
    main,
    reportWindow,
};
