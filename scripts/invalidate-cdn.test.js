// Runs scripts/invalidate-cdn.sh against a fake `aws` on PATH, so no AWS account is needed.

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const SCRIPT = path.join(__dirname, "invalidate-cdn.sh");

// Logs each call. Rejects the first $FAKE_REJECTS calls with TooManyInvalidationsInProgress,
// or every call with another error when $FAKE_OTHER_ERROR is set.
const FAKE_AWS = `#!/bin/bash
printf '%s\\n' "$*" >> "$FAKE_AWS_LOG"
n=$(( $(wc -l < "$FAKE_AWS_LOG") ))
if [ -n "\${FAKE_OTHER_ERROR:-}" ]; then echo "An error occurred (AccessDenied)" >&2; exit 254; fi
if [ "$n" -le "\${FAKE_REJECTS:-0}" ]; then
  echo "An error occurred (TooManyInvalidationsInProgress) when calling the CreateInvalidation operation" >&2
  exit 254
fi
echo "I$n"
`;

function run(args, env = {}) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "invalidate-cdn-"));
    // A file named like a path, to catch "/*" being expanded against the filesystem.
    fs.writeFileSync(path.join(dir, "decoy"), "");
    fs.writeFileSync(path.join(dir, "aws"), FAKE_AWS, { mode: 0o755 });
    const log = path.join(dir, "calls.log");
    const result = spawnSync("bash", [SCRIPT, ...args], {
        cwd: dir,
        encoding: "utf8",
        env: { ...process.env, PATH: `${dir}:${process.env.PATH}`, FAKE_AWS_LOG: log, SUBMIT_RETRY_SECONDS: "0", ...env },
    });
    const calls = fs.existsSync(log) ? fs.readFileSync(log, "utf8").trim().split("\n") : [];
    fs.rmSync(dir, { recursive: true, force: true });
    return { status: result.status, stdout: result.stdout, stderr: result.stderr, calls };
}

test("invalidates /* in a single request", () => {
    const { status, stdout, calls } = run(["EDIST"]);
    assert.equal(status, 0);
    assert.deepEqual(calls, [
        "cloudfront create-invalidation --distribution-id EDIST --paths /* --query Invalidation.Id --output text",
    ]);
    assert.match(stdout, /as invalidation I1\./);
});

test("retries TooManyInvalidationsInProgress, then succeeds", () => {
    const { status, calls } = run(["EDIST"], { FAKE_REJECTS: "2" });
    assert.equal(status, 0);
    assert.equal(calls.length, 3);
});

test("gives up after SUBMIT_ATTEMPTS rejections", () => {
    const { status, stderr, calls } = run(["EDIST"], { FAKE_REJECTS: "99", SUBMIT_ATTEMPTS: "3" });
    assert.equal(status, 1);
    assert.equal(calls.length, 3);
    assert.match(stderr, /Gave up after 3 attempts/);
});

test("fails at once on any other error", () => {
    const { status, calls } = run(["EDIST"], { FAKE_OTHER_ERROR: "1" });
    assert.equal(status, 1);
    assert.equal(calls.length, 1);
});

test("requires a distribution ID", () => {
    assert.equal(run([]).status, 2);
    assert.equal(run([""]).status, 2);
});
