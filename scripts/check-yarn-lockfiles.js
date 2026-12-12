#!/usr/bin/env node
// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Keeps the CI yarn cache safe to restore in jobs that hold secrets.
//
// Yarn 4 checks every package it takes from its cache against the checksum recorded in
// yarn.lock and refuses a mismatch, so a poisoned cache entry can fail a build but can't
// swap in different code. That only holds while every lockfile entry has a checksum and
// nothing relaxes checksumBehavior. `make lint` runs this to fail when either stops
// being true:
//
//   - every tracked yarn.lock is a Yarn 4 lockfile (a Yarn 1 one has no checksums Yarn 4
//     can check), and every package entry in it carries a checksum. The exception is
//     platform-specific packages (entries with `conditions:`): Yarn 4 never records a
//     checksum for those and installs them from the cache unchecked, so scripts/ensure.sh
//     deletes their archives from the cache in CI before installing;
//   - no tracked .yarnrc.yml sets checksumBehavior to anything but "throw";
//   - nothing in workflows, scripts or the Makefile sets YARN_CHECKSUM_BEHAVIOR or
//     passes --checksum-behavior.

const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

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

function needsChecksum(entry) {
    if (entry.key === "__metadata") {
        return false;
    }
    const resolution = entry.fields.resolution || "";
    if (/@(workspace|link|portal):/.test(resolution)) {
        return false;
    }
    if (entry.fields.conditions) {
        return false;
    }
    return entry.fields.linkType !== "soft";
}

function checkLockfile(file, text) {
    const problems = [];
    const entries = parseLockfile(text);
    if (!entries.some((e) => e.key === "__metadata")) {
        return [`${file}: not a Yarn 4 lockfile (no __metadata block). Run \`yarn install\` in its directory.`];
    }
    for (const entry of entries) {
        if (needsChecksum(entry) && !entry.fields.checksum) {
            problems.push(`${file}: "${entry.key}" has no checksum.`);
        }
    }
    return problems;
}

function checkYarnrc(file, text) {
    const match = text.match(/^checksumBehavior:\s*["']?([A-Za-z]+)["']?\s*$/m);
    if (match && match[1] !== "throw") {
        return [`${file}: checksumBehavior is "${match[1]}"; it must be "throw" (or unset).`];
    }
    return [];
}

function checkOverrides(file, text) {
    if (/YARN_CHECKSUM_BEHAVIOR|--checksum-behavior/.test(text)) {
        return [`${file}: overrides Yarn's checksum behavior.`];
    }
    return [];
}

function trackedFiles(root) {
    const pathspecs = [":(glob)**/yarn.lock", ":(glob)**/.yarnrc.yml", ".github", "scripts", "Makefile"];
    return execFileSync("git", ["ls-files", "-z", "--", ...pathspecs], { cwd: root, encoding: "utf8", maxBuffer: 64 * 1024 * 1024 })
        .split("\0")
        .filter(Boolean);
}

function main() {
    const root = path.resolve(__dirname, "..");
    const self = path.relative(root, __filename);
    const problems = [];
    for (const file of trackedFiles(root)) {
        const base = path.basename(file);
        const read = () => fs.readFileSync(path.join(root, file), "utf8");
        if (base === "yarn.lock") {
            problems.push(...checkLockfile(file, read()));
        } else if (base === ".yarnrc.yml") {
            problems.push(...checkYarnrc(file, read()));
        } else if (
            file !== self &&
            !file.endsWith(".test.js") &&
            (file.startsWith(".github/") || file.startsWith("scripts/") || file === "Makefile")
        ) {
            problems.push(...checkOverrides(file, read()));
        }
    }
    if (problems.length > 0) {
        console.error("check-yarn-lockfiles: the CI yarn cache is only safe while every package is checksummed:");
        for (const problem of problems) {
            console.error(`  - ${problem}`);
        }
        process.exit(1);
    }
}

module.exports = { parseLockfile, checkLockfile, checkYarnrc, checkOverrides };

if (require.main === module) {
    main();
}
