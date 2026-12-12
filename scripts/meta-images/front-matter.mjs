import matter from "gray-matter"

const REFUSED = "JavaScript front matter is not allowed"

const refuse = () => {
    throw new Error(REFUSED)
}

const SAFE_ENGINES = { javascript: refuse, js: refuse }

export function frontMatter(text) {
    return matter(text, { engines: SAFE_ENGINES })
}

try {
    frontMatter("---js\n{}\n---\n")
    throw new Error("gray-matter no longer honors the disabled JavaScript engine; fix scripts/meta-images/front-matter.mjs")
} catch (err) {
    if (err.message !== REFUSED) throw err
}
