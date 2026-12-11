const { test } = require("node:test");
const assert = require("node:assert/strict");

const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const {
    buildReport,
    checkWorkflows,
    cronMinute,
    deployWorkflows,
    digestHourUtc,
    isDigestRun,
    main,
    reportWindow,
} = require("./deploy-ghost-watch.js");
const { ghostMinAgeMs } = require("./await-in-progress.js");

// Nine minutes after the 18:41 run was scheduled, so it reports on 17:41 to 18:41.
const NOW = Date.parse("2026-12-10T18:50:00Z");
const MIN = 60 * 1000;
const HOUR = 60 * MIN;
const ago = ms => new Date(NOW - ms).toISOString();

function workflow(overrides = {}) {
    return {
        file: "testing-build-and-deploy.yml",
        url: "https://github.com/pulumi/docs/actions/workflows/testing-build-and-deploy.yml",
        state: "active",
        updatedAt: ago(30 * 24 * HOUR),
        ghosts: [],
        ...overrides,
    };
}

function ghost(id, ageMs) {
    return { id, html_url: `https://github.com/pulumi/docs/actions/runs/${id}`, created_at: ago(ageMs) };
}

test("watches both deploy workflows", () => {
    assert.deepEqual(deployWorkflows, ["build-and-deploy.yml", "testing-build-and-deploy.yml"]);
});

test("says nothing when both workflows are healthy", () => {
    assert.equal(buildReport([workflow(), workflow({ file: "build-and-deploy.yml" })], NOW, false), "");
    assert.equal(buildReport([workflow()], NOW, true), "");
});

test("reports a ghost the hour it becomes one, with its run id", () => {
    const report = buildReport([workflow({ ghosts: [ghost(46595888111, ghostMinAgeMs + 10 * MIN)] })], NOW, false);
    assert.match(report, /Run 46595888111/);
    assert.match(report, /open a ticket with run id 46595888111/);
});

test("doesn't repeat an old ghost hourly, but keeps it in the digest", () => {
    const wf = workflow({ ghosts: [ghost(7, 5 * HOUR)] });
    assert.equal(buildReport([wf], NOW, false), "");
    assert.match(buildReport([wf], NOW, true), /Run 7> of testing-build-and-deploy.yml/);
});

test("reports a recent disable or re-enable of an active workflow", () => {
    const report = buildReport([workflow({ updatedAt: ago(20 * MIN) })], NOW, false);
    assert.match(report, /disabled or re-enabled/);
    assert.match(report, /staging:hold/);
});

test("reports a disabled workflow when it changes and in the digest only", () => {
    const fresh = workflow({ state: "disabled_manually", updatedAt: ago(10 * MIN) });
    const stale = workflow({ state: "disabled_manually", updatedAt: ago(3 * 24 * HOUR) });
    assert.match(buildReport([fresh], NOW, false), /is `disabled_manually`/);
    assert.equal(buildReport([stale], NOW, false), "");
    assert.match(buildReport([stale], NOW, true), /is `disabled_manually`/);
});

test("an unparseable updated_at is not a recent change", () => {
    assert.equal(buildReport([workflow({ updatedAt: "garbage" })], NOW, false), "");
});

test("one report line per problem", () => {
    const report = buildReport([
        workflow({ ghosts: [ghost(1, ghostMinAgeMs + 10 * MIN), ghost(2, ghostMinAgeMs + 20 * MIN)] }),
        workflow({ file: "build-and-deploy.yml", state: "disabled_manually", updatedAt: ago(10 * MIN) }),
    ], NOW, false);
    assert.equal(report.split("\n").length, 3);
});

test("the digest is the run in the digest hour", () => {
    assert.equal(isDigestRun(Date.UTC(2026, 11, 10, digestHourUtc, 41)), true);
    assert.equal(isDigestRun(Date.UTC(2026, 11, 10, digestHourUtc + 1, 41)), false);
});

test("the cron fires at the minute the report window assumes", () => {
    const source = fs.readFileSync(path.join(__dirname, "..", ".github", "workflows", "deploy-ghost-watch.yml"), "utf8");
    assert.match(source, new RegExp(`cron: "${cronMinute} \\* \\* \\* \\*"`));
});

test("each hourly run reports on the hour before its scheduled time", () => {
    assert.deepEqual(reportWindow(NOW), {
        startMs: Date.parse("2026-12-10T17:41:00Z"),
        endMs: Date.parse("2026-12-10T18:41:00Z"),
    });
    assert.deepEqual(reportWindow(Date.parse("2026-12-10T18:30:00Z")), {
        startMs: Date.parse("2026-12-10T16:41:00Z"),
        endMs: Date.parse("2026-12-10T17:41:00Z"),
    });
});

test("a ghost is reported by exactly one hourly run, even when runs start late", () => {
    const run = { id: 9, html_url: "https://example.invalid/9", created_at: "2026-12-10T17:05:00Z" };
    const reports = ["17:44", "18:52", "19:59", "20:43"].map(t =>
        buildReport([workflow({ ghosts: [run] })], Date.parse(`2026-12-10T${t}:00Z`), false));
    assert.deepEqual(reports.map(r => r !== ""), [false, true, false, false]);
});

test("a workflow that couldn't be checked is reported", () => {
    const report = buildReport([{ file: "build-and-deploy.yml", error: "HTTP 502" }], NOW, false);
    assert.match(report, /Couldn't check build-and-deploy.yml for ghost runs: HTTP 502/);
});

function fakeGitHub({ jobsByRun = {}, failPaths = [] } = {}) {
    const queued = [
        { id: 1, status: "queued", html_url: "u1", created_at: ago(5 * HOUR) },
        { id: 2, status: "queued", html_url: "u2", created_at: ago(5 * HOUR) },
        { id: 3, status: "queued", html_url: "u3", created_at: ago(10 * MIN) },
    ];
    return async apiPath => {
        if (failPaths.some(p => apiPath.includes(p))) {
            throw new Error(`GET ${apiPath}: HTTP 502`);
        }
        let m = apiPath.match(/actions\/runs\/(\d+)\/jobs/);
        if (m) {
            const jobs = jobsByRun[m[1]];
            if (jobs === undefined) {
                throw new Error("HTTP 500");
            }
            return { total_count: jobs };
        }
        if (apiPath.includes("/runs?status=queued")) {
            return { workflow_runs: queued };
        }
        m = apiPath.match(/workflows\/([^/]+)$/);
        return { html_url: `https://example.invalid/${m[1]}`, state: "active", updated_at: ago(30 * 24 * HOUR) };
    };
}

test("only an old queued run with a proven zero jobs is a ghost", async () => {
    const [wf] = await checkWorkflows(fakeGitHub({ jobsByRun: { 1: 0, 2: 1, 3: 0 } }), "o/r", NOW);
    assert.deepEqual(wf.ghosts.map(r => r.id), [1]);
});

test("a run whose jobs can't be listed isn't called a ghost", async () => {
    const [wf] = await checkWorkflows(fakeGitHub({ jobsByRun: { 2: 1 } }), "o/r", NOW);
    assert.deepEqual(wf.ghosts, []);
});

test("an API failure is reported instead of stopping the watcher", async () => {
    const workflows = await checkWorkflows(fakeGitHub({ failPaths: ["testing-build-and-deploy.yml"] }), "o/r", NOW);
    assert.equal(workflows[0].error, undefined);
    assert.match(workflows[1].error, /HTTP 502/);
});

test("main writes the report, and the digest override reports old problems", async () => {
    const out = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "ghost-watch-")), "report.txt");
    const get = fakeGitHub({ jobsByRun: { 1: 0, 2: 1, 3: 0 } });
    const quiet = await main({ GITHUB_REPOSITORY: "o/r", DEPLOY_GHOST_WATCH_REPORT: out }, get, NOW);
    assert.equal(quiet, "");
    assert.equal(fs.readFileSync(out, "utf8"), "");
    const digest = await main({ GITHUB_REPOSITORY: "o/r", DEPLOY_GHOST_WATCH_REPORT: out, DEPLOY_GHOST_WATCH_DIGEST: "true" }, get, NOW);
    assert.match(digest, /Run 1> of build-and-deploy.yml/);
    assert.equal(fs.readFileSync(out, "utf8"), digest);
});
