#!/usr/bin/env python3
"""Remove credentials and internal links from review output before it publishes.

pulumi/docs is public, and so are the review cards and the evidence page. This
is the deterministic backstop behind references/public-disclosure.md: it runs
on text that is about to be published and replaces two kinds of match with a
marker.

  credential     token-shaped strings, private key blocks, user:pass@ URLs
  internal-link  links into Linear, Notion workspaces, Slack, Google Docs,
                 Drive and Sites, and corp.pulumi.com hosts
  private-source file and tree links into private Pulumi repositories, and
                 source paths that exist only in them

Pages that are published on purpose (notion.site, Google Forms) are left alone.

It can't recognize a described vulnerability or a paraphrased internal
document. The prompt rules are the control for those.

Usage:
  disclosure-guard.py --in-place FILE [FILE ...]
  disclosure-guard.py --check FILE [FILE ...]     # exit 3 on any match
  disclosure-guard.py < in > out

Warnings name the file, the kind of match and a count. They never include the
matched text, because the Actions log is public too.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

CREDENTIAL = "credential"
INTERNAL_LINK = "internal-link"
PRIVATE_SOURCE = "private-source"

MARKERS = {
    CREDENTIAL: "[REDACTED]",
    INTERNAL_LINK: "[internal link removed]",
    PRIVATE_SOURCE: "[private source path removed]",
}

# A private repository's PR or issue number (`pulumi/pulumi-service#123`) stays:
# the review names one when a claim rests on a change it can't read.
PRIVATE_REPOS = ("pulumi-service",)
# Top-level directories that only private Pulumi repositories have.
PRIVATE_SOURCE_ROOTS = ("cmd/service/",)
_REPOS = "|".join(re.escape(r) for r in PRIVATE_REPOS)
_ROOTS = "|".join(re.escape(r) for r in PRIVATE_SOURCE_ROOTS)

# The URL tail stops at whitespace and at the characters that close a Markdown
# link, an HTML attribute or a JSON string, so the text around a match keeps
# its structure. It also gives back trailing sentence punctuation.
_TAIL = r"""[^\s<>"'`)\]\\]*(?<![.,;:!?])"""

# A credential or host must start where a word starts. `\b` isn't enough: it
# fails after `_` or a digit, and without a left anchor the optional-prefix
# patterns below retry at every character of a long unbroken run.
_L = r"(?<![A-Za-z0-9])"
_HOST_L = r"(?<![A-Za-z0-9.\-])(?:https?://)?"
_SEP = r"(?:\r?\n|\\n)"

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    # A whole key block when only base64 and whitespace sit between the BEGIN
    # and END lines. Otherwise the header and the base64 lines directly under
    # it, so a card that only quotes the header loses the header alone.
    (CREDENTIAL, re.compile(
        r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----(?:"
        r"(?:[A-Za-z0-9+/=\s>]|\\n)*-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----"
        r"|(?:[ \t]*" + _SEP + r"[ \t>]*[A-Za-z0-9+/=]{16,})*)")),
    (CREDENTIAL, re.compile(_L + r"gh[pousr]_[A-Za-z0-9]{20,}")),
    (CREDENTIAL, re.compile(_L + r"github_pat_[A-Za-z0-9_]{20,}")),
    (CREDENTIAL, re.compile(_L + r"sk-[A-Za-z0-9_\-]{16,}")),
    (CREDENTIAL, re.compile(_L + r"[sr]k_(?:live|test)_[A-Za-z0-9]{16,}")),
    (CREDENTIAL, re.compile(_L + r"(?:AKIA|ASIA)[0-9A-Z]{16}(?![0-9A-Z])")),
    (CREDENTIAL, re.compile(_L + r"AIza[0-9A-Za-z_\-]{35}(?![0-9A-Za-z_\-])")),
    (CREDENTIAL, re.compile(_L + r"pul-[a-f0-9]{32,}")),
    (CREDENTIAL, re.compile(_L + r"glpat-[A-Za-z0-9_\-]{20,}")),
    (CREDENTIAL, re.compile(_L + r"npm_[A-Za-z0-9]{36}(?![A-Za-z0-9])")),
    (CREDENTIAL, re.compile(_L + r"xox[abeoprs]-[A-Za-z0-9\-]{10,}")),
    (CREDENTIAL, re.compile(
        _L + r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    (CREDENTIAL, re.compile(_L + r"Bearer[ \t]+[A-Za-z0-9._~+/\-]{20,}=*")),
    (CREDENTIAL, re.compile(r"https?://hooks\.slack\.com/services/" + _TAIL, re.I)),
    (CREDENTIAL, re.compile(
        r"(?<![A-Za-z0-9+.\-])[a-z][a-z0-9+.\-]*://[^/\s:@<>\"']+:[^/\s@<>\"']+@" + _TAIL,
        re.I)),
    (INTERNAL_LINK, re.compile(_HOST_L + r"(?:www\.)?linear\.app/" + _TAIL, re.I)),
    (INTERNAL_LINK, re.compile(_HOST_L + r"(?:[a-z0-9\-]+\.)?notion\.so/" + _TAIL, re.I)),
    (INTERNAL_LINK, re.compile(
        _HOST_L + r"(?:[a-z0-9\-]+\.)+slack\.com/(?:archives|files|files-pri|team|client)/"
        + _TAIL, re.I)),
    (INTERNAL_LINK, re.compile(
        _HOST_L + r"docs\.google\.com/(?:document|spreadsheets|presentation|open)[/?]"
        + _TAIL, re.I)),
    (INTERNAL_LINK, re.compile(
        _HOST_L + r"drive\.google\.com/(?:file|drive|open)" + _TAIL, re.I)),
    (INTERNAL_LINK, re.compile(_HOST_L + r"sites\.google\.com/" + _TAIL, re.I)),
    (INTERNAL_LINK, re.compile(
        _HOST_L + r"(?:[a-z0-9\-]+\.)+corp\.pulumi\.com(?![A-Za-z0-9\-])" + _TAIL, re.I)),
    (PRIVATE_SOURCE, re.compile(
        _HOST_L + r"(?:(?:www\.)?github\.com/pulumi/(?:" + _REPOS
        + r")/(?:blob|tree|raw|blame|commit)/"
        r"|raw\.githubusercontent\.com/pulumi/(?:" + _REPOS + r")/"
        r"|api\.github\.com/repos/pulumi/(?:" + _REPOS + r")/(?:contents|git|commits)/)"
        + _TAIL, re.I)),
    (PRIVATE_SOURCE, re.compile(
        r"(?<![A-Za-z0-9_\-])(?:(?:pulumi/)?(?:" + _REPOS + r")/)?(?:" + _ROOTS + r")"
        r"[A-Za-z0-9_./\-]*(?<![.\-])(?::\d+(?:-\d+)?)?")),
]


def scan(text: str) -> tuple[str, Counter]:
    """Return the text with every match replaced, and a count per kind."""
    hits: Counter = Counter()
    out = text
    for kind, pat in _PATTERNS:
        out, n = pat.subn(MARKERS[kind], out)
        if n:
            hits[kind] += n
    return out, hits


def _warn(label: str, hits: Counter) -> None:
    summary = ", ".join(f"{n} {kind}" for kind, n in sorted(hits.items()))
    print(
        f"::warning::disclosure-guard: removed {summary} from {label} before publish. "
        "See references/public-disclosure.md.",
        file=sys.stderr,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--in-place", action="store_true", help="rewrite each FILE")
    mode.add_argument("--check", action="store_true", help="change nothing; exit 3 on a match")
    ap.add_argument("files", nargs="*", type=Path)
    args = ap.parse_args()

    if not args.files:
        if args.in_place or args.check:
            ap.error("--in-place and --check need at least one FILE")
        out, hits = scan(sys.stdin.read())
        sys.stdout.write(out)
        if hits:
            _warn("stdin", hits)
        return 0

    if not (args.in_place or args.check):
        ap.error("pass --in-place or --check with FILE arguments")

    found = False
    for path in args.files:
        text = path.read_text(encoding="utf-8", errors="surrogateescape")
        out, hits = scan(text)
        if not hits:
            continue
        found = True
        _warn(path.name, hits)
        if args.in_place:
            path.write_text(out, encoding="utf-8", errors="surrogateescape")
    return 3 if (found and args.check) else 0


if __name__ == "__main__":
    sys.exit(main())
