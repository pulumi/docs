const { test } = require("node:test");
const assert = require("node:assert/strict");
const { execFileSync, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const SCRIPT = path.join(__dirname, "publish-agent-branch.sh");
const ALLOW = "^(content|static)/";
const DENY = "^static/programs/";
// Keep the developer's own git config and hooks out of these repos.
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

// origin (bare) <- seed; "agent" clones and commits; "publisher" is a fresh clone at base.
function setup() {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "publish-agent-branch-"));
    const origin = path.join(root, "origin.git");
    const seed = path.join(root, "seed");
    git(root, "init", "-q", "--bare", "-b", "master", origin);
    git(root, "init", "-q", "-b", "master", seed);
    write(seed, "content/a.md", "a\n");
    write(seed, ".github/workflows/ci.yml", "on: push\n");
    git(seed, "add", ".");
    git(seed, "commit", "-q", "-m", "base");
    git(seed, "push", "-q", origin, "master");
    const base = git(seed, "rev-parse", "HEAD");
    const agent = path.join(root, "agent");
    const publisher = path.join(root, "publisher");
    git(root, "clone", "-q", origin, agent);
    git(root, "clone", "-q", origin, publisher);
    return { root, origin, agent, publisher, base };
}

function commitOnBranch(agent, branch, files) {
    git(agent, "checkout", "-q", "-b", branch);
    for (const [rel, text] of Object.entries(files)) write(agent, rel, text);
    git(agent, "add", "-A");
    git(agent, "commit", "-q", "-m", "change");
}

function bundle(env, branch, base = env.base) {
    const file = path.join(env.root, "out.bundle");
    git(env.agent, "bundle", "create", "-q", file, `${base}..${branch}`);
    return file;
}

function publish(env, bundleFile, branch, base = env.base, allow = ALLOW, deny = DENY) {
    return spawnSync("bash", [SCRIPT, bundleFile, branch, base, allow, env.origin, deny], { cwd: env.publisher, encoding: "utf8", env: ENV });
}

function assertNotPushed(env, branch = "fix/x") {
    assert.throws(() => git(env.origin, "rev-parse", "--verify", `refs/heads/${branch}`));
}

test("pushes the tip's tree as one commit on base and prints it", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.equal(r.status, 0, r.stderr);
    const pushed = r.stdout.trim();
    assert.equal(git(env.origin, "rev-parse", "refs/heads/fix/x"), pushed);
    assert.equal(git(env.origin, "rev-parse", `${pushed}^{tree}`), git(env.agent, "rev-parse", "HEAD^{tree}"));
    assert.equal(git(env.origin, "rev-parse", `${pushed}^`), env.base);
});

test("pushes a non-ASCII path under an allowed directory", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/alexandre-n\u00e9d\u00e9lec.md": "b\n" });
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.equal(r.status, 0, r.stderr);
});

test("pushes only the validated tree, not intermediate commits", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n", ".github/workflows/evil.yml": "on: push\n" });
    git(env.agent, "rm", "-q", ".github/workflows/evil.yml");
    git(env.agent, "commit", "-q", "-m", "delete");
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.equal(r.status, 0, r.stderr);
    assert.equal(git(env.origin, "rev-list", "--count", `${env.base}..refs/heads/fix/x`), "1");
    assert.equal(git(env.origin, "log", "--format=%H", "--all", "--", ".github/workflows/evil.yml"), "");
});

test("refuses a denied path under an allowed directory", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "static/programs/x/index.ts": "x\n" });
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /denied paths:\nstatic\/programs\/x\/index\.ts/);
    assertNotPushed(env);
});

test("refuses a rename out of a protected path", () => {
    const env = setup();
    git(env.agent, "checkout", "-q", "-b", "fix/x");
    git(env.agent, "mv", ".github/workflows/ci.yml", "content/ci.yml");
    git(env.agent, "commit", "-q", "-m", "move");
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /\.github\/workflows\/ci\.yml/);
    assertNotPushed(env);
});

test("refuses a submodule even under an allowed path", () => {
    const env = setup();
    git(env.agent, "checkout", "-q", "-b", "fix/x");
    git(env.agent, "update-index", "--add", "--cacheinfo", `160000,${env.base},content/sub`);
    git(env.agent, "commit", "-q", "-m", "gitlink");
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /symlink or submodule/);
    assertNotPushed(env);
});

test("refuses a path outside the allowlist", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n", ".github/workflows/x.yml": "on: push\n" });
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /\.github\/workflows\/x\.yml/);
    assertNotPushed(env);
});

test("refuses a bundle whose ref is not the expected branch", () => {
    const env = setup();
    commitOnBranch(env.agent, "other", { "content/a.md": "b\n" });
    const r = publish(env, bundle(env, "other"), "fix/x");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /expected refs\/heads\/fix\/x/);
});

test("refuses a symlink even under an allowed path", () => {
    const env = setup();
    git(env.agent, "checkout", "-q", "-b", "fix/x");
    fs.symlinkSync("/etc/passwd", path.join(env.agent, "content", "link"));
    git(env.agent, "add", "-A");
    git(env.agent, "commit", "-q", "-m", "link");
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /symlink or submodule/);
    assertNotPushed(env);
});

test("refuses a branch that does not descend from base", () => {
    const env = setup();
    git(env.agent, "checkout", "-q", "--orphan", "fix/x");
    git(env.agent, "rm", "-rq", "--cached", ".");
    write(env.agent, "content/z.md", "z\n");
    git(env.agent, "add", "content/z.md");
    git(env.agent, "commit", "-q", "-m", "orphan");
    const file = path.join(env.root, "out.bundle");
    git(env.agent, "bundle", "create", "-q", file, "fix/x");
    const r = publish(env, file, "fix/x");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /does not descend/);
});

test("never force-pushes over a remote branch that moved", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    const file = bundle(env, "fix/x");
    // Someone else pushes an unrelated commit to the same branch name first.
    git(env.publisher, "checkout", "-q", "-b", "fix/x");
    write(env.publisher, "content/a.md", "other\n");
    git(env.publisher, "commit", "-qam", "other");
    git(env.publisher, "push", "-q", env.origin, "fix/x");
    const theirs = git(env.publisher, "rev-parse", "HEAD");
    git(env.publisher, "checkout", "-q", "master");
    const r = publish(env, file, "fix/x");
    assert.notEqual(r.status, 0);
    assert.equal(git(env.origin, "rev-parse", "refs/heads/fix/x"), theirs);
});

test("refuses an empty allowlist", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    const r = publish(env, bundle(env, "fix/x"), "fix/x", env.base, "");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /empty allowlist/);
    assertNotPushed(env);
});

test("refuses an invalid allowlist pattern", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    const r = publish(env, bundle(env, "fix/x"), "fix/x", env.base, "^(content");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /invalid allowlist pattern/);
    assertNotPushed(env);
});

test("refuses an invalid denylist pattern", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    const r = publish(env, bundle(env, "fix/x"), "fix/x", env.base, ALLOW, "^(static");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /invalid denylist pattern/);
    assertNotPushed(env);
});
