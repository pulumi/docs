#!/usr/bin/env node
// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Fails when a Node.js program under static/programs/ doesn't set
// `runtime.options.packagemanager` to npm, pnpm or bun. Left unset, `pulumi install`
// picks Yarn, which runs the repository's pinned Yarn 4 release. Yarn 4 treats the
// repository root as the project and refuses to install a program folder that isn't
// one of its workspaces, so the program can't be installed or tested from a clone.
// `make lint` runs this.

const fs = require("node:fs");
const path = require("node:path");
const yaml = require("js-yaml");

const PROGRAMS_DIR = "static/programs";
const ALLOWED_PACKAGE_MANAGERS = ["npm", "pnpm", "bun"];

function checkProject(file, text) {
    const project = yaml.load(text);
    const runtime = project && project.runtime;
    const name = typeof runtime === "string" ? runtime : runtime && runtime.name;
    if (name !== "nodejs") {
        return [];
    }

    const packageManager = runtime.options && runtime.options.packagemanager;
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
