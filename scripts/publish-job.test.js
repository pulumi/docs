// Tests for publishing in its own job: the `update` branch of scripts/run-pulumi.sh
// when scripts/check-publish-ordering.js refuses, and the publish jobs in the two
// deploy workflows. The run-pulumi.sh tests run it in a bash subprocess with fake
// pulumi, node and aws commands, so no network, AWS or Pulumi CLI is needed.

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const RUN_PULUMI_SH = path.join(__dirname, "run-pulumi.sh");
const WORKFLOWS = path.join(__dirname, "..", ".github", "workflows");

function runUpdate({ ordering = 0, up = 0, supersededOk = "" } = {}) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "publish-job-"));
    const calls = path.join(dir, "calls");
    fs.writeFileSync(calls, "");
    const stub = (name, body) => {
        const file = path.join(dir, name);
        fs.writeFileSync(file, `#!/bin/bash\necho "${name} $*" >> "${calls}"\n${body}\n`);
        fs.chmodSync(file, 0o755);
    };
    stub("node", `exit ${ordering}`);
    stub("pulumi", `[ "$3" = "up" ] && exit ${up}; [ "$3" = "stack" ] && echo E2EXAMPLE; exit 0`);
    stub("aws", "exit 0");
    const result = spawnSync("bash", [RUN_PULUMI_SH, "update"], {
        encoding: "utf8",
        env: {
            ...process.env,
            PATH: `${dir}:${process.env.PATH}`,
            CDN_PULUMI_URN: "urn:test",
            PUBLISH_SUPERSEDED_OK: supersededOk,
            PULUMI_LOCK_MAX_ATTEMPTS: "1",
        },
    });
    return {
        status: result.status,
        output: result.stdout + result.stderr,
        calls: fs.readFileSync(calls, "utf8"),
    };
}

test("publishes when the ordering check allows it", () => {
    const { status, calls } = runUpdate();
    assert.equal(status, 0);
    assert.match(calls, /pulumi -C infrastructure up --yes/);
    assert.match(calls, /aws cloudfront create-invalidation --distribution-id E2EXAMPLE/);
});

test("a superseded automatic deploy succeeds without publishing", () => {
    const { status, output, calls } = runUpdate({ ordering: 3, supersededOk: "true" });
    assert.equal(status, 0, output);
    assert.doesNotMatch(calls, /pulumi -C infrastructure up/);
    assert.doesNotMatch(calls, /create-invalidation/);
    assert.match(output, /newer run already published/);
});

test("a superseded dispatched deploy still fails", () => {
    const { status, calls } = runUpdate({ ordering: 3, supersededOk: "false" });
    assert.equal(status, 3);
    assert.doesNotMatch(calls, /pulumi -C infrastructure up/);
});

test("a broken ordering check is not mistaken for a superseded run", () => {
    const { status, calls } = runUpdate({ ordering: 2, supersededOk: "true" });
    assert.equal(status, 2);
    assert.doesNotMatch(calls, /pulumi -C infrastructure up/);
});

test("a crashed ordering check is not mistaken for a superseded run", () => {
    const { status, calls } = runUpdate({ ordering: 1, supersededOk: "true" });
    assert.equal(status, 1);
    assert.doesNotMatch(calls, /pulumi -C infrastructure up/);
});

test("a failed pulumi up still fails the publish", () => {
    const { status, calls } = runUpdate({ up: 1, supersededOk: "true" });
    assert.equal(status, 70);
    assert.doesNotMatch(calls, /create-invalidation/);
});

for (const [file, stack] of [
    ["build-and-deploy.yml", "www-production"],
    ["testing-build-and-deploy.yml", "www-testing"],
]) {
    const source = fs.readFileSync(path.join(WORKFLOWS, file), "utf8");
    const publish = source.slice(source.indexOf("\n  publish:\n"));

    test(`${file} publishes in a queued job of its own`, () => {
        assert.ok(source.includes("\n  publish:\n"), "no publish job");
        assert.match(publish, /\n    needs: buildSite\n/);
        assert.match(publish, /\n    if: \$\{\{ !cancelled\(\) && needs\.buildSite\.result == 'success' \}\}\n/);
        assert.match(publish, new RegExp(`\\n      group: publish-${stack}\\n`));
        assert.match(publish, /\n      cancel-in-progress: false\n/);
        assert.match(publish, /\n      queue: max\n/);
        assert.match(publish, /run: make ci_publish/);
        assert.match(publish, /name: origin-bucket-metadata/);
    });

    test(`${file} builds without publishing`, () => {
        const build = source.slice(source.indexOf("\n  buildSite:\n"), source.indexOf("\n  publish:\n"));
        assert.match(build, /run: make ci_push/);
        assert.match(build, /CI_PUBLISH_IN_SEPARATE_JOB: "true"/);
        assert.doesNotMatch(build, /concurrency:/);
    });

    test(`${file} reports a failed publish to Slack`, () => {
        assert.match(source, /\n    needs: \[buildSite, publish\]\n/);
    });
}

test("only automatic production deploys may be superseded", () => {
    const source = fs.readFileSync(path.join(WORKFLOWS, "build-and-deploy.yml"), "utf8");
    assert.match(source, /PUBLISH_SUPERSEDED_OK: \$\{\{ github.event_name != 'workflow_dispatch' \}\}/);
    assert.match(source.slice(source.indexOf("\n  publish:\n")), /ALLOW_OUT_OF_ORDER_PUBLISH:/);
});

test("ci-push.sh stops before publishing when the workflow publishes separately", () => {
    const source = fs.readFileSync(path.join(__dirname, "ci-push.sh"), "utf8");
    const stop = source.indexOf('CI_PUBLISH_IN_SEPARATE_JOB:-}" = "true"');
    assert.ok(stop > 0);
    assert.ok(stop < source.indexOf("node ./scripts/await-in-progress.js"));
    assert.ok(stop < source.indexOf("\n./scripts/run-pulumi.sh update"));
});
