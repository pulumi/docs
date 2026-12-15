// Unit tests for scripts/check-program-package-managers.js.

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { checkProject, checkPrograms } = require("./check-program-package-managers.js");

const file = "static/programs/example-typescript/Pulumi.yaml";

test("a scalar nodejs runtime fails", () => {
    const errors = checkProject(file, "name: example\nruntime: nodejs\n");
    assert.equal(errors.length, 1);
    assert.match(errors[0], /^static\/programs\/example-typescript\/Pulumi\.yaml: .*it isn't set/);
});

test("a nodejs runtime with options but no package manager fails", () => {
    const errors = checkProject(file, "runtime:\n  name: nodejs\n  options:\n    typescript: false\n");
    assert.equal(errors.length, 1);
});

test("yarn as the package manager fails", () => {
    const errors = checkProject(file, "runtime:\n  name: nodejs\n  options:\n    packagemanager: yarn\n");
    assert.equal(errors.length, 1);
    assert.match(errors[0], /it's "yarn"/);
});

test("npm, pnpm and bun pass", () => {
    for (const pm of ["npm", "pnpm", "bun"]) {
        assert.deepEqual(checkProject(file, `runtime:\n  name: nodejs\n  options:\n    packagemanager: ${pm}\n`), []);
    }
});

test("other runtimes are ignored", () => {
    assert.deepEqual(checkProject(file, "runtime: python\n"), []);
    assert.deepEqual(checkProject(file, "runtime:\n  name: go\n"), []);
    assert.deepEqual(checkProject(file, "runtime: yaml\nresources: {}\n"), []);
});

test("every program in the repository passes", () => {
    assert.deepEqual(checkPrograms(process.cwd()), []);
});
