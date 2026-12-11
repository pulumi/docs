import matter from "gray-matter"

const refuse = () => {
    throw new Error("JavaScript front matter is not allowed")
}

const SAFE_ENGINES = { javascript: refuse, js: refuse }

export function frontMatter(text) {
    return matter(text, { engines: SAFE_ENGINES })
}
