// Reports the deploy workflow problems nothing else in the repo can see:
// ghost runs and toggled workflows. Run hourly by .github/workflows/deploy-ghost-watch.yml,
// which posts the report to #docs-ops when there is one.
//
// A ghost is a run that GitHub created while it still saw the workflow as disabled:
// a dispatch within a second or two of re-enabling it (GitHub Support ticket 5086521).
// It sits in `queued` with no jobs forever, and cancel, force-cancel and delete all
// refuse it. await-in-progress.js stops waiting on one after ghostMinAgeMs, but only
// GitHub Support can clear it, and they need the run id. So this names each ghost
// once, the hour it becomes one, and again in the daily digest until it's gone.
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

// The hourly run reports what turned up in the last interval. A bit over an hour so a
// late cron run doesn't miss something between two runs. Repeats are what the daily
// digest is for.
const freshWindowMs = 70 * 60 * 1000;

// The UTC hour whose run is the daily digest: everything still wrong, new or not.
const digestHourUtc = 15;

// Builds the report from facts already gathered. Returns "" when there is nothing to
// say. Exported for tests.
//
// `workflows` is a list of { file, url, state, updatedAt, ghosts }, where each ghost
// is a run object (id, html_url, created_at) already confirmed to have no jobs.
function buildReport(workflows, nowMs, digest) {
    const lines = [];
    for (const wf of workflows) {
        const changedAt = Date.parse(wf.updatedAt);
        const changedRecently = !Number.isNaN(changedAt) && nowMs - changedAt <= freshWindowMs;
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
            if (!digest && ageMs > ghostMinAgeMs + freshWindowMs) {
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
async function findGhosts(repo, file, nowMs) {
    const { workflow_runs: runs } = await api(
        `repos/${repo}/actions/workflows/${file}/runs?status=queued&per_page=100`);
    const ghosts = [];
    for (const run of ghostCandidates(runs, nowMs)) {
        try {
            const { total_count: jobs } = await api(`repos/${repo}/actions/runs/${run.id}/jobs?per_page=1`);
            if (jobs === 0) {
                ghosts.push(run);
            }
        } catch (error) {
            console.log(`::warning::Unable to list jobs for ${run.html_url}: ${error.message}`);
        }
    }
    return ghosts;
}

async function main() {
    const repo = process.env.GITHUB_REPOSITORY;
    const out = process.env.DEPLOY_GHOST_WATCH_REPORT || "deploy-ghost-watch.txt";
    const nowMs = Date.now();
    const digest = process.env.DEPLOY_GHOST_WATCH_DIGEST === "true" || isDigestRun(nowMs);

    const workflows = [];
    for (const file of deployWorkflows) {
        const wf = await api(`repos/${repo}/actions/workflows/${file}`);
        workflows.push({
            file,
            url: wf.html_url,
            state: wf.state,
            updatedAt: wf.updated_at,
            ghosts: await findGhosts(repo, file, nowMs),
        });
    }

    const report = buildReport(workflows, nowMs, digest);
    fs.writeFileSync(out, report);
    console.log(report || `Nothing to report (${digest ? "digest" : "hourly"} run).`);
}

if (require.main === module) {
    main().catch(error => {
        console.error(error);
        process.exit(1);
    });
}

module.exports = { buildReport, isDigestRun, deployWorkflows, freshWindowMs, digestHourUtc };
