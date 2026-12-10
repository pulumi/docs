const { test } = require("node:test");
const assert = require("node:assert/strict");

const { buildReport, isDigestRun, deployWorkflows, digestHourUtc } = require("./deploy-ghost-watch.js");
const { ghostMinAgeMs } = require("./await-in-progress.js");

const NOW = Date.parse("2026-12-10T18:00:00Z");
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
        workflow({ ghosts: [ghost(1, ghostMinAgeMs + MIN), ghost(2, ghostMinAgeMs + 2 * MIN)] }),
        workflow({ file: "build-and-deploy.yml", state: "disabled_manually", updatedAt: ago(MIN) }),
    ], NOW, false);
    assert.equal(report.split("\n").length, 3);
});

test("the digest is the run in the digest hour", () => {
    assert.equal(isDigestRun(Date.UTC(2026, 11, 10, digestHourUtc, 41)), true);
    assert.equal(isDigestRun(Date.UTC(2026, 11, 10, digestHourUtc + 1, 41)), false);
});
