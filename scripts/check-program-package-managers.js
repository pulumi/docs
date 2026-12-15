#!/usr/bin/env node
// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Fails when a Node.js program under static/programs/ doesn't set
// `runtime.options.packagemanager` to npm, pnpm or bun. Left unset, `pulumi install`
// picks Yarn, which runs the repository's pinned Yarn 4 release. Yarn 4 treats the
// repository root as the project and refuses to install a program folder that isn't
// one of its workspaces, so the program can't be installed or tested from a clone.
// `make lint` runs this. It reads the `runtime` block with a small parser rather than
// js-yaml because CI runs the unit tests before installing dependencies.

const fs = require("node:fs");
const path = require("node:path");

const PROGRAMS_DIR = "static/programs";
const ALLOWED_PACKAGE_MANAGERS = ["npm", "pnpm", "bun"];

function scalar(value) {
    return value
        .replace(/\s+#.*$/, "")
        .trim()
        .replace(/^(["'])(.*)\1$/, "$2");
}

function readRuntime(text) {
    const lines = text.split(/\r?\n/);
    const start = lines.findIndex((line) => /^runtime:/.test(line));
    if (start === -1) {
        return undefined;
    }
    const inline = scalar(lines[start].slice("runtime:".length));
    if (inline !== "") {
        return { name: inline, options: {} };
    }

    const runtime = { name: undefined, options: {} };
    let section;
    let baseIndent;
    for (const line of lines.slice(start + 1)) {
        if (/^\s*(#.*)?$/.test(line)) {
            continue;
        }
        const match = /^(\s+)([\w-]+):(.*)$/.exec(line);
        if (!match) {
            break;
        }
        const [, indent, key, rest] = match;
        baseIndent ??= indent.length;
        if (indent.length === baseIndent) {
            section = key;
            if (key === "name") {
                runtime.name = scalar(rest);
            }
        } else if (section === "options") {
            runtime.options[key] = scalar(rest);
        }
    }
    return runtime;
}

function checkProject(file, text) {
    const runtime = readRuntime(text);
    if (!runtime || runtime.name !== "nodejs") {
        return [];
    }

    const packageManager = runtime.options.packagemanager;
    if (ALLOWED_PACKAGE_MANAGERS.includes(packageManager)) {
        return [];
    }

    const found = packageManager === undefined ? "it isn't set" : `it's ${JSON.stringify(packageManager)}`;
    return [
        `${file}: set runtime.options.packagemanager to one of ${ALLOWED_PACKAGE_MANAGERS.join(", ")} (${found}). ` +
            "Yarn can't install a program inside this repository.",
    ];
}

function projectFiles(root) {
    const dir = path.join(root, PROGRAMS_DIR);
    return fs
        .readdirSync(dir, { withFileTypes: true })
        .filter((entry) => entry.isDirectory())
        .flatMap((entry) =>
            ["Pulumi.yaml", "Pulumi.yml"]
                .map((name) => path.join(PROGRAMS_DIR, entry.name, name))
                .filter((file) => fs.existsSync(path.join(root, file))),
        );
}

function checkPrograms(root) {
    return projectFiles(root).flatMap((file) => checkProject(file, fs.readFileSync(path.join(root, file), "utf8")));
}

if (require.main === module) {
    const errors = checkPrograms(process.cwd());
    for (const error of errors) {
        console.error(`error: ${error}`);
    }
    if (errors.length > 0) {
        process.exit(1);
    }
}

module.exports = { checkProject, checkPrograms, ALLOWED_PACKAGE_MANAGERS };
