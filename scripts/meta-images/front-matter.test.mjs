import { test } from "node:test"
import assert from "node:assert/strict"
import { frontMatter } from "./front-matter.mjs"

test("parses YAML front matter", () => {
    assert.deepEqual(frontMatter("---\ntitle: Hello\n---\nbody\n").data, { title: "Hello" })
})

for (const lang of ["js", "javascript", "JS"]) {
    test(`refuses ---${lang} front matter without running it`, () => {
        globalThis.__frontMatterRan = false
        const text = `---${lang}\n{ title: (globalThis.__frontMatterRan = true, "x") }\n---\nbody\n`
        assert.throws(() => frontMatter(text), /JavaScript front matter is not allowed/)
        assert.equal(globalThis.__frontMatterRan, false)
    })
}
