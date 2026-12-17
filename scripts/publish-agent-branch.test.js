const { test } = require("node:test");
const assert = require("node:assert/strict");
const { execFileSync, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const SCRIPT = path.join(__dirname, "publish-agent-branch.sh");
const ALLOW = "^(content|static)/";
const DENY = "^static/programs/";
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

function publish(env, bundleFile, branch, base = env.base, allow = ALLOW, deny = DENY, extraEnv = {}) {
    return spawnSync("bash", [SCRIPT, bundleFile, branch, base, allow, env.origin, deny], { cwd: env.publisher, encoding: "utf8", env: { ...ENV, ...extraEnv } });
}

function commitRawPath(agent, branch, dir, nameBytes) {
    git(agent, "checkout", "-q", "-b", branch);
    fs.mkdirSync(path.join(agent, dir), { recursive: true });
    fs.writeFileSync(Buffer.concat([Buffer.from(path.join(agent, dir) + "/"), nameBytes]), "x\n");
    git(agent, "add", "-A");
    git(agent, "commit", "-q", "-m", "raw");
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

test("DRY_RUN runs the checks and pushes nothing", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    const ok = publish(env, bundle(env, "fix/x"), "fix/x", env.base, ALLOW, DENY, { DRY_RUN: "1" });
    assert.equal(ok.status, 0, ok.stderr);
    assertNotPushed(env);

    git(env.agent, "checkout", "-q", "master");
    commitOnBranch(env.agent, "fix/y", { "scripts/x.sh": "x\n" });
    const bad = publish(env, bundle(env, "fix/y"), "fix/y", env.base, ALLOW, DENY, { DRY_RUN: "1" });
    assert.notEqual(bad.status, 0);
    assert.match(bad.stderr, /outside the allowlist/);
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

test("refuses a path with invalid UTF-8 outside the allowlist in a UTF-8 locale", () => {
    const env = setup();
    commitRawPath(env.agent, "fix/x", ".github/workflows", Buffer.from([0x78, 0xff, 0x2e, 0x79, 0x6d, 0x6c]));
    const r = publish(env, bundle(env, "fix/x"), "fix/x", env.base, ALLOW, DENY, { LC_ALL: "C.UTF-8", LANG: "C.UTF-8" });
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /outside the allowlist/);
    assertNotPushed(env);
});

test("refuses a path with invalid UTF-8 under a denied directory in a UTF-8 locale", () => {
    const env = setup();
    commitRawPath(env.agent, "fix/x", "static/programs/x", Buffer.from([0x69, 0xff, 0x2e, 0x74, 0x73]));
    const r = publish(env, bundle(env, "fix/x"), "fix/x", env.base, ALLOW, DENY, { LC_ALL: "C.UTF-8", LANG: "C.UTF-8" });
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /denied paths/);
    assertNotPushed(env);
});

test("commits as pulumi-bot with COMMIT_MESSAGE when the caller sets no identity", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    const noIdentity = { GIT_AUTHOR_NAME: "", GIT_AUTHOR_EMAIL: "", GIT_COMMITTER_NAME: "", GIT_COMMITTER_EMAIL: "", COMMIT_MESSAGE: "Fix broken links found on 2026-12-11" };
    const r = publish(env, bundle(env, "fix/x"), "fix/x", env.base, ALLOW, DENY, noIdentity);
    assert.equal(r.status, 0, r.stderr);
    const pushed = r.stdout.trim();
    assert.equal(git(env.origin, "log", "-1", "--format=%an <%ae>|%cn <%ce>|%B", pushed), "pulumi-bot <bot@pulumi.com>|pulumi-bot <bot@pulumi.com>|Fix broken links found on 2026-12-11");
});

for (const [opener, rel] of [["---js", "content/docs/x.md"], ["---javascript", "content/docs/x.md"], ["---JS ", "content/docs/x.md"], ["﻿---js", "content/docs/x.md"], ["---js", "content/docs/x.MD"], ["---js", "content/docs/x.markdown"]]) {
    test(`refuses ${rel} whose front matter opens with ${JSON.stringify(opener)}`, () => {
        const env = setup();
        commitOnBranch(env.agent, "fix/x", { [rel]: `${opener}\n{ title: "x" }\n---\nbody\n` });
        const r = publish(env, bundle(env, "fix/x"), "fix/x");
        assert.notEqual(r.status, 0);
        assert.ok(r.stderr.includes(`front matter must open with plain ---: ${rel}`), r.stderr);
        assertNotPushed(env);
    });
}

test("accepts Markdown with plain YAML front matter, a large body and CRLF endings", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", {
        "content/docs/a.md": "---\r\ntitle: A\r\n---\r\nbody\r\n",
        "content/docs/b.md": "---  \ntitle: B\n---\n" + "x".repeat(2_000_000) + "\n",
        "content/docs/c.md": "no front matter\n",
    });
    const r = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.equal(r.status, 0, r.stderr);
});

test("refuses a bundle that carries two refs", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    git(env.agent, "branch", "other");
    const file = path.join(env.root, "out.bundle");
    git(env.agent, "bundle", "create", "-q", file, `${env.base}..fix/x`, `${env.base}..other`);
    const r = publish(env, file, "fix/x");
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /exactly one ref/);
    assertNotPushed(env);
});

test("fast-forwards an existing remote branch that the agent built on", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "content/a.md": "b\n" });
    const first = publish(env, bundle(env, "fix/x"), "fix/x");
    assert.equal(first.status, 0, first.stderr);
    const tip = first.stdout.trim();
    git(env.agent, "fetch", "-q", "origin", "fix/x");
    git(env.agent, "checkout", "-q", "-B", "fix/x", "FETCH_HEAD");
    write(env.agent, "content/a.md", "c\n");
    git(env.agent, "commit", "-qam", "more");
    git(env.publisher, "fetch", "-q", "origin", "fix/x");
    const second = publish(env, bundle(env, "fix/x", tip), "fix/x", tip);
    assert.equal(second.status, 0, second.stderr);
    const pushed = second.stdout.trim();
    assert.equal(git(env.origin, "rev-parse", "refs/heads/fix/x"), pushed);
    assert.equal(git(env.origin, "rev-parse", `${pushed}^`), tip);
});

for (const rel of [
    "static/x/prettier.config.js",
    "static/x/.prettierrc",
    "static/x/.markdownlint.json",
    "content/x/package.json",
    "static/x/eslint.config.mjs",
    "static/js/site.JS",
    "content/x/helper.cjs",
    "static/x/tool.ts",
    "static/x/foo.config.json",
    "content/x/_content.gotmpl",
    "content/x/_content.md",
    "content/x/page.tmpl",
    "content/.claude/commands/x.md",
    "content/x/CLAUDE.md",
    "static/x/agents.local.md",
]) {
    test(`refuses code or tool config at ${rel}`, () => {
        const env = setup();
        commitOnBranch(env.agent, "fix/x", { [rel]: "x\n", "static/x/a.json": "{}\n" });
        const r = publish(env, bundle(env, "fix/x"), "fix/x");
        assert.notEqual(r.status, 0);
        assert.match(r.stderr, new RegExp(`code or tool config:\\n${rel.replace(/[.]/g, "\\.")}`));
        assertNotPushed(env);
    });
}

for (const name of [".", "..", ".git", ".GIT"]) {
    test(`refuses a tree entry named ${name}`, () => {
        const env = setup();
        git(env.agent, "checkout", "-q", "-b", "fix/x");
        const blob = execFileSync("git", ["hash-object", "-w", "--stdin"], { cwd: env.agent, input: "x\n", encoding: "utf8", env: ENV }).trim();
        const mk = (entries) => execFileSync("git", ["mktree"], { cwd: env.agent, input: entries, encoding: "utf8", env: ENV }).trim();
        const inner = mk(`100644 blob ${blob}\tevil.yml\n`);
        const bad = mk(`040000 tree ${inner}\t${name}\n`);
        const content = git(env.agent, "rev-parse", `${env.base}:content`);
        const contentTree = mk(git(env.agent, "ls-tree", content) + `\n040000 tree ${bad}\tx\n`);
        const root = mk(git(env.agent, "ls-tree", env.base).split("\n").filter((l) => !l.endsWith("\tcontent")).join("\n") + `\n040000 tree ${contentTree}\tcontent\n`);
        const commit = git(env.agent, "commit-tree", root, "-p", env.base, "-m", "raw");
        git(env.agent, "update-ref", "refs/heads/fix/x", commit);
        const r = publish(env, bundle(env, "fix/x"), "fix/x");
        assert.notEqual(r.status, 0);
        assert.match(r.stderr, /\., \.\. or \.git path component/);
        assertNotPushed(env);
    });
}

test("accepts a code path that ALLOW_CODE names, and only that one", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "static/check.js": "x\n" });
    const ok = publish(env, bundle(env, "fix/x"), "fix/x", env.base, ALLOW, DENY, { ALLOW_CODE: "^static/check\\.js$" });
    assert.equal(ok.status, 0, ok.stderr);

    const other = setup();
    commitOnBranch(other.agent, "fix/x", { "static/check.js": "x\n", "static/prettier.config.js": "x\n" });
    const r = publish(other, bundle(other, "fix/x"), "fix/x", other.base, ALLOW, DENY, { ALLOW_CODE: "^static/check\\.js$" });
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /code or tool config:\nstatic\/prettier\.config\.js$/m);
    assertNotPushed(other);
});

test("refuses an invalid ALLOW_CODE pattern", () => {
    const env = setup();
    commitOnBranch(env.agent, "fix/x", { "static/check.js": "x\n" });
    const r = publish(env, bundle(env, "fix/x"), "fix/x", env.base, ALLOW, DENY, { ALLOW_CODE: "(" });
    assert.notEqual(r.status, 0);
    assert.match(r.stderr, /invalid ALLOW_CODE pattern/);
    assertNotPushed(env);
});
