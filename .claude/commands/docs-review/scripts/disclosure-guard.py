#!/usr/bin/env python3
"""Remove credentials and internal links from review output before it publishes.

pulumi/docs is public, and so are the review cards and the evidence page. This
is the deterministic backstop behind references/public-disclosure.md: it runs
on text that is about to be published and replaces two kinds of match with a
marker.

  credential     token-shaped strings, private key blocks, user:pass@ URLs
  internal-link  links into Linear, Notion, Slack, Google Docs and Drive, and
                 corp.pulumi.com hosts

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

MARKERS = {
    CREDENTIAL: "[REDACTED]",
    INTERNAL_LINK: "[internal link removed]",
}

# The URL tail stops at whitespace and at the characters that close a Markdown
# link, an HTML attribute or a JSON string, so the text around a match keeps
# its structure. It also gives back trailing sentence punctuation.
_TAIL = r"""[^\s<>"'`)\]\\]*(?<![.,;:!?])"""

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (CREDENTIAL, re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)",
        re.S)),
    (CREDENTIAL, re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    (CREDENTIAL, re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    (CREDENTIAL, re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}")),
    (CREDENTIAL, re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    (CREDENTIAL, re.compile(r"\bpul-[a-f0-9]{32,}\b")),
    (CREDENTIAL, re.compile(r"\bxox[abeoprs]-[A-Za-z0-9\-]{10,}")),
    (CREDENTIAL, re.compile(
        r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    (CREDENTIAL, re.compile(r"https?://hooks\.slack\.com/services/" + _TAIL)),
    (CREDENTIAL, re.compile(r"\b[a-z][a-z0-9+.\-]*://[^/\s:@<>\"']+:[^/\s@<>\"']+@" + _TAIL)),
    (INTERNAL_LINK, re.compile(r"(?:https?://)?(?:www\.)?linear\.app/" + _TAIL)),
    (INTERNAL_LINK, re.compile(
        r"(?:https?://)?(?:[a-z0-9\-]+\.)?notion\.(?:so|site)/" + _TAIL)),
    (INTERNAL_LINK, re.compile(
        r"(?:https?://)?[a-z0-9\-]+\.slack\.com/(?:archives|files|team|client)/" + _TAIL)),
    (INTERNAL_LINK, re.compile(
        r"(?:https?://)?docs\.google\.com/(?:document|spreadsheets|presentation|forms)/"
        + _TAIL)),
    (INTERNAL_LINK, re.compile(
        r"(?:https?://)?drive\.google\.com/(?:file|drive|open)" + _TAIL)),
    (INTERNAL_LINK, re.compile(
        r"(?:https?://)?(?:[a-z0-9\-]+\.)+corp\.pulumi\.com\b" + _TAIL)),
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
        text = path.read_text(encoding="utf-8")
        out, hits = scan(text)
        if not hits:
            continue
        found = True
        _warn(path.name, hits)
        if args.in_place:
            path.write_text(out, encoding="utf-8")
    return 3 if (found and args.check) else 0


if __name__ == "__main__":
    sys.exit(main())
