"""File types a content-review patch may add, change or delete.

The publish jobs apply a model-written patch and then run `make lint` with
credentials in reach. The linters find config files by searching up from the
files they check, and some of those configs are code (a `prettier.config.js`,
or a `.prettierrc` that names plugins). So every path a patch touches has to
be a kind of file that no tool here executes or reads as config, as well as
inside its lane's directories.

Shared by publish-gate.py (all three lanes) and verify-glowup-scope.py (the
glow-up re-check) so the two apply one rule. verify-glowup-scope.py reads
paths from text diff headers, so it doesn't see a binary file; publish-gate.py
reads every path the patch actually stages, and is the check that holds.
scripts/publish-agent-
branch.sh applies the same idea to the link-fix and brand-sync agents.
"""

from __future__ import annotations

from pathlib import PurePosixPath

# Page-bundle assets: media and PDFs Hugo copies or links to. No
# scripts, no data or config formats, no templates.
ASSET_SUFFIXES = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".avif",
    ".mp4", ".webm", ".mp3", ".pdf",
})

MARKDOWN = frozenset({".md"})
TEMPLATE_SUFFIXES = frozenset({".html", ".md"})
DATA_SUFFIXES = frozenset({".yaml", ".yml", ".json", ".toml"})
REDIRECT_SUFFIXES = frozenset({".txt"})

# Read as tool config wherever they sit (lint-staged runs at `git commit`).
PACKAGE_MANIFESTS = frozenset({"package.json", "package.yaml", "package.yml"})


def suffix_allowed(path: str, suffixes: frozenset[str]) -> bool:
    """True when `path` has no hidden component and its suffix is listed.

    A hidden file or directory anywhere in the path (`.prettierrc`,
    `.markdownlint.json`, `.husky/…`) is refused whatever its suffix: those
    are tool configs. So is a package manifest (`package.json` and its YAML
    forms), which tools such as lint-staged read from any directory, and any
    `*.config.*` name, the shape tools look for.
    """
    p = PurePosixPath(path)
    if any(part.startswith(".") for part in p.parts) or ".." in p.parts:
        return False
    name = p.name.lower()
    if ".config." in name or name in PACKAGE_MANIFESTS:
        return False
    return p.suffix.lower() in suffixes


def self_test() -> None:
    ok = [("content/docs/a/diagram.png", ASSET_SUFFIXES),
          ("content/docs/a/clip.MP4", ASSET_SUFFIXES),
          ("data/glossary.toml", DATA_SUFFIXES),
          ("layouts/shortcodes/notes.html", TEMPLATE_SUFFIXES),
          ("content/docs/iac/concepts/config.md", MARKDOWN),
          ("content/blog/x/config.png", ASSET_SUFFIXES)]
    bad = [("content/docs/a/prettier.config.js", ASSET_SUFFIXES),
           ("content/docs/a/.prettierrc", ASSET_SUFFIXES),
           ("content/docs/a/.prettierrc.json", DATA_SUFFIXES),
           ("content/docs/a/package.json", ASSET_SUFFIXES),
           ("data/package.json", DATA_SUFFIXES),
           ("data/sub/package.yaml", DATA_SUFFIXES),
           ("content/../Makefile.md", MARKDOWN),
           ("content/docs/a/x.config.png", ASSET_SUFFIXES),
           ("content/.husky/x.png", ASSET_SUFFIXES),
           ("content/docs/a/notes", ASSET_SUFFIXES),
           ("content/docs/a/notes.txt", ASSET_SUFFIXES),
           ("content/docs/a/x.cjs", ASSET_SUFFIXES),
           ("content/docs/a/x.gotmpl", ASSET_SUFFIXES)]
    for path, s in ok:
        assert suffix_allowed(path, s), path
    for path, s in bad:
        assert not suffix_allowed(path, s), path


if __name__ == "__main__":
    self_test()
    print("_scope_paths self-test passed")
