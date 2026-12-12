#!/usr/bin/env node
// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Guards how Yarn is installed and configured, since every `yarn` call in every job
// (including the ones holding deploy credentials) runs the committed Yarn release with
// the committed settings. `make lint` runs this and fails when:
//
//   - the committed Yarn release doesn't match the pinned sha256 below, or yarnPath
//     points anywhere else. To upgrade Yarn, run `yarn set version <x.y.z>`, check the
//     new file against bin/yarn.js in @yarnpkg/cli-dist@<x.y.z> on npm, and update
//     YARN_RELEASE here;
//   - .yarnrc.yml sets a key outside ALLOWED_YARNRC, or a security setting to anything
//     but its pinned value, or another .yarnrc.yml or .yarnrc is tracked;
//   - a tracked yarn.lock is still in Yarn 1 format;
//   - a lockfile entry has no checksum. Yarn 4 never records one for platform-specific
//     entries (those with `conditions:`), so those are allowed only for the package
//     names in scripts/yarn-conditional-packages.txt;
//   - a workflow, script or the Makefile overrides Yarn's settings through a YARN_*
//     environment variable outside ALLOWED_ENV, or passes --checksum-behavior.

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

const YARN_RELEASE = {
    path: ".yarn/releases/yarn-4.19.0.cjs",
    sha256: "070ffef2a2b6877cd871864c16e29e8dd64a1a69cb493aaf4836c9d53c143163",
};

const ALLOWED_YARNRC = {
    approvedGitRepositories: ['  - "https://github.com/pulumi/pulumi-design-system.git"'],
    enableScripts: "false",
    enableTelemetry: "false",
    nodeLinker: "node-modules",
    yarnPath: YARN_RELEASE.path,
};

// The jobs that restore the yarn cache use a project cache; see scripts/ensure.sh.
const ALLOWED_ENV = new Set(["YARN_ENABLE_GLOBAL_CACHE", "YARN_CACHE_FOLDER", "YARN_ENABLE_MIRROR"]);

function parseLockfile(text) {
    const entries = [];
    let current = null;
    for (const line of text.split("\n")) {
        if (line === "" || line.startsWith("#")) {
            continue;
        }
        if (!line.startsWith(" ")) {
            current = { key: line.replace(/:$/, "").replace(/^"|"$/g, ""), fields: {} };
            entries.push(current);
            continue;
        }
        const field = line.match(/^ {2}([A-Za-z]+):\s*(.*)$/);
        if (current && field) {
            current.fields[field[1]] = field[2].replace(/^"|"$/g, "");
        }
    }
    return entries;
}

function packageName(key) {
    const match = key.match(/^(@[^@/]+\/[^@]+|[^@]+)@/);
    return match ? match[1] : key;
}

function isWorkspace(entry) {
    return /@(workspace|link|portal):/.test(entry.fields.resolution || "") && entry.fields.linkType === "soft";
}

function checkLockfile(file, text, conditionalAllowed) {
    const entries = parseLockfile(text);
    if (!entries.some((e) => e.key === "__metadata")) {
        return [`${file}: not a Yarn 4 lockfile (no __metadata block). Run \`yarn install\` in its directory.`];
    }
    const problems = [];
    for (const entry of entries) {
        if (entry.key === "__metadata" || isWorkspace(entry)) {
            continue;
        }
        if (entry.fields.conditions !== undefined) {
            const name = packageName(entry.key);
            if (!conditionalAllowed.has(name)) {
                problems.push(
                    `${file}: "${entry.key}" has \`conditions:\`, but ${name} isn't in scripts/yarn-conditional-packages.txt.`,
                );
            }
        } else if (!entry.fields.checksum) {
            problems.push(`${file}: "${entry.key}" has no checksum.`);
        }
    }
    return problems;
}

function parseYarnrc(text) {
    const settings = {};
    let current = null;
    for (const line of text.split("\n")) {
        if (line.trim() === "" || line.trim().startsWith("#")) {
            continue;
        }
        const top = line.match(/^([A-Za-z]+):\s*(.*)$/);
        if (top) {
            current = top[1];
            settings[current] = top[2] === "" ? [] : top[2].replace(/^["']|["']$/g, "");
        } else if (current && Array.isArray(settings[current])) {
            settings[current].push(line);
        } else {
            settings[`<unparsed line ${JSON.stringify(line)}>`] = "";
        }
    }
    return settings;
}

function checkYarnrc(file, text) {
    const problems = [];
    const settings = parseYarnrc(text);
    for (const [key, value] of Object.entries(settings)) {
        if (!(key in ALLOWED_YARNRC)) {
            problems.push(`${file}: "${key}" isn't an allowed setting. See ALLOWED_YARNRC in scripts/check-yarn-lockfiles.js.`);
        } else if (JSON.stringify(value) !== JSON.stringify(ALLOWED_YARNRC[key])) {
            problems.push(`${file}: "${key}" must be ${JSON.stringify(ALLOWED_YARNRC[key])}.`);
        }
    }
    for (const key of Object.keys(ALLOWED_YARNRC)) {
        if (!(key in settings)) {
            problems.push(`${file}: "${key}" is missing; it must be ${JSON.stringify(ALLOWED_YARNRC[key])}.`);
        }
    }
    return problems;
}

function checkRelease(root) {
    const file = path.join(root, YARN_RELEASE.path);
    if (!fs.existsSync(file)) {
        return [`${YARN_RELEASE.path} is missing.`];
    }
    const sha256 = crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
    if (sha256 !== YARN_RELEASE.sha256) {
        return [`${YARN_RELEASE.path} has sha256 ${sha256}, not the pinned ${YARN_RELEASE.sha256}.`];
    }
    return [];
}

function checkOverrides(file, text, allowedEnv = ALLOWED_ENV) {
    const problems = [];
    for (const match of text.matchAll(/\bYARN_[A-Z_]+/g)) {
        if (!allowedEnv.has(match[0])) {
            problems.push(`${file}: sets ${match[0]}, which overrides Yarn's settings.`);
        }
    }
    if (/--checksum-behavior/.test(text)) {
        problems.push(`${file}: passes --checksum-behavior.`);
    }
    return [...new Set(problems)];
}

function trackedFiles(root) {
    const pathspecs = [
        ":(glob)**/yarn.lock",
        ":(glob)**/.yarnrc.yml",
        ":(glob)**/.yarnrc",
        ".yarn/releases",
        ".github",
        "scripts",
        "Makefile",
    ];
    return execFileSync("git", ["ls-files", "-z", "--", ...pathspecs], {
        cwd: root,
        encoding: "utf8",
        maxBuffer: 64 * 1024 * 1024,
    })
        .split("\0")
        .filter(Boolean);
}

function loadConditionalAllowed(root) {
    const text = fs.readFileSync(path.join(root, "scripts/yarn-conditional-packages.txt"), "utf8");
    return new Set(
        text
            .split("\n")
            .map((l) => l.trim())
            .filter((l) => l && !l.startsWith("#")),
    );
}

function main() {
    const root = path.resolve(__dirname, "..");
    const self = path.relative(root, __filename);
    const conditionalAllowed = loadConditionalAllowed(root);
    const problems = [...checkRelease(root)];
    for (const file of trackedFiles(root)) {
        const base = path.basename(file);
        const read = () => fs.readFileSync(path.join(root, file), "utf8");
        if (base === "yarn.lock") {
            problems.push(...checkLockfile(file, read(), conditionalAllowed));
        } else if (file === ".yarnrc.yml") {
            problems.push(...checkYarnrc(file, read()));
        } else if (base === ".yarnrc.yml" || base === ".yarnrc") {
            problems.push(`${file}: only the root .yarnrc.yml may configure Yarn.`);
        } else if (file.startsWith(".yarn/releases/")) {
            if (file !== YARN_RELEASE.path) {
                problems.push(`${file}: only ${YARN_RELEASE.path} may be committed under .yarn/releases.`);
            }
        } else if (file !== self && !file.endsWith(".test.js")) {
            problems.push(...checkOverrides(file, read()));
        }
    }
    if (problems.length > 0) {
        console.error("check-yarn-lockfiles: Yarn's release, settings or lockfiles changed in a way that needs review:");
        for (const problem of problems) {
            console.error(`  - ${problem}`);
        }
        process.exit(1);
    }
}

module.exports = { parseLockfile, packageName, checkLockfile, checkYarnrc, checkOverrides, ALLOWED_YARNRC };

if (require.main === module) {
    main();
}
