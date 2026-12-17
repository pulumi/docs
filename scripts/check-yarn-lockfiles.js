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
//   - a lockfile's cache key isn't CACHE_KEY, or an entry's checksum isn't a CACHE_KEY
//     sha512. Yarn treats a checksum with another prefix as stale and never checks it;
//   - a lockfile entry has no checksum. Yarn 4 usually records none for platform-specific
//     entries (those with `conditions:`), so a missing checksum is allowed only on such an
//     entry whose descriptors and resolution all name one package listed in
//     scripts/yarn-conditional-packages.txt;
//   - an unchecksummed entry resolves to anything but that package on npm (or Yarn's
//     built-in patch of it);
//   - a project's package.json turns a dependency's install scripts back on
//     (`dependenciesMeta.<name>.built: true`) outside ALLOWED_BUILT;
//   - a workflow, script, the Makefile, mise.toml, a husky hook or a project's
//     package.json overrides Yarn's settings through a YARN_* environment variable
//     outside ALLOWED_ENV, `yarn config set`, `yarn set version`, `yarn plugin import`,
//     --checksum-behavior, --no-immutable or --immutable=false.

const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

const YARN_RELEASE = {
    path: ".yarn/releases/yarn-4.19.0.cjs",
    sha256: "070ffef2a2b6877cd871864c16e29e8dd64a1a69cb493aaf4836c9d53c143163",
};

const CACHE_KEY = "10c0";
const CHECKSUM = new RegExp(`^${CACHE_KEY}/[0-9a-f]{128}$`);

const ALLOWED_YARNRC = {
    approvedGitRepositories: ['  - "https://github.com/pulumi/pulumi-design-system.git"'],
    enableScripts: "false",
    enableTelemetry: "false",
    nodeLinker: "node-modules",
    yarnPath: YARN_RELEASE.path,
};

const ALLOWED_ENV = new Set([]);

// The dependencies whose install scripts run, by project. Each one downloads a binary.
const ALLOWED_BUILT = {
    "package.json": ["cypress"],
    "theme/stencil/package.json": ["puppeteer"],
};
const PROJECT_MANIFESTS = [
    "package.json",
    "theme/package.json",
    "theme/stencil/package.json",
    "infrastructure/package.json",
    "infrastructure/versioned-docs/package.json",
];

function parseLockfile(text) {
    const entries = [];
    let current = null;
    for (const line of text.split(/\r?\n/)) {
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

function fromRegistry(name, resolution) {
    const escaped = name.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");
    const npm = new RegExp(`^${escaped}@npm:[0-9][0-9A-Za-z.+-]*$`);
    const builtinPatch = new RegExp(
        `^${escaped}@patch:${escaped}@npm%3A[0-9][0-9A-Za-z.+-]*#optional!builtin<compat/[a-z-]+>::version=[0-9A-Za-z.+-]+&hash=[0-9a-f]+$`,
    );
    return npm.test(resolution) || builtinPatch.test(resolution);
}

function checkLockfile(file, text, conditionalAllowed) {
    const entries = parseLockfile(text);
    if (!entries.some((e) => e.key === "__metadata")) {
        return [`${file}: not a Yarn 4 lockfile (no __metadata block). Run \`yarn install\` in its directory.`];
    }
    const problems = [];
    for (const entry of entries) {
        if (entry.key === "__metadata") {
            if (entry.fields.cacheKey !== CACHE_KEY) {
                problems.push(`${file}: cacheKey must be ${CACHE_KEY}.`);
            }
            continue;
        }
        if (isWorkspace(entry)) {
            continue;
        }
        if (entry.fields.checksum !== undefined) {
            if (!CHECKSUM.test(entry.fields.checksum)) {
                problems.push(`${file}: "${entry.key}" has a checksum that isn't a ${CACHE_KEY} sha512.`);
            }
            continue;
        }
        const names = new Set([
            ...entry.key.split(/,\s*/).map(packageName),
            packageName(entry.fields.resolution || ""),
        ]);
        const [name] = names;
        if (entry.fields.conditions === undefined) {
            problems.push(`${file}: "${entry.key}" has no checksum.`);
        } else if (names.size !== 1 || !conditionalAllowed.has(name)) {
            problems.push(
                `${file}: "${entry.key}" has no checksum, and isn't a single package listed in scripts/yarn-conditional-packages.txt.`,
            );
        } else if (!fromRegistry(name, entry.fields.resolution || "")) {
            problems.push(`${file}: "${entry.key}" has no checksum and doesn't resolve to ${name} on npm.`);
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
    // Yarn reads YARN_* environment variables case-insensitively.
    for (const match of text.matchAll(/\bYARN_[A-Z0-9_]+/gi)) {
        const name = match[0].toUpperCase();
        if (!allowedEnv.has(name)) {
            problems.push(`${file}: sets ${name}, which overrides Yarn's settings.`);
        }
    }
    // Commands are matched outside `#` comment lines, which may name them as advice.
    const code = text
        .split(/\r?\n/)
        .filter((line) => !line.trimStart().startsWith("#"))
        .join("\n");
    const yarn = String.raw`\byarn(?:\s+--cwd(?:\s+|=)\S+)?\s+`;
    for (const [pattern, what] of [
        [/--checksum-behavior/i, "passes --checksum-behavior"],
        [/--no-immutable|--immutable=false/i, "turns off --immutable"],
        [new RegExp(`${yarn}config\\s+set\\b`, "i"), "runs `yarn config set`"],
        [new RegExp(`${yarn}set\\s+version\\b`, "i"), "runs `yarn set version`"],
        [new RegExp(`${yarn}plugin\\s+import\\b`, "i"), "runs `yarn plugin import`"],
    ]) {
        if (pattern.test(code)) {
            problems.push(`${file}: ${what}.`);
        }
    }
    return [...new Set(problems)];
}

function checkBuilt(file, text) {
    let manifest;
    try {
        manifest = JSON.parse(text);
    } catch {
        return [`${file}: isn't valid JSON.`];
    }
    const allowed = ALLOWED_BUILT[file] || [];
    return Object.entries(manifest.dependenciesMeta || {})
        .filter(([name, meta]) => meta && meta.built === true && !allowed.includes(name))
        .map(([name]) => `${file}: turns on ${name}'s install scripts. See ALLOWED_BUILT in scripts/check-yarn-lockfiles.js.`);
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
        "mise.toml",
        ".husky",
        "package.json",
        "theme/package.json",
        "theme/stencil/package.json",
        "infrastructure/package.json",
        "infrastructure/versioned-docs/package.json",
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

function checkFiles(root, files) {
    const selfTest = path.relative(root, __filename).replace(/\.js$/, ".test.js");
    const self = path.relative(root, __filename);
    const conditionalAllowed = loadConditionalAllowed(root);
    const problems = [...checkRelease(root)];
    for (const file of files) {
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
        } else if (file !== self && file !== selfTest) {
            if (PROJECT_MANIFESTS.includes(file)) {
                problems.push(...checkBuilt(file, read()));
            }
            problems.push(...checkOverrides(file, read()));
        }
    }
    return problems;
}

function main() {
    const root = path.resolve(__dirname, "..");
    const problems = checkFiles(root, trackedFiles(root));
    if (problems.length > 0) {
        console.error("check-yarn-lockfiles: Yarn's release, settings or lockfiles changed in a way that needs review:");
        for (const problem of problems) {
            console.error(`  - ${problem}`);
        }
        process.exit(1);
    }
}

module.exports = {
    parseLockfile,
    packageName,
    fromRegistry,
    checkLockfile,
    checkYarnrc,
    checkOverrides,
    checkBuilt,
    checkRelease,
    checkFiles,
    ALLOWED_YARNRC,
    YARN_RELEASE,
    CACHE_KEY,
};

if (require.main === module) {
    main();
}
