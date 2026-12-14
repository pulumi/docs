// Unit tests for scripts/invalidate-cloudfront-paths.sh.
//
// CloudFront allows 15 wildcard paths in progress per distribution, so the
// marketing-web path list (dozens of wildcards) has to go in as batches, each
// waited on before the next. These run the script against a fake `aws` on
// PATH that logs every call, so no network or AWS account is needed.

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const SCRIPT = path.join(__dirname, "invalidate-cloudfront-paths.sh");

// The fake aws appends each call to $FAKE_AWS_LOG. create-invalidation fails
// with TooManyInvalidationsInProgress for the first $FAKE_REJECTS calls, or
// with another error when $FAKE_OTHER_ERROR is set. get-invalidation reports
// InProgress for the first $FAKE_IN_PROGRESS polls of each invalidation.
const FAKE_AWS = `#!/bin/bash
echo "$*" >> "$FAKE_AWS_LOG"
state="$FAKE_AWS_LOG.state"
case "$2" in
  create-invalidation)
    if [ -n "\${FAKE_OTHER_ERROR:-}" ]; then
      echo "An error occurred (AccessDenied)" >&2; exit 254
    fi
    creates=$(( $(cat "$state.creates" 2>/dev/null || echo 0) + 1 ))
    echo "$creates" > "$state.creates"
    if [ "$creates" -le "\${FAKE_REJECTS:-0}" ]; then
      echo "An error occurred (TooManyInvalidationsInProgress) when calling the CreateInvalidation operation" >&2
      exit 254
    fi
    echo "I$creates"
    rm -f "$state.polls"
    ;;
  get-invalidation)
    polls=$(( $(cat "$state.polls" 2>/dev/null || echo 0) + 1 ))
    echo "$polls" > "$state.polls"
    if [ "$polls" -le "\${FAKE_IN_PROGRESS:-0}" ]; then echo InProgress; else echo Completed; fi
    ;;
esac
`;

function run(paths, env = {}) {
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "invalidate-"));
    fs.writeFileSync(path.join(dir, "aws"), FAKE_AWS, { mode: 0o755 });
    const log = path.join(dir, "calls.log");
    const result = spawnSync("bash", [SCRIPT, "EDIST", ...paths], {
        encoding: "utf8",
        env: {
            ...process.env,
            PATH: `${dir}:${process.env.PATH}`,
            FAKE_AWS_LOG: log,
            SUBMIT_RETRY_SECONDS: "0",
            POLL_SECONDS: "0",
            ...env,
        },
    });
    const calls = fs.existsSync(log) ? fs.readFileSync(log, "utf8").trim().split("\n") : [];
    fs.rmSync(dir, { recursive: true, force: true });
    return { status: result.status, stderr: result.stderr, calls };
}

// The --paths arguments of each create-invalidation call.
function submittedBatches(calls) {
    return calls
        .filter((c) => c.startsWith("cloudfront create-invalidation"))
        .map((c) => c.match(/--paths (.*) --query/)[1].split(" "));
}

const wildcards = (n) => Array.from({ length: n }, (_, i) => `/w${i}*`);

test("37 wildcards and the exact paths go in as 8 batches of at most 5 wildcards", () => {
    const exact = ["/", "/index.html", "/community"];
    const { status, calls } = run([...exact, ...wildcards(37)]);
    assert.equal(status, 0);
    const batches = submittedBatches(calls);
    assert.equal(batches.length, 8);
    for (const b of batches) {
        assert.ok(b.filter((p) => p.includes("*")).length <= 5);
    }
    assert.deepEqual(batches[0], [...exact, "/w0*", "/w1*", "/w2*", "/w3*", "/w4*"]);
    assert.deepEqual(batches[7], ["/w35*", "/w36*"]);
    assert.deepEqual(batches.flat(), [...exact, ...wildcards(37)]);
});

test("each batch is waited on until it completes before the next is submitted", () => {
    const { status, calls } = run(wildcards(6), { FAKE_IN_PROGRESS: "2" });
    assert.equal(status, 0);
    assert.deepEqual(
        calls.map((c) => c.split(" ")[1] + (c.includes("--id") ? " " + c.match(/--id (\S+)/)[1] : "")),
        [
            "create-invalidation",
            "get-invalidation I1",
            "get-invalidation I1",
            "get-invalidation I1",
            "create-invalidation",
            "get-invalidation I2",
            "get-invalidation I2",
            "get-invalidation I2",
        ],
    );
});

test("MAX_WILDCARDS_PER_BATCH sets the batch size", () => {
    const { status, calls } = run(wildcards(30), { MAX_WILDCARDS_PER_BATCH: "15" });
    assert.equal(status, 0);
    assert.deepEqual(
        submittedBatches(calls).map((b) => b.length),
        [15, 15],
    );
});

test("a batch size above CloudFront's limit of 15 is refused", () => {
    const { status, calls } = run(wildcards(3), { MAX_WILDCARDS_PER_BATCH: "16" });
    assert.equal(status, 2);
    assert.deepEqual(calls, []);
});

test("only exact paths go in as one batch", () => {
    const { status, calls } = run(["/", "/index.html"]);
    assert.equal(status, 0);
    assert.deepEqual(submittedBatches(calls), [["/", "/index.html"]]);
});

test("TooManyInvalidationsInProgress is retried, then the batch goes in", () => {
    const { status, calls } = run(wildcards(2), { FAKE_REJECTS: "2" });
    assert.equal(status, 0);
    assert.equal(submittedBatches(calls).length, 3);
});

test("it gives up after SUBMIT_ATTEMPTS rejections", () => {
    const { status, stderr, calls } = run(wildcards(2), { FAKE_REJECTS: "99", SUBMIT_ATTEMPTS: "3" });
    assert.notEqual(status, 0);
    assert.equal(submittedBatches(calls).length, 3);
    assert.match(stderr, /Gave up after 3 attempts/);
});

test("any other error fails at once without retrying", () => {
    const { status, calls } = run(wildcards(2), { FAKE_OTHER_ERROR: "1" });
    assert.notEqual(status, 0);
    assert.equal(submittedBatches(calls).length, 1);
});

test("it fails when an invalidation never completes", () => {
    const { status, stderr } = run(wildcards(1), { FAKE_IN_PROGRESS: "99", MAX_POLLS: "3" });
    assert.notEqual(status, 0);
    assert.match(stderr, /still InProgress after 3 checks/);
});

test("wildcards are passed literally, not expanded against the filesystem", () => {
    const { status, calls } = run(["/*"]);
    assert.equal(status, 0);
    assert.deepEqual(submittedBatches(calls), [["/*"]]);
});
