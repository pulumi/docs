const { test } = require("node:test");
const assert = require("node:assert/strict");
const { execFileSync, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const SCRIPT = path.join(__dirname, "push-model-commits.sh");
const ALLOW = "^(content|static)/";
const ENV = {
    ...process.env,
    GIT_CONFIG_GLOBAL: "/dev/null",
    GIT_CONFIG_NOSYSTEM: "1",
    GIT_AUTHOR_NAME: "t", GIT_AUTHOR_EMAIL: "t@t", GIT_COMMITTER_NAME: "t", GIT_COMMITTER_EMAIL: "t@t",
};

function git(cwd, ...args) {
    return execFileSync("git", args, { cwd, encoding: "utf8", env: ENV }).trim();
}

function write(dir, rel, text) {
    fs.mkdirSync(path.dirname(path.join(dir, rel)), { recursive: true });
    fs.writeFileSync(path.join(dir, rel), text);
}

// A stub `gh` that answers `gh api <path>` from a JSON map of path to body,
// applies a --jq filter with the real jq, and fails for unknown paths.
function stubGh(root, responses) {
    const bin = path.join(root, "bin");
    fs.mkdirSync(bin);
    fs.writeFileSync(path.join(root, "responses.json"), JSON.stringify(responses));
    fs.writeFileSync(path.join(bin, "gh"), `#!/usr/bin/env bash
[ "$1" = api ] || exit 1
body=$(jq -e -c --arg p "$2" '.[$p]' "${root}/responses.json") || exit 1
if [ "\${3:-}" = "--jq" ]; then jq -r "$4" <<< "$body"; else printf '%s\\n' "$body"; fi
`);
    fs.chmodSync(path.join(bin, "gh"), 0o755);
    return bin;
}

function setup() {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "push-model-commits-"));
    const origin = path.join(root, "origin.git");
    const seed = path.join(root, "seed");
    git(root, "init", "-q", "--bare", "-b", "master", origin);
    git(root, "init", "-q", "-b", "master", seed);
    write(seed, "content/a.md", "a\n");
    git(seed, "add", ".");
    git(seed, "commit", "-q", "-m", "base");
    git(seed, "push", "-q", origin, "master");
    git(seed, "push", "-q", origin, "master:feature");
    const base = git(seed, "rev-parse", "HEAD");
    const agent = path.join(root, "agent");
    const publisher = path.join(root, "publisher");
    git(root, "clone", "-q", origin, agent);
    git(root, "clone", "-q", origin, publisher);
    return { root, origin, agent, publisher, base };
}

function commit(env, branch, files) {
    git(env.agent, "checkout", "-q", "-B", branch, env.base);
    for (const [rel, text] of Object.entries(files)) write(env.agent, rel, text);
    git(env.agent, "add", "-A");
    git(env.agent, "commit", "-q", "-m", "change");
    const file = path.join(env.root, "out.bundle");
    git(env.agent, "bundle", "create", "-q", file, `${env.base}..${branch}`);
    return file;
}

function openPr(env, overrides = {}) {
    return {
        state: "open",
        head: { ref: "feature", sha: env.base, repo: { full_name: "o/r" } },
        ...overrides,
    };
}

function push(env, bundleFile, branch, responses, base = env.base) {
    const bin = stubGh(fs.mkdtempSync(path.join(env.root, "gh-")), {
        "repos/o/r": { default_branch: "master" },
        "repos/o/r/branches/feature": { protected: false },
        ...responses,
    });
    const reasonFile = path.join(env.root, "reason");
    fs.rmSync(reasonFile, { force: true });
    const r = spawnSync("bash", [SCRIPT, bundleFile, "o/r", "7", branch, base, ALLOW], {
        cwd: env.publisher, encoding: "utf8",
        env: { ...ENV, PATH: `${bin}:${process.env.PATH}`, PUSH_REMOTE: env.origin, REASON_FILE: reasonFile, GH_TOKEN: "x" },
    });
    r.reason = fs.existsSync(reasonFile) ? fs.readFileSync(reasonFile, "utf8").trim() : "";
    return r;
}

function tip(env, branch) {
    return git(env.origin, "rev-parse", `refs/heads/${branch}`);
}

test("pushes one commit onto an open same-repo PR whose head hasn't moved", () => {
    const env = setup();
    const b = commit(env, "feature", { "content/a.md": "b\n" });
    const r = push(env, b, "feature", { "repos/o/r/pulls/7": openPr(env) });
    assert.equal(r.status, 0, r.stderr);
    assert.equal(tip(env, "feature"), r.stdout.trim());
    assert.equal(git(env.origin, "rev-parse", "refs/heads/feature^"), env.base);
});

test("refuses when the PR head moved while the model ran", () => {
    const env = setup();
    const b = commit(env, "feature", { "content/a.md": "b\n" });
    const pr = openPr(env, { head: { ref: "feature", sha: "f".repeat(40), repo: { full_name: "o/r" } } });
    const r = push(env, b, "feature", { "repos/o/r/pulls/7": pr });
    assert.equal(r.status, 3);
    assert.equal(r.reason, "moved");
    assert.equal(tip(env, "feature"), env.base);
});

test("refuses a PR from a fork", () => {
    const env = setup();
    const b = commit(env, "feature", { "content/a.md": "b\n" });
    const pr = openPr(env, { head: { ref: "feature", sha: env.base, repo: { full_name: "fork/r" } } });
    const r = push(env, b, "feature", { "repos/o/r/pulls/7": pr });
    assert.equal(r.status, 3);
    assert.equal(r.reason, "target");
    assert.equal(tip(env, "feature"), env.base);
});

test("refuses a branch that isn't the PR's head, such as the default branch", () => {
    const env = setup();
    const b = commit(env, "master", { "content/a.md": "b\n" });
    const r = push(env, b, "master", {
        "repos/o/r/pulls/7": openPr(env),
        "repos/o/r": { default_branch: "master" },
        [`repos/o/r/compare/${env.base}...master`]: { behind_by: 0 },
    });
    assert.equal(r.status, 3);
    assert.equal(r.reason, "target");
    assert.equal(tip(env, "master"), env.base);
});

test("refuses an open PR whose head is the default branch or a protected branch", () => {
    const env = setup();
    let b = commit(env, "master", { "content/a.md": "b\n" });
    const fromMaster = openPr(env, { head: { ref: "master", sha: env.base, repo: { full_name: "o/r" } } });
    let r = push(env, b, "master", { "repos/o/r/pulls/7": fromMaster, "repos/o/r/branches/master": { protected: false } });
    assert.equal(r.status, 3);
    assert.equal(r.reason, "target");
    assert.equal(tip(env, "master"), env.base);

    b = commit(env, "feature", { "content/a.md": "b\n" });
    for (const branchInfo of [{ protected: true }, null]) {
        r = push(env, b, "feature", { "repos/o/r/pulls/7": openPr(env), "repos/o/r/branches/feature": branchInfo });
        assert.equal(r.status, 3);
        assert.equal(r.reason, "target");
        assert.equal(tip(env, "feature"), env.base);
    }
});

test("pushes a new claude/issue branch that starts on the default branch", () => {
    const env = setup();
    const branch = "claude/issue-7-20261217-1200";
    const b = commit(env, branch, { "content/a.md": "b\n" });
    const r = push(env, b, branch, {
        "repos/o/r": { default_branch: "master" },
        [`repos/o/r/compare/${env.base}...master`]: { behind_by: 0 },
    });
    assert.equal(r.status, 0, r.stderr);
    assert.equal(tip(env, branch), r.stdout.trim());
});

test("refuses a claude/ branch for another issue, or one whose base is off the default branch", () => {
    const env = setup();
    const other = "claude/issue-8-20261217-1200";
    let r = push(env, commit(env, other, { "content/a.md": "b\n" }), other, {});
    assert.equal(r.status, 3);
    assert.equal(r.reason, "target");

    const branch = "claude/issue-7-20261217-1200";
    r = push(env, commit(env, branch, { "content/a.md": "b\n" }), branch, {
        "repos/o/r": { default_branch: "master" },
        [`repos/o/r/compare/${env.base}...master`]: { behind_by: 2 },
    });
    assert.equal(r.status, 3);
    assert.equal(r.reason, "target");
    assert.throws(() => tip(env, branch));
});

test("reports paths when the bundle touches something outside the allowlist", () => {
    const env = setup();
    const b = commit(env, "feature", { "scripts/x.sh": "x\n" });
    const r = push(env, b, "feature", { "repos/o/r/pulls/7": openPr(env) });
    assert.equal(r.status, 4);
    assert.equal(r.reason, "paths");
    assert.equal(tip(env, "feature"), env.base);
});

test("reports failed, not paths, when the push isn't a fast-forward", () => {
    const env = setup();
    const b = commit(env, "feature", { "content/a.md": "b\n" });
    write(env.publisher, "content/other.md", "x\n");
    git(env.publisher, "add", ".");
    git(env.publisher, "commit", "-q", "-m", "someone else");
    git(env.publisher, "push", "-q", env.origin, "HEAD:feature");
    const moved = tip(env, "feature");
    git(env.publisher, "reset", "-q", "--hard", env.base);
    const r = push(env, b, "feature", { "repos/o/r/pulls/7": openPr(env) });
    assert.equal(r.status, 1);
    assert.equal(r.reason, "failed");
    assert.equal(tip(env, "feature"), moved);
});

test("refuses a base that isn't a full commit SHA", () => {
    const env = setup();
    const b = commit(env, "feature", { "content/a.md": "b\n" });
    const r = push(env, b, "feature", { "repos/o/r/pulls/7": openPr(env) }, "master");
    assert.equal(r.status, 3);
    assert.equal(r.reason, "target");
});
