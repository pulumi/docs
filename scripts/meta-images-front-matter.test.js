const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

const load = () => import(pathToFileURL(path.join(__dirname, "meta-images", "front-matter.mjs")).href);

test("parses YAML front matter", async () => {
    const { frontMatter } = await load();
    assert.deepEqual(frontMatter("---\ntitle: Hello\n---\nbody\n").data, { title: "Hello" });
});

for (const lang of ["js", "javascript", "JS"]) {
    test(`refuses ---${lang} front matter without running it`, async () => {
        const { frontMatter } = await load();
        globalThis.__frontMatterRan = false;
        const text = `---${lang}\n{ title: (globalThis.__frontMatterRan = true, "x") }\n---\nbody\n`;
        assert.throws(() => frontMatter(text), /JavaScript front matter is not allowed/);
        assert.equal(globalThis.__frontMatterRan, false);
    });
}
