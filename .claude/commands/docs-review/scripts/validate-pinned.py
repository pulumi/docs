#!/usr/bin/env python3
"""validate-pinned.py — validate a rendered pinned-review body.

Runs the deterministic structural and computational invariants in the RULES
registry on the rendered review body BEFORE pinned-comment.sh upsert publishes
it. On violations, writes a structured fix-me marker (JSON + rendered markdown)
and exits 1; the caller re-renders and re-runs.

Subcommands:
  check  --body-file <path> --pr <N> [--repo <owner/repo>]
         [--output-json <path>] [--output-markdown <path>]
                       Run all rules. On violations, write fix-me marker
                       and exit 1; otherwise exit 0.
  show-rules           Print the rule registry (id, description, hint).
  schema-version       Print the validator's schema version.

Exit codes:
  0  no violations
  1  violations (fix-me marker written)
  2  usage / config error

Schema version: 19 (v18→v19 adds the `framing-drift` (🌀) fact-check verdict:
  "the anchor value is accurate but the claim's published meaning differs from
  what the source supports" (widened denominator, present usage → future
  intent, dropped qualifier — PR #20550's 66%-CNCF shape, which previously
  soft-pedaled into ✅ verified prose because the vocabulary forced a
  verified/contradicted binary). Added to `TRAIL_VERDICT_WORDS` /
  `EXPECTED_TRAIL_EMOJI` / `OUTSTANDING_VERDICT_WORDS` / the trail-line emoji
  alternation / `_TRAIL_DRIFT_FORBIDDEN` (hiding an artifact `framing-drift`
  behind ✅ is the dangerous direction). Promotion follows the new
  `SOFT_PROMOTE_VERDICT_WORDS` set (`flagged` + `framing-drift`): accepted in
  ⚠️ Low-confidence as well as 🚨/📋/💡 — ⚠️ is the default, promoted to 🚨
  when the drifted phrasing rides `social.*` frontmatter.
  v17→v18 adds the `outcome-annotation-shape` rule: the
  re-entrant outcome annotations — `🛡️ **Disputed by <author> on YYYY-MM-DD,
  model held.**` under a held finding and `concede: <reason>` on a ✅ Resolved
  bullet — are now machine-scraped by scrape-review-outcomes.py for the
  weekly outcome telemetry (issue #20078 §3.2), so a freelanced shape
  ("author disputed this", "conceding the point") silently drops out of the
  fixed/conceded/disputed counts. The rule fires only when a bucket paragraph
  *looks* like it carries one of these annotations but doesn't parse; the
  canonical regexes live here (DISPUTED_ANNOTATION_RE / CONCEDE_ANNOTATION_RE)
  and the scraper imports them, so there is exactly one definition.
  v15→v16 adds the `flagged` (🚩) detector verdict to
  `TRAIL_VERDICT_WORDS` / `EXPECTED_TRAIL_EMOJI` / `OUTSTANDING_VERDICT_WORDS` /
  `OUTSTANDING_TRAIL_EMOJIS` / the trail-line emoji alternation. `flagged` is
  the honest verdict for `route: "preflight"` detector findings (Hugo build,
  frontmatter collisions, readthrough coherence), which previously borrowed
  `contradicted`/`mismatch`; the compose-review synthesizers now emit `flagged`,
  and the fact-check claim metadata excludes `route: "preflight"` so detector
  findings no longer inflate the "X of Y claims verified" counts. v14→v15 makes `verified-claims-trail-faithful` surgically
  fixable. The rule's violation strings already carry everything a splice
  needs (wrong verdict word, right verdict word, right per-verdict emoji,
  L-anchor); validator-fix.py adds a class-specific Haiku prompt that
  replaces the `<emoji> <verdict>` pair after the trail-line's `→` and
  preserves the rest of the line verbatim. Combined with a refactor of
  validator-fix.py's main loop — non-surgical violations no longer gate the
  surgical pass; a partial fix returns exit 2, the caller keeps the
  better body, and the model retries with the residual fix-me — the
  surgical lane finally carries weight on mixed-violation reviews. Pre-v15
  this rule was tagged "non-surgical (the fixer can't honestly synthesize
  the right verdict)"; that was conservative — the artifact IS the
  source of truth, and restoring to it is exactly what the rule's hint
  already tells the model to do. v13→v14 fixes a silent-failure bug in
  `check_internal_link_existence`'s alias-grep fallback: the pattern
  `- /path` starts with `-`, so `git grep "- /path"` exited 129 with
  "unknown switch" and the function fell through to the violation branch
  for EVERY aliased link. Adding `-e` before the pattern makes git grep
  treat the next arg as the pattern instead of a switch, so aliased
  paths now resolve correctly. Combined with v11→v12's diff-text skip,
  the `internal-link-existence` rule should fire only on links that are
  (a) not echoed from the diff, (b) not resolvable to a content/ file,
  AND (c) not declared as an alias on any content/ page. v12→v13 makes
  `pass-3-unverifiable-evidence` surgically
  fixable. When `.verified-claims.json` is available the rule emits one
  violation per Pass 3 unverifiable verdict whose rendered trail line lacks
  the `WebSearch|search ran|searched|query` pointer; each violation carries
  the L-token anchor, a claim-text snippet, and the canonical pointer phrase
  (from the artifact's `source` if it names a search dispatch, else the
  composer's synthetic "WebSearch dispatched but verification did not
  converge"). validator-fix.py's Haiku lane splices the pointer back into
  the offending line. Coarse pre-v13 behavior is preserved as a fallback
  when the artifact is missing or trail lines can't be matched. v11→v12
  narrowed `internal-link-existence` to skip `/docs/…` and `/blog/…` links
  the review body merely *echoes* from the PR diff: a broken link inside
  the diff is a content finding the review surfaces (Hugo build / link-
  integrity catches genuine breakage), not a structural problem with the
  *review*, so the validator was double-charging the reviewer for it on
  shallow-checkout runs where the link target hadn't been fetched. The rule
  still catches genuinely-invented links the review writes that are nowhere
  in the diff. v10→v11 adds `no-placeholder-empty-form`: an explicit-
  empty-form line — `_No outstanding findings in this PR._`, `_No items resolved
  since the last review._`, etc. — must be reader-facing; a draft round where
  the reviewer left compose-review.py's *older* placeholder text verbatim
  (`_No pre-existing issues surfaced by the composer. Add any … per ci.md §3._`)
  leaks internal plumbing into the public pinned comment. Anchored on the
  `^_No ` opener so a finding about a PR that legitimately edits the docs-review
  skill never trips it. v9→v10 adds `no-todo-tokens`: a `<TODO: …>` (or bare
  `<TODO>`) placeholder token must not survive to the published body. The
  workflow's `compose-review.py` pre-step seeds the review body with `<TODO>`
  markers for the parts that are the reviewer's to fill (summary paragraph,
  confidence levels, fix prose, cross-sibling read count, review-history
  summary, Tier-2 editorial balance); the reviewer must replace every one
  before posting. NOT surgically fixable — the fixer can't synthesize a
  summary — so a survivor soft-floors loudly. `validate-pinned.py check`
  takes a `--skip-rule <id>` flag (repeatable) so the composer's self-check
  on its own still-`<TODO>`-laden draft can suppress just this rule; the
  publish path (the workflow's validate / splice / re-validate / upsert
  step chain) does NOT pass it.
  v8→v9 added `trail-canonical-verdict-word`: every 🔍 Verification trail
  line's verdict must be EXACTLY one of the six canonical words — `verified` /
  `matches` / `not-a-claim` / `unverifiable` / `contradicted` / `mismatch` —
  so a freelanced token (`source-mismatch`, `author-authored`,
  `source-title-match`) can't slip past the `verdict_word`-keyed faithfulness
  / per-verdict-emoji checks. Surgically fixable: the right word is derived
  from the rendered glyph. v7→v8 added the `.verified-claims.json` artifact
  gate: `verified-claims-trail-faithful` + `pass-3-evidence-faithful` rules,
  `pass-2-fetch-faithfulness` strengthened against the artifact, the trail
  records keyed on the per-verdict word — ✅ `verified` / 🤝 `matches` /
  ➖ `not-a-claim` / 🤷 `unverifiable` / ❌ `contradicted` / ⚔️ `mismatch` —
  with `trail-bucket-consistency` re-keyed accordingly.)
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import statistics
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path

# v21→v22: the v3 two-comment surface (author card + reviewer brief; see
# references/output-format.md §"The v3 surface"). `check` auto-detects the
# surface from the `<!-- CLAUDE_REVIEW_AUTHOR -->` marker (`--surface`
# overrides) and validates the author card (`--body-file`) together with the
# brief (`--brief-file`) under a v3 rule set: marker/HEAD-carrier structure,
# section order, REVIEW_STATE integrity, finding-line grammar + id
# uniqueness, header blocking count, evidence links, and
# `bucket-split-faithful` against the composer's `.review-evidence-base.json`.
# Trail/investigation-log/external-claim faithfulness rules do NOT run on v3
# bodies — the verification trail is machine-owned in the evidence object
# (scripts/review-v3/, validated by validate-evidence.py), so there is no
# rendered trail left for a model to corrupt. `count-buckets` gains v3
# counting: blocking = 🚨/❓ rows without a REVIEW_STATE disposition.
# v22→v23: persona-pass round on the v3 cards — `#### F<n> · Do this` detail
# blocks (`v3-detail-blocks`), the Waiting-on-the-author table on the brief,
# and the three-verb answer footer; later v3 rule refinements (rewritten rows
# need no detail block, `v3-blocking-count` follows REVIEW_STATE dispositions)
# ride the same version.
# v23→v24: `style-advisory-provenance`. The v3 advisory block opened to
# model-found nits (it is the author card's only non-blocking lane), so the
# `[style]` / `[nit]` tags now split by provenance and the rule holds each to
# its own — the same guarantee `style-blocker-provenance` gives one tier up.
# `style-render-mode` also reaches the v3 author card now; it had been scoped
# to a `⚠️ Low-confidence` section that surface doesn't have.
SCHEMA_VERSION = 24

DEFAULT_OUTPUT_JSON = "/tmp/validate-pinned.fix-me.json"
DEFAULT_OUTPUT_MARKDOWN = "/tmp/validate-pinned.fix-me.md"

# Mandatory H3 sections in the order they must appear in any review body.
# Mirror of `references/output-format.md` §"Mandatory sections render on every
# review" — keep these synchronized; the schema-version bump catches drift.
# (Referenced by section, not line number: the old "L81" pointer had already
# drifted by ~26 lines.)
#
# Deliberately PARTIAL: that section also lists `📋 Triaged verifier findings`,
# which is absent here on purpose. The composer always renders it, but Step D2
# (`strip-empty-triaged.py`) removes it post-edit when it is still empty, so a
# published body legitimately may not carry it. Requiring it here would fail
# every clean review.
MANDATORY_H3_SECTIONS = [
    "🔍 Verification trail",
    "🚨 Outstanding",
    "⚠️ Low-confidence",
    "📜 Review history",
]
# Conditional sections. Editorial balance is mandatory only on content/blog/**.
# Its conditional presence is checked via dedicated rules, not the order check.

# 8 mandatory investigation-log bullets, in order (output-format.md §Investigation log).
INVESTIGATION_LOG_BULLETS = [
    "Cross-sibling reads",
    "External claim verification",
    "Cited-claim spot-checks",
    "Frontmatter sweep",
    "Temporal-trigger sweep",
    "Code execution",
    "Code-examples checks",
    "Editorial-balance pass",
]

# Recognized investigation-log line shapes. Each bullet must match exactly one.
INVESTIGATION_STATE_PATTERNS = [
    re.compile(r"^\d+ of \d+\b"),                # "X of Y..."
    re.compile(r"^ran\b"),                        # "ran ..."
    re.compile(r"^not run\b"),                    # "not run (...)"
]

# Temporal-trigger word list (output-format.md / fact-check.md temporal sweep).
TEMPORAL_TRIGGERS = {
    "recently", "now supports", "now available", "new", "just launched",
    "latest", "introduced", "as of", "starting", "going forward",
}

# Schema v8: per-verdict emojis in the 🔍 Verification trail. The verdict
# *word* is the source of truth (it drives bucket placement); the emoji is a
# visual aid. EXPECTED_TRAIL_EMOJI maps each verdict word to the glyph the
# render contract (`docs-review:references:output-format`) requires.
# `flagged` (🚩) is the detector verdict — synthesized from deterministic
# pre-flight checks (Hugo build, frontmatter collisions, readthrough coherence),
# always paired with `route: "preflight"`. It is NOT a fact-check outcome; the
# specific detector lives in the record's `type`/`source`. See compose-review.py
# (same constant) — keep the two in sync.
TRAIL_VERDICT_WORDS = ("verified", "matches", "not-a-claim", "unverifiable", "contradicted", "mismatch", "flagged", "framing-drift")

# The advisory Vale sub-heading, current spelling first. The block was renamed
# "Style findings" -> "Style suggestions" on 2026-08-03; both are accepted so a
# re-entrant review merging a pre-rename body still validates. compose-review.py
# emits only the current spelling (its STYLE_HEADING) — keep these in sync.
STYLE_HEADINGS = ("#### Style suggestions", "#### Style findings")
# What a bucket finding looks like: a column-0 line starting with `**` (with an
# optional `- ` prefix). This is THE bullet-recognition rule for the pinned
# format, exported rather than kept local because every consumer needs the same
# answer to "is this line a new finding?" — extract_bucket_bullets and
# extract_finding_paragraphs below, scrape-review-outcomes.py's paragraph walk,
# and review-worklist.py's _bullet_blocks. Four private copies had already
# drifted into existence; one definition is the point. A struck-through
# finding (`- ~~**[L6]** …~~ (resolved in abc123)`) is still a finding: update.md
# tells the lane to strike X through when it moves to ✅ Resolved, and Opus 5.5
# does so literally.
FINDING_START_RE = re.compile(r"^(?:- )?(?:~~)?\*\*\S")
# v3 card furniture that closes the last finding section. Every walker that
# splits a section into FINDING_START_RE paragraphs stops here: since
# 2026-09-25 the evidence line is an unprefixed column-0 `**Full evidence:**`,
# which FINDING_START_RE matches, so without the stop it read as a finding
# under ✅ Resolved and swallowed the REVIEW_STATE block after it — a hold
# reason saying "conceding" then tripped outcome-annotation-shape and failed
# the update lane's publish. The 📎 form is the pre-change evidence line.
CARD_FURNITURE_PREFIXES = ("📎 ", "**Full evidence:**", "**Pre-existing issues in touched files:**",
                           "<!-- REVIEW_STATE")


def is_card_furniture(line: str) -> bool:
    return line.startswith(CARD_FURNITURE_PREFIXES)
EXPECTED_TRAIL_EMOJI = {
    "verified": "✅",
    "matches": "🤝",
    "not-a-claim": "➖",
    "unverifiable": "🤷",
    "contradicted": "❌",
    "mismatch": "⚔️",
    "flagged": "🚩",
    "framing-drift": "🌀",
}
# Inverse map — derive the canonical verdict word from its per-verdict glyph.
# Used by the `trail-canonical-verdict-word` rule (and validator-fix.py) to
# repair a freelanced verdict token (`source-mismatch`, `author-authored`, …).
CANONICAL_VERDICT_FOR_EMOJI = {v: k for k, v in EXPECTED_TRAIL_EMOJI.items()}
# Verdict words that must surface in an actionable bucket.
OUTSTANDING_VERDICT_WORDS = {"contradicted", "mismatch", "flagged", "framing-drift"}
# The subset of promoting verdicts whose severity the reviewer calibrates —
# accepted in ⚠️ Low-confidence as well as 🚨/📋/💡. `flagged` (detector
# finding: reader-impact call) and `framing-drift` (value-accurate framing
# drift: ⚠️ by default, promoted to 🚨 when the drifted phrasing rides
# `social.*` frontmatter or materially misleads). `contradicted`/`mismatch`
# remain strict-🚨.
SOFT_PROMOTE_VERDICT_WORDS = {"flagged", "framing-drift"}
# Legacy/fallback emojis still accepted on trail lines for one transition; the
# trail-bucket-consistency rule flags them with a "render the per-verdict emoji"
# nudge. Note: ✅ is *also* the canonical `verified` emoji — it only counts as
# legacy when paired with `matches` / `not-a-claim`.
LEGACY_TRAIL_EMOJIS = {"✅", "⚠️", "🚨"}
# Emojis that, on a trail line, mark the line as 🚨-bucket regardless of the
# verdict word (used as a fallback when the verdict word isn't one of the
# canonical TRAIL_VERDICT_WORDS).
OUTSTANDING_TRAIL_EMOJIS = {"🚨", "❌", "⚔️", "🚩", "🌀"}

# Schema v18: canonical shapes of the re-entrant outcome annotations
# (`docs-review:references:update` Case 1/2). scrape-review-outcomes.py keys
# the weekly fixed/conceded/disputed telemetry on these exact shapes and
# imports these constants — change them only together with that scraper and
# update.md. The *_HINT_RE forms are the loose triggers the
# `outcome-annotation-shape` rule uses to spot a paragraph that is trying to
# carry the annotation but won't parse.
# Capture groups (author, date) are for the scraper; this rule only searches.
DISPUTED_ANNOTATION_RE = re.compile(
    r"🛡️\s*\*\*Disputed by @?(\S+) on (\d{4}-\d{2}-\d{2}), model held\.\*\*"
)
DISPUTED_HINT_RE = re.compile(r"🛡|Disputed by\b", re.IGNORECASE)
CONCEDE_ANNOTATION_RE = re.compile(r"\bconcede[:d]", re.IGNORECASE)
CONCEDE_HINT_RE = re.compile(r"\bconce(?:de|des|ded|ding|ssion)\b", re.IGNORECASE)

# Dispatch-metadata format on the External claim verification line
# (output-format.md L122). Two segments are required, matched independently:
# the extraction-side specialists tail and the routed-verification tail.
# Schema v3: routed-metadata replaces the v2 PASS_METADATA_RE (pass-1/pass-2
# breakdown). When the source-class routing landed, claims began dispatching
# by `source_class` to one of three lanes -- inline, Pass 1, Pass 2.
# Schema v5: Pass 2 (URL fetch) is now subdivided from Pass 3 (search-then-
# fetch). Pass 3 segment is optional in the regex for backward compat with
# v4 captures (which carry no `, S Pass 3` segment); v5 captures render the
# four-lane form per `docs-review:references:output-format`.
DISPATCH_METADATA_RE = re.compile(
    r"\d+ specialists \([^)]+\); \d+ cross-specialist corroborations"
)
ROUTED_METADATA_RE = re.compile(
    r"routed: \d+ inline, \d+ Pass 1, \d+ Pass 2"
)
# Schema v4: when Pass 2 count F > 0, the routed-metadata segment carries an
# attribution parenthetical breaking F into verified / contradicted /
# unverifiable. Inline + Pass 1 verdicts are already aggregated in the leading
# `(N unverifiable, M contradicted)` parenthetical; Pass 2 is the lane where
# verdict drift across runs is observable, so per-lane attribution there is
# the load-bearing observability for cost-variance analysis. Schema v5
# extends the same attribution to Pass 3 via parallel ROUTED_PASS3_RE /
# PASS3_OUTCOME_RE patterns.
ROUTED_PASS2_RE = re.compile(
    r"routed: \d+ inline, \d+ Pass 1, (\d+) Pass 2"
)
PASS2_OUTCOME_RE = re.compile(
    r"\d+ Pass 2 \(verified (\d+), contradicted (\d+), unverifiable (\d+)\)"
)
ROUTED_INLINE_PASS1_RE = re.compile(
    r"routed: (\d+) inline, (\d+) Pass 1"
)
ROUTED_PASS3_RE = re.compile(
    r", (\d+) Pass 3\b"
)
PASS3_OUTCOME_RE = re.compile(
    r"\d+ Pass 3 \(verified (\d+), contradicted (\d+), unverifiable (\d+)\)"
)
LEADING_STATE_RE = re.compile(
    r"(\d+)\s+of\s+(\d+)\s+claims\s+verified\b"
)

# ---- v3 surface (schema v22) ------------------------------------------------
# The two-comment surface: the author card is the machine-read half (sole
# CLAUDE_REVIEW_HEAD carrier, REVIEW_STATE block), the brief is the reviewer
# half. Markers and the finding-line grammar are owned by compose-review.py
# and imported by path — one grammar, never a private copy.

V3_AUTHOR_MARKER = "<!-- CLAUDE_REVIEW_AUTHOR -->"
V3_BRIEF_MARKER = "<!-- CLAUDE_REVIEW_BRIEF -->"
V3_LEGACY_ALIAS_RE = re.compile(r"^<!-- CLAUDE_REVIEW 1/1 -->\s*$", re.MULTILINE)
V3_HEAD_MARKER_RE = re.compile(r"^<!-- CLAUDE_REVIEW_HEAD [0-9a-f]{7,40} -->\s*$", re.MULTILINE)
FOOTER_SENTINEL = "<!-- CLAUDE_REVIEW_FOOTER -->"
V3_EVIDENCE_TOKEN = "%%EVIDENCE_URL%%"
# Author header: `## Author action guide vN — N item(s) block(s) merge` or
# the zero form `## Author action guide vN — nothing blocks merge`. vN is the
# display revision (history length); timestamps live in the <sub> footer line.
V3_AUTHOR_HEADER_RE = re.compile(
    r"^## Author action guide v\d+ — (?:(\d+) items? blocks? merge|nothing blocks merge)", re.MULTILINE
)
# H3 headings, in required order, per references/output-format.md §v3.
V3_AUTHOR_SECTIONS = ["🚨 Fix or disagree", "❓ Questions for you", "✅ Resolved since last review"]
# Sections that may be absent: the composer omits ✅ Resolved while it is
# empty (persona pass 2026-09-01 — an empty "since last review" section on a
# v1 card made readers hunt for a review that never existed); apply-update.py
# inserts it on the first resolve.
V3_OPTIONAL_SECTIONS = {"✅ Resolved since last review"}
V3_AUTHOR_DROPPABLE_PAIR = ("🚨 Fix or disagree", "❓ Questions for you")
V3_BRIEF_SECTIONS = ["⚠️ Check these before approving", "✅ What you can rubber-stamp"]
# The in-place rewrite labels build-evidence.py files off the cards — a bullet
# whose body starts with one of these is dispositioned, not deleted.
V3_REWRITE_LABELS = ("**Spurious:**", "**Mis-sourced:**", "**Pre-existing:**")
# Same shape build-evidence.py's _SPURIOUS_RE accepts: the label may follow the
# italic claim quote the composer rendered ("*…* — **Spurious:** …").
_V3_REWRITTEN_RE = re.compile(
    r"^(?:\*[\"']?.{0,160}?[\"']?\*\s+—\s+)?\*\*(Spurious|Mis-sourced|Pre-existing):\*\*")
V3_BUCKET_RANK = {"reviewer-check": 0, "author-answer": 1, "outstanding": 2}

_v3_modules: dict[str, object] = {}


def _v3_import(name: str, path: Path):
    """Import a sibling module by path, cached. compose-review.py invokes this
    validator only via subprocess, so the path import cannot recurse."""
    if name not in _v3_modules:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules.setdefault(name, mod)
        spec.loader.exec_module(mod)
        _v3_modules[name] = mod
    return _v3_modules[name]


def _compose_mod():
    return _v3_import("vp_compose_review", Path(__file__).resolve().parent / "compose-review.py")


def _review_state_mod():
    root = Path(__file__).resolve().parents[4]
    return _v3_import("vp_review_state", root / "scripts" / "review-v3" / "review_state.py")


def v3_finding_rows(body: str, heading_substring: str) -> list[tuple[int, str, dict | None]]:
    """(1-indexed line, raw line, parse_finding_line result) for every finding
    candidate in the named section: `|` table rows (header/separator furniture
    excluded), plus `- ` bullets — which can never parse as rows any more, so
    they surface as None for the grammar rule to judge (a bullet that LOOKS
    like a finding is a grammar break; a plain prose bullet is advisory and
    tolerated in ⚠️ only)."""
    span = find_section(body, heading_substring)
    if span is None:
        return []
    compose = _compose_mod()
    start, end = span
    rows: list[tuple[int, str, dict | None]] = []
    for i, line in enumerate(body.splitlines()[start:end], start=start + 1):
        if line.startswith("#### "):
            break  # the Style suggestions H4 ends the finding rows
        if line.startswith("|"):
            if compose.is_table_furniture(line):
                continue
            rows.append((i, line, compose.parse_finding_line(line)))
        elif line.startswith("- "):
            rows.append((i, line, None))
    return rows


@dataclass
class Violation:
    rule_id: str
    line_ref: str  # e.g., "L42-L58", "table", "<section>"
    expected: str
    actual: str
    hint: str

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "line_ref": self.line_ref,
            "expected": self.expected,
            "actual": self.actual,
            "hint": self.hint,
        }


@dataclass
class Context:
    body: str
    body_lines: list[str]
    pr: int | None
    repo: str | None
    diff_files: list[str]
    diff_files_added: set[str]
    diff_text: str
    repo_root: Path
    is_blog: bool
    # Schema v5: workflow pre-step `extract-urls-and-fetch.py` writes the
    # fetched URLs here. None means the file wasn't present (e.g., local
    # invocation with no PR diff context); empty list means the workflow
    # ran but the diff had no external URLs in content/(docs|blog|what-is|tutorials)/**/*.md.
    fetched_urls: list[dict] | None = None
    # Schema v5: workflow pre-step `editorial-balance-detect.py` writes
    # Tier 1 stats here (trigger, sections, mean/median/std, outliers).
    # None means the file wasn't present; otherwise a dict with keys
    # `trigger`, `files`. Used by `editorial-balance-counts-faithful`.
    editorial_balance: dict | None = None
    # Schema v7: the merged claim-extraction artifact `.candidate-claims.json`
    # (regex floor ∪ two Sonnet passes). None means the file wasn't present
    # (local mode or workflow didn't run the pre-step); otherwise the parsed
    # `claims` list (possibly empty — the pre-step ran but found nothing).
    # Used by `candidate-claims-coverage` and by the 0-claim relaxation in
    # `trail-bucket-consistency`.
    candidate_claims: list[dict] | None = None
    # Schema v21: the `stances` list from `.candidate-claims.json` (merge-claims
    # schema v2) — positioning/comparison records the verifier never sees.
    # None when the artifact is absent or pre-dates the split; otherwise the
    # parsed list (possibly empty). Used by `editorial-stances-coverage`.
    candidate_stances: list[dict] | None = None
    # Schema v8: the verification artifact `.verified-claims.json` written by
    # the `verify-claims.py` pre-step (`{verdicts: [...], errors: [...],
    # meta: {...}}`). None means the file wasn't present (local mode or the
    # workflow didn't run / crashed the pre-step); otherwise the parsed
    # `verdicts` list (possibly empty). Used by `verified-claims-trail-faithful`,
    # `pass-2-fetch-faithfulness` (strengthened), and `pass-3-evidence-faithful`.
    verified_claims: list[dict] | None = None
    # Schema v22: which surface this body speaks. "v2" = the single pinned
    # monolith; "v3" = the author card (in `body`) + reviewer brief (in
    # `brief`). v3-only fields stay None on v2.
    surface: str = "v2"
    brief: str | None = None
    # `.review-evidence-base.json` from compose_v3 — bucket-split-faithful
    # compares the drafts against it. None = not provided (rule skips).
    evidence_base: dict | None = None
    # Schema v20: `.vale-findings.json` from the `vale-findings-filter.py`
    # pre-step. None means the file wasn't present. Used by
    # `style-blocker-provenance` to prove every `[style-blocker]` bullet in 🚨
    # actually came from Vale's blocker tier rather than being authored by the
    # reviewer -- that marker exempts a bullet from trail-matching, so without
    # this check it is a forgeable bypass.
    vale_findings: list[dict] | None = None


# ---- Body parsing helpers --------------------------------------------------


def find_section(body: str, heading_substring: str) -> tuple[int, int] | None:
    """Return (start_line, end_line) of the H3 section whose heading contains `heading_substring`.

    end_line is exclusive (the line of the next H3 or end-of-body).
    Returns None if not found.
    """
    lines = body.splitlines()
    start = None
    for i, line in enumerate(lines):
        if line.startswith("### ") and heading_substring in line:
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        # The footer sentinel hard-terminates every section: footer prose is
        # not section content (v3's footer mentions concessions, which
        # otherwise trips outcome-annotation-shape on the last section).
        if lines[j].startswith("### ") or lines[j].strip() == FOOTER_SENTINEL:
            end = j
            break
    return (start, end)


def extract_bucket_bullets(body: str, heading_substring: str) -> list[str]:
    """Return the lines that look like top-level bucket findings in a given H3 section.

    A bucket finding is a column-0 line that starts with `**` (any of: spec
    `- **[L<a>-<b>]**`, legacy `- **content/foo.md L40-50**`, numbered
    `**1. L40 ...`, or bare-bold `**L40 ...`). The trail-record prefix mandate
    is enforced separately by check_trail_bucket_consistency; this function
    counts every top-level finding paragraph so the count-table check stays
    accurate across format variants.

    Sub-bullets (indented) and continuation paragraphs (no leading `**`) are
    not counted. Style-finding bullets (`- **line N:**`) ARE returned here —
    callers that must exclude them from a count (the ⚠️ cell excludes advisory
    style findings per `references/output-format.md`) filter on that prefix.
    Blocker-tier style bullets (`[style-blocker]`, rendered in 🚨 with a
    standard `**[L<n>]**` anchor) count like any other finding.
    """
    span = find_section(body, heading_substring)
    if span is None:
        return []
    start, end = span
    bullets = []
    for line in body.splitlines()[start:end]:
        if is_card_furniture(line):
            break
        if FINDING_START_RE.match(line):
            bullets.append(line)
    return bullets


def section_text(body: str, heading_substring: str) -> str:
    """Return the full text of an H3 section (excluding heading)."""
    span = find_section(body, heading_substring)
    if span is None:
        return ""
    start, end = span
    return "\n".join(body.splitlines()[start + 1:end])


def extract_count_table_row(body: str) -> dict[str, int] | None:
    """Parse the `| **N** | **N** | **N** | **N** |` row.

    Returns {outstanding, low_confidence, pre_existing, resolved} or None.
    """
    # The row sits between the header (with 🚨 / ⚠️ / 💡 / ✅) and the next blank
    # line. We find the header line, then the data row two lines down (after
    # the separator).
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if "🚨 Outstanding" in line and "⚠️ Low-confidence" in line and "|" in line:
            # Data row is i+2 (i is header, i+1 is separator)
            if i + 2 < len(lines):
                row = lines[i + 2]
                cells = [c.strip().strip("*") for c in row.split("|") if c.strip()]
                if len(cells) >= 4:
                    try:
                        return {
                            "outstanding": int(cells[0]),
                            "low_confidence": int(cells[1]),
                            "pre_existing": int(cells[2]),
                            "resolved": int(cells[3]),
                        }
                    except ValueError:
                        return None
    return None


_TRAIL_EMOJI_ALT = r"✅|🤝|➖|🤷|❌|⚔️|🚩|🌀|⚠️|🚨"
_TRAIL_LINE_RE = re.compile(rf"L(\d+(?:-\d+)?)\b.*?→\s*({_TRAIL_EMOJI_ALT})\s+(\S[^\n]*)")


def extract_trail_records(body: str) -> list[dict]:
    """Pull line-anchored verdicts out of 🔍 Verification trail.

    Returns list of {line_ref, line_refs, verdict_emoji, verdict_word,
    verdict_text, raw} dicts. line_ref is the *first* L<n>/L<a>-<b> anchor on
    the line; line_refs is *all* of them (collapsed frontmatter-sweep entries
    cite several locations on one line — e.g. `- L12 "..." (also L88, L91) →
    🤝 matches`). verdict_emoji is the rendered glyph; verdict_word is the
    canonical verdict (`verified` / `matches` / `not-a-claim` / `unverifiable`
    / `contradicted` / `mismatch`), parsed from the first token after the
    emoji, or None when it isn't one of those.

    Schema v8: the verdict *word* is the source of truth for bucket placement;
    the emoji is a visual aid. Legacy ✅/⚠️/🚨 forms still parse — the
    `trail-bucket-consistency` rule flags them with a "render the per-verdict
    emoji" nudge during the transition.
    """
    span = find_section(body, "🔍 Verification trail")
    if span is None:
        return []
    start, end = span
    records = []
    for raw in body.splitlines()[start:end]:
        m = _TRAIL_LINE_RE.search(raw)
        if not m:
            continue
        verdict_text = m.group(3)
        toks = verdict_text.split()
        first_token = toks[0].strip(":.,;)") if toks else ""
        verdict_word = first_token if first_token in TRAIL_VERDICT_WORDS else None
        # Pull every L<a>[-<b>] token on the line — the verdict applies to all
        # of them (frontmatter-sweep collapse).
        all_refs = re.findall(r"L\d+(?:-\d+)?", raw)
        records.append({
            "line_ref": f"L{m.group(1)}",
            "line_refs": all_refs or [f"L{m.group(1)}"],
            "verdict_emoji": m.group(2),
            "verdict_word": verdict_word,
            "verdict_text": verdict_text,
            "raw": raw,
        })
    return records


def extract_bullet_prefix(line: str) -> str | None:
    """Return the `[L<a>-<b>]` or `[L<n>]` prefix of a bucket bullet, if any."""
    m = re.match(r"^\s*-\s+\*\*\[(L\d+(?:-\d+)?)\]\*\*", line)
    return m.group(1) if m else None


# ---- Check functions -------------------------------------------------------


def check_count_table_matches_bullets(ctx: Context) -> list[Violation]:
    counts = extract_count_table_row(ctx.body)
    if counts is None:
        return [Violation(
            rule_id="count-table-present",
            line_ref="<bucket count table>",
            expected="A `| **N** | **N** | **N** | **N** |` row under the 🚨/⚠️/💡/✅ header",
            actual="missing or unparseable",
            hint="Render the bucket count table as 4 bold integers in a markdown table row, in order Outstanding/Low-confidence/Pre-existing/Resolved.",
        )]

    actual_outstanding = len(extract_bucket_bullets(ctx.body, "🚨 Outstanding"))
    # Advisory style findings (`- **line N:**` bullets under #### Style
    # findings) are excluded from the ⚠️ count — they're collapsed, uncounted
    # nags kept for rule tuning. Blocker-tier style findings live in 🚨 with a
    # `**[L<n>]**` anchor and are counted there by the line above.
    actual_low = len([
        b for b in extract_bucket_bullets(ctx.body, "⚠️ Low-confidence")
        if not b.lstrip().startswith("- **line ")
    ])
    actual_pre = len(extract_bucket_bullets(ctx.body, "💡 Pre-existing"))
    actual_resolved = len(extract_bucket_bullets(ctx.body, "✅ Resolved"))

    violations = []
    for label, table_val, actual_val in [
        ("outstanding", counts["outstanding"], actual_outstanding),
        ("low_confidence", counts["low_confidence"], actual_low),
        ("pre_existing", counts["pre_existing"], actual_pre),
        ("resolved", counts["resolved"], actual_resolved),
    ]:
        if table_val != actual_val:
            violations.append(Violation(
                rule_id="count-table-matches-bullets",
                line_ref=f"<bucket count table — {label}>",
                expected=f"{label} count = {actual_val} (number of bullets in the section)",
                actual=f"table shows {table_val}",
                hint=f"Recount the bullets in the {label} section (advisory style suggestions under #### Style suggestions are NOT counted in ⚠️; [style-blocker] bullets ARE counted in 🚨) and update the table cell.",
            ))
    return violations


def check_investigation_log_bullets(ctx: Context) -> list[Violation]:
    """8 mandatory bullets present, in order, each in a recognized format."""
    # Find the Investigation log <details> block.
    body_lines = ctx.body.splitlines()
    log_start = None
    log_end = None
    for i, line in enumerate(body_lines):
        if "<summary>Investigation log</summary>" in line:
            log_start = i + 1
        elif log_start is not None and line.strip() == "</details>":
            log_end = i
            break
    if log_start is None or log_end is None:
        return [Violation(
            rule_id="investigation-log-block-present",
            line_ref="<investigation log>",
            expected="A `<details><summary>Investigation log</summary>...</details>` block",
            actual="missing",
            hint="Render the Investigation log as a collapsed <details> block under the Review confidence table.",
        )]

    log_lines = body_lines[log_start:log_end]

    # Each bullet should appear in order. Track positions.
    found_positions: dict[str, int] = {}
    line_states: dict[str, str] = {}
    for i, raw in enumerate(log_lines):
        stripped = raw.lstrip()
        if not stripped.startswith("- **"):
            continue
        for bullet_name in INVESTIGATION_LOG_BULLETS:
            if f"- **{bullet_name}" in stripped:
                found_positions[bullet_name] = i
                # Pull the state portion (after "**: " or "** — ").
                m = re.match(r"^\s*-\s+\*\*[^*]+\*\*[:\s—\-]+(.+?)\s*$", raw)
                line_states[bullet_name] = m.group(1) if m else ""
                break

    violations: list[Violation] = []
    # Missing bullets.
    for name in INVESTIGATION_LOG_BULLETS:
        if name not in found_positions:
            violations.append(Violation(
                rule_id="investigation-log-bullets-present",
                line_ref="<investigation log>",
                expected=f"a bullet starting with `- **{name}**`",
                actual="missing",
                hint=f"Add the `- **{name}**` bullet with one of the recognized states (`X of Y`, `ran ...`, or `not run (...)`).",
            ))

    # Order check.
    expected_order = [n for n in INVESTIGATION_LOG_BULLETS if n in found_positions]
    actual_order = sorted(found_positions, key=lambda n: found_positions[n])
    if expected_order != actual_order:
        violations.append(Violation(
            rule_id="investigation-log-bullets-order",
            line_ref="<investigation log>",
            expected=" → ".join(INVESTIGATION_LOG_BULLETS),
            actual=" → ".join(actual_order),
            hint="Re-order the investigation-log bullets to match the spec (Cross-sibling reads → External claim verification → Cited-claim spot-checks → Frontmatter sweep → Temporal-trigger sweep → Code execution → Code-examples checks → Editorial-balance pass).",
        ))

    # State-format check.
    for name, state in line_states.items():
        if not any(p.match(state) for p in INVESTIGATION_STATE_PATTERNS):
            violations.append(Violation(
                rule_id="investigation-log-bullet-state",
                line_ref=f"<investigation log: {name}>",
                expected="state begins with `X of Y`, `ran`, or `not run`",
                actual=state[:80],
                hint=f"Rewrite the `{name}` bullet's state as one of `X of Y ...`, `ran ...`, or `not run (<reason>)`.",
            ))
    return violations


def check_cross_sibling_math(ctx: Context) -> list[Violation]:
    """Cross-sibling reads line: `X of Y siblings (a, b, ...; skipped d, e)`.

    count(named-read) == X; count(read) + count(skipped) == Y. Only runs when
    the parenthetical contains a `;` separator (the explicit `read; skipped`
    form). Free-form parentheticals like "(5 SAML guides, 3 SCIM guides)" are
    group labels, not enumerated reads — skip the math check there.
    """
    for line in ctx.body_lines:
        if "Cross-sibling reads" not in line:
            continue
        m = re.search(
            r"(\d+) of (\d+) siblings\s*\(([^;)]+);\s*skipped\s+([^)]*)\)",
            line,
        )
        if not m:
            return []  # no `;skipped` form — not subject to math check

        x, y = int(m.group(1)), int(m.group(2))
        read_list = [s.strip() for s in m.group(3).split(",") if s.strip()]
        skipped_list = [s.strip() for s in m.group(4).split(",") if s.strip()]

        violations: list[Violation] = []
        if len(read_list) != x:
            violations.append(Violation(
                rule_id="cross-sibling-read-count",
                line_ref="<investigation log: Cross-sibling reads>",
                expected=f"X={x} matches the number of named-read siblings ({len(read_list)})",
                actual=f"X={x} but parenthetical names {len(read_list)} read siblings: {read_list}",
                hint=f"Either change the leading X to {len(read_list)} or list all {x} siblings actually read.",
            ))
        if len(read_list) + len(skipped_list) != y:
            violations.append(Violation(
                rule_id="cross-sibling-total-count",
                line_ref="<investigation log: Cross-sibling reads>",
                expected=f"Y={y} matches read + skipped ({len(read_list) + len(skipped_list)})",
                actual=f"Y={y} but read={len(read_list)}, skipped={len(skipped_list)}",
                hint=f"Either change Y to {len(read_list) + len(skipped_list)} or list all skipped siblings explicitly.",
            ))
        return violations
    return []


def check_style_render_mode(ctx: Context) -> list[Violation]:
    """Style suggestions render EXPANDED — never hidden behind a <details>.

    Inverted on 2026-08-03. They were collapsed while they still counted
    toward ⚠️; once the count excluded them, the disclosure only cost a click
    and hid the ✏️ marks that point at one-click suggestions.
    """
    span = find_section(ctx.body, "⚠️ Low-confidence")
    if span is None:
        # v3: the block sits on the author card, which has no ⚠️ host section
        # (that one is the brief's `⚠️ Check these`). Scoping the scan to a
        # section the card doesn't have made this rule a silent no-op on the
        # whole v3 surface, while the rules table advertised it as running
        # there. v2 always has the H3, so the fallback only fires on v3.
        section_lines = ctx.body_lines
    else:
        start, end = span
        section_lines = ctx.body_lines[start:end]

    style_idx = None
    for i, line in enumerate(section_lines):
        if line.strip() in STYLE_HEADINGS:
            style_idx = i
            break
    if style_idx is None:
        return []  # no style suggestions — render-mode N/A

    # Bound the block at the next heading or card furniture. On v2 the ⚠️
    # section ends right after it anyway; on v3 the scan runs over the whole
    # card, and without a bound a `<details>` in anything rendered below the
    # block (a Resolved list, say) would be reported as a collapsed style block.
    # `##### <path>` groups stay inside: "##### x" doesn't start with "#### ".
    end = next((j for j in range(style_idx + 1, len(section_lines))
                if section_lines[j].startswith(("## ", "### ", "#### ", "📎 ", "**Full evidence:**", "<!-- "))),
               len(section_lines))
    style_lines = section_lines[style_idx:end]
    bullet_count = sum(1 for ln in style_lines if ln.lstrip().startswith("- **line "))
    if bullet_count and any("<details>" in ln for ln in style_lines):
        return [Violation(
            rule_id="style-render-mode",
            line_ref="<#### Style suggestions>",
            expected=f"expanded (no <details>); bullets={bullet_count}",
            actual="collapsed inside a <details> block",
            hint=("Render style suggestions expanded, grouped under an `##### <path>` H5 heading "
                  "per file. They are uncounted, so they cost no review burden, and collapsing "
                  "them hides the ✏️ marks that flag one-click suggestions."),
        )]
    return []


def check_style_advisory_provenance(ctx: Context) -> list[Violation]:
    """Every `[style]` bullet on a composed v3 draft traces to an advisory entry
    in `.vale-findings.json`; `[nit]` is the tag for one the review found itself.

    The v3 advisory block is the author card's only non-blocking lane, so it is
    open to model-found nits — a typo, a stray space, the mechanical slips
    Vale's rules don't carry (before this, PR #21787 parked one on the
    *reviewer's* card, which is addressed to someone who can't fix it). Opening
    it recreates the bypass `style-blocker-provenance` exists to close one tier
    up: an unverified finding rendered as `[style]` reads as linter output, and
    the block is quoted out of context often enough for that to matter.

    So the tags split by provenance. `[nit]` is v3-only, checked everywhere.
    `[style]` is checked only where the block was built from THIS artifact: the
    composed v3 draft, which is the only body validated with an evidence base.
    The v3 refresh lane passes the prior card's block through verbatim while
    regenerating `.vale-findings.json` for the new head — so once an author
    fixes a flagged line (the thing the block asks them to do), the carried
    bullet no longer matches, and checking it there would fail the refresh for
    exactly the behavior we want. v2 is left alone: its block was never
    opened, so there is no new laundering channel on it to guard.
    """
    violations: list[Violation] = []
    bullets = _compose_mod().walk_style_bullets(ctx.body)
    nit_tag = _compose_mod().NIT_TAG
    if ctx.surface != "v3":
        for b in bullets:
            if b["tag"] == nit_tag:
                violations.append(Violation(
                    rule_id="style-advisory-provenance",
                    line_ref=f"<style L{b['line']}>",
                    expected="[nit] bullets are a v3 author-card lane",
                    actual=f"[nit] bullet on the {ctx.surface} surface",
                    hint=("The v2 monolith is read by the author and the reviewer both, so its "
                          "⚠️ Low-confidence section already reaches the author. Render this as "
                          "an ordinary ⚠️ bullet."),
                ))
        return violations
    if ctx.vale_findings is None or ctx.evidence_base is None:
        return []  # not a composed draft, or no artifact — nothing to trace against
    advisory: set[tuple[str, int]] = {
        (str(f.get("file") or ""), int(f.get("line") or 0))
        for f in ctx.vale_findings
        if not f.get("blocker")
    }
    for b in bullets:
        if b["tag"] == nit_tag or (b["file"], b["line"]) in advisory:
            continue
        violations.append(Violation(
            rule_id="style-advisory-provenance",
            line_ref=f"<style {b['file'] or '?'}:{b['line']}>",
            expected="every [style] bullet matches an advisory entry in .vale-findings.json",
            actual=f"no advisory finding at {b['file'] or '?'}:{b['line']}",
            hint=("`[style]` means Vale's advisory tier produced this finding. If you found it "
                  "yourself, tag it `[nit]` instead — same block, same non-blocking treatment, "
                  "honest provenance: `- **line N:** [nit] _category_ — <what and the fix>`."),
        ))
    return violations


def check_style_blocker_provenance(ctx: Context) -> list[Violation]:
    """Every `[style-blocker]` bullet must trace to a blocker entry in `.vale-findings.json`.

    The marker exempts a 🚨 bullet from trail-matching (Vale findings aren't
    claims and have no trail record). That makes it a bypass the reviewer could
    self-apply to route any finding into 🚨 without a verification trail --
    observed on 2026-08-03, when a run authored a `[style-blocker] _misspelling_`
    bullet for a typo Vale never reported (`misspelling` isn't even an emittable
    category). The finding was real, but the provenance was not, so the
    exemption fired on an unverified bullet.

    Real reviewer-discovered findings belong in 🚨 as ordinary `**[L…]**`
    bullets with a trail record. This rule keeps the marker meaning exactly
    "the composer put this here from Vale's blocker tier."
    """
    if ctx.vale_findings is None:
        return []  # pre-step didn't run — absence isn't evidence
    allowed: set[tuple[str, int]] = {
        (str(f.get("file") or ""), int(f.get("line") or 0))
        for f in ctx.vale_findings
        if f.get("blocker")
    }
    # v2 renders the blocker in `🚨 Outstanding` as a `**[L…]**` bullet; v3
    # renders it in the author card's `🚨 Fix or disagree` as a finding
    # line (`- [ ] **Fn** **[L…]** …`). Same provenance requirement either way.
    if ctx.surface == "v3":
        candidates = [row_line for _, row_line, _ in v3_finding_rows(ctx.body, "🚨 Fix or disagree")]
    else:
        candidates = extract_bucket_bullets(ctx.body, "🚨 Outstanding")
    violations: list[Violation] = []
    for bullet in candidates:
        if "[style-blocker]" not in bullet:
            continue
        prefix = extract_bullet_prefix(bullet)  # "L797" / "L12-L20"
        if prefix is None and ctx.surface == "v3":
            parsed = _compose_mod().parse_finding_line(bullet)
            prefix = (parsed or {}).get("ref") or None
        m = re.match(r"^L(\d+)", prefix or "")
        line_no = int(m.group(1)) if m else None
        fm = re.search(r"`([^`]+\.\w+)`", bullet)
        fname = fm.group(1) if fm else ""
        if line_no is not None and (fname, line_no) in allowed:
            continue
        violations.append(Violation(
            rule_id="style-blocker-provenance",
            line_ref=f"<🚨 {prefix or '?'}>",
            expected="every [style-blocker] bullet matches a blocker entry in .vale-findings.json",
            actual=f"no blocker finding at {fname or '?'}:{line_no if line_no is not None else '?'}",
            hint=("The `[style-blocker]` marker is composer-only — it means Vale's blocker tier "
                  "produced this finding, and it exempts the bullet from trail-matching. Do not "
                  "author one. If you found this issue yourself and it belongs in 🚨, render it "
                  "as a normal `**[L…]**` bullet with a matching 🔍 Verification trail record."),
        ))
    return violations


def check_mandatory_h3_order(ctx: Context) -> list[Violation]:
    """Mandatory H3 sections present, in order. Editorial balance is conditional on blog."""
    expected = list(MANDATORY_H3_SECTIONS)
    if ctx.is_blog:
        # 📊 Editorial balance sits between Verification trail and 🚨 Outstanding.
        idx = expected.index("🚨 Outstanding")
        expected.insert(idx, "📊 Editorial balance")

    actual_h3s = [
        line[4:].strip()
        for line in ctx.body_lines
        if line.startswith("### ")
    ]

    violations: list[Violation] = []
    # Presence + order: walk expected, advance through actual, fail on missing.
    cursor = 0
    for need in expected:
        found = False
        while cursor < len(actual_h3s):
            if need in actual_h3s[cursor]:
                cursor += 1
                found = True
                break
            cursor += 1
        if not found:
            violations.append(Violation(
                rule_id="mandatory-h3-order",
                line_ref=f"<### {need}>",
                expected=f"`### {need}` present after the previously-rendered mandatory section",
                actual="missing or out-of-order",
                hint=f"Render `### {need}` in the spec order. Use the explicit-empty form if the section has no content (per output-format.md §Verification trail empty form, etc.).",
            ))
            cursor = 0  # restart so we still check later sections

    return violations


def _external_claim_line(ctx: Context) -> str | None:
    """Find the External claim verification investigation-log line, or None if not applicable.

    Returns None when the bullet is absent, `not run`, malformed (no canonical
    `X of Y claims verified` state — `external-claim-state-format` carries that
    violation), or `0 of 0` (no claims extracted — dispatch metadata not applicable).
    Strict word-boundary on `claims\\b` to reject near-canonical drift like
    "N of M verifiable claims verified".
    """
    for line in ctx.body_lines:
        stripped = line.lstrip()
        if not stripped.startswith("- **External claim verification"):
            continue
        if "not run" in line:
            return None
        m = re.search(r"\d+\s+of\s+(\d+)\s+claims\s+verified\b", line)
        if not m:
            return None
        if int(m.group(1)) == 0:
            return None
        return line
    return None


def check_external_claim_state_format(ctx: Context) -> list[Violation]:
    """External claim verification bullet uses the canonical 'X of Y claims verified' state form.

    The dispatch-metadata and pass-metadata checks can only attach to a canonically
    shaped line; if the state form drifts (e.g., model writes 'ran (N claims, ...)'
    or 'N of M verifiable claims verified'), they silently no-op. This check is the
    fail-loud gate that surfaces the drift before the silent-skip.
    """
    for line in ctx.body_lines:
        stripped = line.lstrip()
        if not stripped.startswith("- **External claim verification"):
            continue
        if "not run" in line:
            return []
        if re.search(r"\d+\s+of\s+\d+\s+claims\s+verified\b", line):
            return []
        return [Violation(
            rule_id="external-claim-state-format",
            line_ref="<investigation log: External claim verification>",
            expected="line uses canonical `X of Y claims verified (N unverifiable, M contradicted)` state form",
            actual=line.strip()[:160],
            hint="Render the bullet as `X of Y claims verified (N unverifiable, M contradicted) · 4 specialists (...); K cross-specialist corroborations · routed: I inline, P Pass 1, F Pass 2 (verified V, contradicted C, unverifiable U), S Pass 3 (verified V, contradicted C, unverifiable U).` or as `not run (<reason>)`. Compaction (e.g., `single-pass`, `ran (N claims, ...)`, `N of M verifiable claims verified`) is not permitted.",
        )]
    return []


def check_external_claim_dispatch_metadata(ctx: Context) -> list[Violation]:
    """Investigation-log External claim verification line includes the extraction-specialists tail.

    Required segment: `N specialists (numerical, cross-reference, capability, framing); K cross-specialist corroborations`.
    """
    line = _external_claim_line(ctx)
    if line is None or DISPATCH_METADATA_RE.search(line):
        return []
    return [Violation(
        rule_id="external-claim-dispatch-metadata",
        line_ref="<investigation log: External claim verification>",
        expected="line includes `N specialists (numerical, cross-reference, capability, framing); K cross-specialist corroborations`",
        actual=line.strip()[:160],
        hint="Append the extraction dispatch metadata to the External claim verification bullet: e.g., `· 4 specialists (numerical, cross-reference, capability, framing); 2 cross-specialist corroborations`.",
    )]


def check_external_claim_routed_metadata(ctx: Context) -> list[Violation]:
    """Investigation-log External claim verification line includes the routed-verification tail.

    Required segment: `routed: I inline, P Pass 1, F Pass 2`. Counts how many claims
    took each verification lane (inline / Pass 1 / Pass 2 fan-out); I + P + F must
    equal Y from the leading `X of Y claims verified` -- but that sum check belongs
    to a separate rule, not this regex.
    """
    line = _external_claim_line(ctx)
    if line is None or ROUTED_METADATA_RE.search(line):
        return []
    return [Violation(
        rule_id="external-claim-routed-metadata",
        line_ref="<investigation log: External claim verification>",
        expected="line includes `routed: I inline, P Pass 1, F Pass 2`",
        actual=line.strip()[:160],
        hint="Append the routed-verification metadata to the External claim verification bullet: e.g., `· routed: 5 inline, 1 Pass 1, 4 Pass 2`. Counts must sum to Y (the total claims extracted).",
    )]


def check_external_claim_pass2_outcome(ctx: Context) -> list[Violation]:
    """Investigation-log Pass 2 segment carries V/C/U attribution when F > 0.

    Schema v4. When the Pass 2 lane has any traffic (F > 0), the routed-metadata
    segment must include `(verified V, contradicted C, unverifiable U)` immediately
    after `Pass 2`, and V + C + U must equal F. When F = 0, the parenthetical is
    omitted -- nothing to attribute.

    Why: Pass 2 is the lane where verdict drift across runs is observable
    (web sources change, retries flake). Inline + Pass 1 outcomes are visible
    in the leading `(N unverifiable, M contradicted)` parenthetical at the
    aggregate level. Per-lane attribution at Pass 2 is what closes the
    observability gap for cost-variance analysis.
    """
    line = _external_claim_line(ctx)
    if line is None:
        return []
    m = ROUTED_PASS2_RE.search(line)
    if not m:
        # Routed metadata isn't present at all; the routed-metadata check
        # already flags that. Don't double-flag here.
        return []
    pass2_count = int(m.group(1))
    if pass2_count == 0:
        # No Pass 2 traffic; V/C/U parenthetical is omitted by design. Reject
        # if the model added one anyway (an empty parenthetical is noise).
        if PASS2_OUTCOME_RE.search(line):
            return [Violation(
                rule_id="external-claim-pass2-outcome",
                line_ref="<investigation log: External claim verification>",
                expected="omit `(verified V, contradicted C, unverifiable U)` when Pass 2 count is 0",
                actual=line.strip()[:200],
                hint="Drop the V/C/U parenthetical from `0 Pass 2`. The breakdown only appears when at least one claim routed to Pass 2.",
            )]
        return []

    outcome_match = PASS2_OUTCOME_RE.search(line)
    if not outcome_match:
        return [Violation(
            rule_id="external-claim-pass2-outcome",
            line_ref="<investigation log: External claim verification>",
            expected=f"`Pass 2` segment carries `(verified V, contradicted C, unverifiable U)` parenthetical when F > 0 (here F = {pass2_count})",
            actual=line.strip()[:200],
            hint=f"Append the Pass 2 outcome attribution: e.g., `{pass2_count} Pass 2 (verified V, contradicted C, unverifiable U)` where V + C + U = {pass2_count}.",
        )]

    v, c, u = (int(outcome_match.group(i)) for i in (1, 2, 3))
    if v + c + u != pass2_count:
        return [Violation(
            rule_id="external-claim-pass2-outcome",
            line_ref="<investigation log: External claim verification>",
            expected=f"V + C + U == Pass 2 count ({pass2_count}); got V + C + U = {v + c + u}",
            actual=f"V={v}, C={c}, U={u}, Pass 2={pass2_count}",
            hint=f"Pass 2 verdicts must sum to the lane count. Either fix the V/C/U numbers (totals: verified={v}, contradicted={c}, unverifiable={u}) or fix the `{pass2_count} Pass 2` count to match.",
        )]
    return []


def check_external_claim_pass3_outcome(ctx: Context) -> list[Violation]:
    """Investigation-log Pass 3 segment carries V/C/U attribution when S > 0.

    Schema v5 mirror of `external-claim-pass2-outcome` for the Pass 3 (search-
    then-fetch) lane. Pass 3 segment is optional in the routed-metadata regex
    (back-compat with v4 captures); when the segment is present and S > 0,
    the V/C/U parenthetical is required. When S = 0 or the segment is absent,
    the parenthetical is omitted.

    Why split Pass 2 / Pass 3: Pass 3 dispatches WebSearch + WebFetch; Pass 2
    consults the workflow's pre-fetched URLs. Per-lane verdict attribution
    keeps cost-variance analysis honest -- a verdict drift in the search
    lane should not be confused with one in the URL-fetch lane.
    """
    line = _external_claim_line(ctx)
    if line is None:
        return []
    m = ROUTED_PASS3_RE.search(line)
    if not m:
        return []  # Pass 3 segment absent (v4-shape capture or omitted)
    pass3_count = int(m.group(1))
    if pass3_count == 0:
        if PASS3_OUTCOME_RE.search(line):
            return [Violation(
                rule_id="external-claim-pass3-outcome",
                line_ref="<investigation log: External claim verification>",
                expected="omit `(verified V, contradicted C, unverifiable U)` when Pass 3 count is 0",
                actual=line.strip()[:200],
                hint="Drop the V/C/U parenthetical from `0 Pass 3`. The breakdown only appears when at least one claim routed to Pass 3.",
            )]
        return []

    outcome_match = PASS3_OUTCOME_RE.search(line)
    if not outcome_match:
        return [Violation(
            rule_id="external-claim-pass3-outcome",
            line_ref="<investigation log: External claim verification>",
            expected=f"`Pass 3` segment carries `(verified V, contradicted C, unverifiable U)` parenthetical when S > 0 (here S = {pass3_count})",
            actual=line.strip()[:200],
            hint=f"Append the Pass 3 outcome attribution: e.g., `{pass3_count} Pass 3 (verified V, contradicted C, unverifiable U)` where V + C + U = {pass3_count}.",
        )]

    v, c, u = (int(outcome_match.group(i)) for i in (1, 2, 3))
    if v + c + u != pass3_count:
        return [Violation(
            rule_id="external-claim-pass3-outcome",
            line_ref="<investigation log: External claim verification>",
            expected=f"V + C + U == Pass 3 count ({pass3_count}); got V + C + U = {v + c + u}",
            actual=f"V={v}, C={c}, U={u}, Pass 3={pass3_count}",
            hint=f"Pass 3 verdicts must sum to the lane count. Either fix the V/C/U numbers (totals: verified={v}, contradicted={c}, unverifiable={u}) or fix the `{pass3_count} Pass 3` count to match.",
        )]
    return []


_URL_RE = re.compile(r"https?://[\w\-._~:/?#\[\]@!$&'*+,;=%()]+")


def _norm_url(u: str) -> str:
    return u.strip().rstrip(".,;)").rstrip("/").lower()


def _fetched_status_index(ctx: Context) -> dict[str, int | None]:
    """Normalized URL → HTTP status from `.fetched-urls.json` (None when the
    record carries no usable status)."""
    out: dict[str, int | None] = {}
    for rec in (ctx.fetched_urls or []):
        if not isinstance(rec, dict) or not rec.get("url"):
            continue
        st = rec.get("status")
        try:
            out[_norm_url(str(rec["url"]))] = int(st) if st is not None else None
        except (TypeError, ValueError):
            out[_norm_url(str(rec["url"]))] = None
    return out


def check_pass2_fetch_faithfulness(ctx: Context) -> list[Violation]:
    """Pass 2 faithfulness: (a) strict-zero floor on the routed-metadata count,
    plus (b) the schema-v8 artifact check against `.verified-claims.json`.

    (a) Schema v5 strict-zero floor — catches the unfaithful pattern observed
    in stream-JSON audits: a review rendering routed-metadata claiming Pass 2
    dispatch when the workflow fetched zero URLs. Trips iff `.fetched-urls.json`
    exists AND is empty AND the routed metadata reports F > 0.

    (b) Schema v8 artifact check — for each `route: pass2` verdict in
    `.verified-claims.json`: its `source` must cite a URL present in
    `.fetched-urls.json`, and a `verified`/`matches` pass2 verdict requires
    that URL's status to be 2xx — a dead/error URL can't verify a claim. This
    is the direct counter to the "✅ verified against a 404'd citation" false
    positive. A `contradicted` pass2 verdict against a non-2xx URL is the
    *correct* shape — never flagged.

    Skipped (both halves) in local mode where the relevant artifact is absent.
    """
    violations: list[Violation] = []

    # (a) Strict-zero floor on the routed-metadata Pass 2 count.
    if ctx.fetched_urls is not None and len(ctx.fetched_urls) == 0:
        line = _external_claim_line(ctx)
        if line is not None:
            m = ROUTED_PASS2_RE.search(line)
            if m and int(m.group(1)) > 0:
                pass2_count = int(m.group(1))
                violations.append(Violation(
                    rule_id="pass-2-fetch-faithfulness",
                    line_ref="<investigation log: External claim verification>",
                    expected=f"Pass 2 count = 0 when `.fetched-urls.json` is empty (no URLs in PR diff); got Pass 2 = {pass2_count}",
                    actual=line.strip()[:200],
                    hint=f"The workflow fetched 0 URLs but the routed-metadata claims {pass2_count} Pass 2 dispatch(es). Either re-route the unrouted external-public claims to Pass 3 (search-then-fetch) and update `Pass 2` to 0, or fix the count to reflect actual URL-fetch verifications. See `docs-review:references:fact-check` §Routed verification.",
                ))

    # (b) Artifact check: pass2 verdicts must point at a fetched URL whose
    # status is consistent with the verdict.
    verdicts = ctx.verified_claims
    if verdicts and ctx.fetched_urls is not None:
        status_by_url = _fetched_status_index(ctx)
        for v in verdicts:
            if not isinstance(v, dict) or v.get("route") != "pass2":
                continue
            verdict = v.get("verdict")
            src = str(v.get("source") or "")
            lr = str(v.get("line_range") or "?")
            cited = next((u for u in _URL_RE.findall(src) if _norm_url(u) in status_by_url), None)
            if cited is None:
                violations.append(Violation(
                    rule_id="pass-2-fetch-faithfulness",
                    line_ref=lr,
                    expected=f"the pass2 verdict for {lr} cites a URL present in `.fetched-urls.json`",
                    actual=f"`source: \"{src[:120]}\"` matches no fetched URL",
                    hint="`.verified-claims.json` routed this claim to Pass 2 but its `source` doesn't point at a URL the workflow fetched. The verify-claims pre-step should have re-routed it to Pass 3 (search-then-fetch); flagging so the maintainer sees the unfaithful Pass 2 attribution.",
                ))
                continue
            st = status_by_url.get(_norm_url(cited))
            if verdict in ("verified", "matches") and (st is None or not (200 <= st < 300)):
                violations.append(Violation(
                    rule_id="pass-2-fetch-faithfulness",
                    line_ref=lr,
                    expected=f"a `verified` pass2 verdict for {lr} cites a 2xx URL; `{cited}` has status {st}",
                    actual=f"`{verdict}` against `{cited}` (HTTP {st})",
                    hint=f"A dead/error URL (HTTP {st}) can't verify a claim. The trail verdict for {lr} should be `❌ contradicted (cited URL returns HTTP {st})`, not `{verdict}`. If `verify-claims.py` itself recorded `{verdict}` against a non-2xx URL, that's the pre-step bug to fix — the validator catches the rendered drift either way.",
                ))
    return violations


def check_pass3_dispatch_mandate(ctx: Context) -> list[Violation]:
    """Pass 3 must dispatch when external-public claims exist with no URL.

    Schema v5. When `.fetched-urls.json` is empty (no URLs in the PR diff)
    AND the routed-metadata accounting leaves claims unrouted (Y > I + P + F),
    those leftover claims must have routed to Pass 3 (S > 0). The model can
    no longer silently roll external-public claims into the inline lane to
    skip the search dispatch.

    Skipped when:
      - `.fetched-urls.json` is missing or non-empty (Pass 2 has actual fetches).
      - Pass 2 count > 0 with empty fetched-urls (faithfulness rule trips first;
        no need to double-flag with dispatch-mandate).
      - Y == I + P + F (every claim is routed; nothing left to mandate).
    """
    if ctx.fetched_urls is None or len(ctx.fetched_urls) > 0:
        return []
    line = _external_claim_line(ctx)
    if line is None:
        return []
    leading = LEADING_STATE_RE.search(line)
    routed_ip = ROUTED_INLINE_PASS1_RE.search(line)
    routed_p2 = ROUTED_PASS2_RE.search(line)
    if not (leading and routed_ip and routed_p2):
        return []  # other rules cover the missing segments
    y = int(leading.group(2))
    i = int(routed_ip.group(1))
    p = int(routed_ip.group(2))
    f = int(routed_p2.group(1))
    if f > 0:
        return []  # faithfulness rule trips; don't double-flag

    routed_p3 = ROUTED_PASS3_RE.search(line)
    s = int(routed_p3.group(1)) if routed_p3 else 0
    unrouted = y - i - p - f - s
    if unrouted <= 0 and s > 0:
        return []
    if unrouted == 0 and s == 0:
        return []  # all claims absorbed inline / Pass 1; no external claims
    return [Violation(
        rule_id="pass-3-dispatch-mandate",
        line_ref="<investigation log: External claim verification>",
        expected=f"Pass 3 dispatch required: {unrouted} external-public claim(s) unrouted to Pass 2 (no URLs fetched) must route to Pass 3",
        actual=f"Y={y}, I={i}, P={p}, F={f}, S={s}; unrouted={unrouted}",
        hint=f"Add `, {unrouted if unrouted > 0 else 1} Pass 3` to the routed-metadata segment with WebSearch + WebFetch dispatches per claim. Pass 3 is mandatory for external-public claims that lack URLs in the diff -- ⚠️ unverifiable verdicts on these claims must include a search-was-run negative-evidence pointer in the trail.",
    )]


def check_pass3_unverifiable_evidence(ctx: Context) -> list[Violation]:
    """Pass 3 ⚠️ unverifiable verdicts must carry search-was-run evidence in the trail.

    Schema v5. Per `docs-review:references:fact-check` §Routed verification:
    a Pass 3 ⚠️ unverifiable verdict requires a negative-evidence pointer
    naming the search that was run (`WebSearch ran query X; top N results
    didn't address the claim`). The model can't shortcut to ⚠️ unverifiable
    in Pass 3 without trying.

    Implementation: when Pass 3 outcome shows U > 0, the verification trail
    must include at least U trail entries that name a search/fetch attempt
    (regex `WebSearch|search ran|searched|query`).

    Schema v12→v13: surgically fixable. When `.verified-claims.json` is
    available, the rule emits one violation per Pass 3 unverifiable verdict
    whose rendered trail line lacks the pointer; each violation carries the
    line anchor + claim-text snippet + the canonical pointer phrase the
    composer would have rendered (from the artifact's `source`, or the
    synthetic "WebSearch dispatched but verification did not converge" form
    when the source lacks search-keywords). validator-fix.py's Haiku lane
    splices the pointer back into the offending trail line. When the
    artifact isn't available or trail lines can't be matched, falls back
    to the coarse pre-v13 count check.
    """
    # Prefer the artifact for the expected count — the verifier's actual
    # route field is authoritative. Falling back to the metadata-line count
    # (the original behavior) caused false-positive coarse violations on
    # bodies where the metadata's Pass-3 unverifiable column didn't match
    # the artifact's route data: the surgical lookup correctly found 0
    # entries to splice, but the coarse fallback fired anyway against the
    # higher metadata count and soft-floored the publish. Deriving from
    # the artifact aligns the coarse check with the surgical lookup.
    u_pass3 = 0
    if ctx.verified_claims:
        u_pass3 = sum(
            1 for v in ctx.verified_claims
            if isinstance(v, dict) and v.get("route") == "pass3" and v.get("verdict") == "unverifiable"
        )
    else:
        line = _external_claim_line(ctx)
        if line is None:
            return []
        m = PASS3_OUTCOME_RE.search(line)
        if not m:
            return []
        u_pass3 = int(m.group(3))
    if u_pass3 == 0:
        return []

    span = find_section(ctx.body, "🔍 Verification trail")
    if span is None:
        return []
    start, end = span
    evidence_re = re.compile(r"WebSearch|search ran|searched|query", re.IGNORECASE)
    evidence_count = 0
    for raw in ctx.body_lines[start:end]:
        # Schema v8: the per-verdict glyph for `unverifiable` is 🤷; the legacy
        # ⚠️ form is still accepted (the `trail-per-verdict-emoji` rule only
        # nudges it). Match either so this rule doesn't contradict the
        # per-verdict-emoji contract.
        if ("🤷" in raw or "⚠️" in raw) and "unverifiable" in raw.lower() and evidence_re.search(raw):
            evidence_count += 1
    if evidence_count >= u_pass3:
        return []

    # Schema v13 — surgical per-line emission. For each Pass 3 unverifiable
    # verdict in the artifact, locate the corresponding trail line (by L-token
    # anchor + a short claim-text substring) and confirm it lacks the pointer.
    # The hint identifies the line via both anchors and supplies the exact
    # phrase to splice in, so the Haiku surgical-fix lane can edit just that
    # one line.
    if ctx.verified_claims:
        per_line: list[Violation] = []
        for v in ctx.verified_claims:
            if v.get("route") != "pass3" or v.get("verdict") != "unverifiable":
                continue
            line_range = v.get("line_range") or ""
            # Capture the full first L-token including any range form (e.g.
            # `L81-82`); compose-review.py renders the trail line's leading
            # anchor as the verbatim first token, so a bare `L\d+` capture
            # against `L81-82` silently dropped the surgical match and the
            # rule fell back to the coarse single-violation path.
            l_match = re.search(r"L\d+(?:-\d+)?", line_range)
            anchor = l_match.group(0) if l_match else ""
            claim_text = (v.get("text") or "").strip()
            text_anchor = claim_text[:30]
            if not anchor and not text_anchor:
                continue
            trail_idx = None
            for i in range(start, end):
                raw = ctx.body_lines[i]
                # Trail lines start with `- L<n>`; match anchor first if present
                # so we don't trip on prose that quotes the claim text.
                if anchor:
                    if f"- {anchor} " not in raw and f"- {anchor}\t" not in raw:
                        continue
                if text_anchor and text_anchor not in raw:
                    continue
                trail_idx = i
                break
            if trail_idx is None:
                continue
            raw = ctx.body_lines[trail_idx]
            if evidence_re.search(raw):
                continue
            # Pick the canonical phrase: prefer the artifact's `source` if it
            # already names a search dispatch; otherwise the composer's synthetic.
            artifact_source = (v.get("source") or "").strip()
            if evidence_re.search(artifact_source):
                pointer_phrase = f"WebSearch ran query for source: {artifact_source}"
            else:
                pointer_phrase = "WebSearch dispatched but verification did not converge within the turn budget"
            file_path = (v.get("file") or "").strip()
            file_hint = f" in `{file_path}`" if file_path else ""
            per_line.append(Violation(
                rule_id="pass-3-unverifiable-evidence",
                line_ref=f"<🔍 Verification trail: {anchor or 'L?'}{file_hint}>",
                expected="trail line for a Pass 3 unverifiable verdict carries a `WebSearch|search ran|searched|query` negative-evidence pointer",
                actual=f"trail line lacks pointer — {raw.strip()[:160]}",
                hint=(
                    f"Find the trail line under ### 🔍 Verification trail starting with `- {anchor or '<L-token>'}{file_hint} ` "
                    f"that quotes the claim text beginning `{text_anchor}` (the line's verdict is 🤷 unverifiable). "
                    f"The line ends with a `)` closing the `(framing/evidence/source/intuition)` parenthetical "
                    f"but contains no `WebSearch|search ran|searched|query` keyword. Insert `; {pointer_phrase}` "
                    f"immediately before that closing `)` — preserve the rest of the parenthetical verbatim. "
                    f"Do not modify any other trail line, the verdict word, the emoji, or surrounding sections."
                ),
            ))
        if per_line:
            return per_line

    # Pre-v13 coarse fallback (artifact missing or no trail-line match).
    return [Violation(
        rule_id="pass-3-unverifiable-evidence",
        line_ref="<🔍 Verification trail>",
        expected=f"at least {u_pass3} ⚠️ unverifiable trail entries naming a search dispatch (`WebSearch|search ran|searched|query`)",
        actual=f"only {evidence_count} of {u_pass3} ⚠️ unverifiable Pass 3 entries cite search evidence",
        hint=f"For each Pass 3 ⚠️ unverifiable verdict, append a negative-evidence pointer to the trail entry: e.g., `WebSearch ran query \"<phrase>\"; top 5 results didn't address the claim`. Pass 3 cannot shortcut to unverifiable without trying.",
    )]


# Schema v6: exploration patterns that don't read canonical source. The trail
# provenance rule flags trail-entry evidence text containing these substrings.
EXPLORATION_PATH_RE = re.compile(
    r"repos/[\w.-]+/[\w.-]+/(?:issues|pulls)(?:[?/]|\b)",
    re.IGNORECASE,
)
# Recursive tree-walks: `git/trees/<sha>?recursive=1`. Anchor on `trees/...?recursive`
# rather than the bare `?recursive=` query param so we don't over-match unrelated calls.
TREE_RECURSIVE_RE = re.compile(
    r"git/trees/[^\s`?]*\?recursive",
    re.IGNORECASE,
)


def check_pulumi_internal_trail_provenance(ctx: Context) -> list[Violation]:
    """Schema v6: trail entries must cite canonical-source paths, not exploration.

    Per `docs-review:references:fact-check` §Inline lane → "Canonical sources
    for pulumi-internal verification": pulumi-internal claims have known
    canonical sources (`data/docs_menu_sections.yml` for menu, sibling pages
    under `content/docs/<closest>/`, `static/programs/<name>-<lang>/` for
    example programs, `pulumi/pulumi-<provider>` for schema, etc.).

    `gh api repos/<owner>/<repo>/issues|pulls` and recursive tree-walks
    (`tree?recursive=...`) are exploration patterns — they don't read
    canonical source. The failure mode this guards against: a review burning
    50+ `gh` calls iterating issue/PR search instead of reading the canonical
    paths directly. This
    rule walks every line in 🔍 Verification trail and flags any that
    reference these patterns.

    Scope: applies trail-wide. Pass 1 / Pass 2 / Pass 3 entries also rarely
    have a legitimate use of these patterns; if one trips, audit it the
    same way.
    """
    span = find_section(ctx.body, "🔍 Verification trail")
    if span is None:
        return []
    start, end = span
    violations = []
    for i, raw in enumerate(ctx.body_lines[start:end], start=start):
        matched = None
        m = EXPLORATION_PATH_RE.search(raw)
        if m:
            matched = m.group(0)
        else:
            tm = TREE_RECURSIVE_RE.search(raw)
            if tm:
                matched = tm.group(0)
        if matched is None:
            continue
        line_ref_match = re.search(r"\bL\d+(?:-\d+)?\b", raw)
        line_ref = line_ref_match.group(0) if line_ref_match else f"<🔍 Verification trail line {i + 1}>"
        violations.append(Violation(
            rule_id="pulumi-internal-trail-provenance",
            line_ref=line_ref,
            expected="trail evidence cites a canonical-source path under `content/`, `data/`, `layouts/`, `static/programs/`, or `pulumi/pulumi-<provider>`",
            actual=raw.strip()[:200],
            hint=f"Replace exploration call (`{matched}`) with a targeted canonical-source read per the playbook in `docs-review:references:fact-check` §Inline lane → \"Canonical sources for pulumi-internal verification\". `gh api repos/.../issues|pulls` and recursive `tree?recursive=...` are exploration, not verification — if the canonical-source table doesn't close the claim in 3 reads, mark it `ambiguous` and route to Pass 1 (the shrug rule).",
        ))
    return violations


def check_frontmatter_locations_in_diff(ctx: Context) -> list[Violation]:
    """If the Frontmatter sweep line names locations, those files must exist in the PR diff."""
    for line in ctx.body_lines:
        stripped = line.lstrip()
        if not stripped.startswith("- **Frontmatter sweep"):
            continue
        if "not run" in line:
            return []
        m = re.search(r"ran on\s+([^)\n]+)", line)
        if not m:
            return []
        # Locations may include "body", "social.linkedin", "meta_desc", etc., or
        # explicit file paths. We check only entries that look like file paths
        # (contain `/` and end in `.md` or are within content/).
        listed = [tok.strip().strip(".,;") for tok in re.split(r"[,\s]+", m.group(1)) if tok.strip()]
        path_like = [t for t in listed if "/" in t]
        if not path_like or not ctx.diff_files:
            return []
        diff_set = set(ctx.diff_files)
        missing = [p for p in path_like if p not in diff_set]
        if missing:
            return [Violation(
                rule_id="frontmatter-sweep-locations-in-diff",
                line_ref="<investigation log: Frontmatter sweep>",
                expected="every listed file path appears in the PR's `gh pr diff --name-only`",
                actual=f"not in PR diff: {missing}",
                hint="Either remove the file paths from the Frontmatter sweep line or restrict the sweep to files actually changed in this PR.",
            )]
        return []
    return []


def _bullet_mentions_anchor(bullet: str, anchor: str) -> bool:
    """Fuzzy match: anchor (e.g., 'L83-87' or 'L42') appears anywhere in the bullet text.

    Used as a fallback when the [L<a>-<b>] prefix is missing — the bullet may
    still surface the right finding via in-text line references.
    """
    # Normalize: 'L83-87' should match both 'L83-87' and 'L83-88' loosely?
    # No — only exact match, since the trail anchor is the source of truth.
    return re.search(rf"\b{re.escape(anchor)}\b", bullet) is not None


def _trail_is_outstanding(r: dict) -> bool:
    """A trail record promotes to 🚨 Outstanding when its verdict word is
    `contradicted`/`mismatch` (the schema-v8 source of truth), or — for legacy
    lines whose first token isn't a canonical verdict word — when its emoji is
    one of 🚨 / ❌ / ⚔️."""
    if r.get("verdict_word") in OUTSTANDING_VERDICT_WORDS:
        return True
    if r.get("verdict_word") is None and r.get("verdict_emoji") in OUTSTANDING_TRAIL_EMOJIS:
        return True
    return False


def check_trail_bucket_consistency(ctx: Context) -> list[Violation]:
    """Every bucket bullet's [L...] prefix matches a trail record; every 🚨 trail
    verdict (`contradicted`/`mismatch`) surfaces in 🚨 Outstanding; trail lines
    render the per-verdict emoji.

    Relaxation: when the 🔍 Verification trail has no parsed records (the
    explicit-empty form, `_No verifiable claims extracted from this diff._` —
    the pure-layout / 0-claim case), the
    `bucket-bullet-trail-match` half is skipped: there is nothing in the trail
    for a bullet's prefix to match, and ⚠️/💡 code-behavior observations on a
    layout PR legitimately have no fact-check claim behind them. The prefix
    mandate (`bucket-bullet-line-range-prefix`) still applies, and the
    `candidate-claims-coverage` rule independently catches a content PR whose
    review failed to populate the trail.

    Schema v8: 🚨-promotion is keyed on the verdict *word* (not the emoji), and
    a `trail-per-verdict-emoji` nudge flags any trail line that still renders a
    legacy bucket emoji (✅ on `matches`/`not-a-claim`, ⚠️ on `unverifiable`,
    🚨 on `contradicted`/`mismatch`) instead of the per-verdict glyph.
    """
    trail_records = extract_trail_records(ctx.body)
    trail_refs = {r["line_ref"] for r in trail_records}
    trail_is_empty = len(trail_records) == 0

    violations: list[Violation] = []

    # Canonical-verdict-word check (schema v9). Every 🔍 trail line's verdict is
    # exactly one of the six canonical words; a freelanced first token
    # (`source-mismatch`, `author-authored`, `source-title-match`, …) parses as
    # `verdict_word=None` and silently slips past the `verdict_word`-keyed
    # `verified-claims-trail-faithful` / `trail-per-verdict-emoji` checks. Flag
    # it so the model rewrites it (surgical fixer derives the right word from
    # the rendered glyph). Runs first so a freelanced line isn't also pinged for
    # a bucket-promotion mismatch on a word the validator can't read.
    for r in trail_records:
        if r.get("verdict_word") is not None:
            continue
        emoji = r.get("verdict_emoji")
        toks = (r.get("verdict_text") or "").split()
        bad_tok = (toks[0].strip(":.,;)") if toks else "") or "<empty>"
        canonical = CANONICAL_VERDICT_FOR_EMOJI.get(emoji)
        if canonical:
            hint = (f"Replace the verdict token `{bad_tok}` with `{canonical}` — the canonical word the `{emoji}` glyph maps to. "
                    f"Every 🔍 trail line reads `→ <emoji> <word>` where `<word>` is EXACTLY one of: "
                    f"`verified` (✅) · `matches` (🤝) · `not-a-claim` (➖) · `unverifiable` (🤷) · `contradicted` (❌) · `mismatch` (⚔️) · `framing-drift` (🌀). "
                    f"Do not invent variants.")
        else:
            hint = (f"Rewrite this trail line's verdict `→ {emoji} {bad_tok}` to a canonical glyph + word: EXACTLY one of "
                    f"`✅ verified` · `🤝 matches` · `➖ not-a-claim` · `🤷 unverifiable` · `❌ contradicted` · `⚔️ mismatch` · `🌀 framing-drift`. "
                    f"Do not invent variants.")
        violations.append(Violation(
            rule_id="trail-canonical-verdict-word",
            line_ref=r["line_ref"],
            expected="trail verdict is one of: verified / matches / not-a-claim / unverifiable / contradicted / mismatch / framing-drift",
            actual=f"renders non-canonical verdict token `{bad_tok}` (after `{emoji}`)",
            hint=hint,
        ))

    # Per-verdict-emoji nudge (schema v8). When the verdict word is known and
    # the rendered emoji differs from the canonical glyph for that word, flag
    # it. ✅ is the canonical `verified` glyph — it only counts as legacy when
    # paired with `matches` / `not-a-claim`.
    for r in trail_records:
        word = r.get("verdict_word")
        if not word:
            continue
        want = EXPECTED_TRAIL_EMOJI.get(word)
        if want and r.get("verdict_emoji") != want:
            violations.append(Violation(
                rule_id="trail-per-verdict-emoji",
                line_ref=r["line_ref"],
                expected=f"trail line for {r['line_ref']} renders `{want}` for verdict `{word}`",
                actual=f"renders `{r.get('verdict_emoji')}` (legacy bucket emoji)",
                hint=(f"Use the per-verdict emoji from `docs-review:references:output-format`: "
                      f"✅ `verified` · 🤝 `matches` · ➖ `not-a-claim` · 🤷 `unverifiable` · "
                      f"❌ `contradicted` · ⚔️ `mismatch` · 🌀 `framing-drift`. Render `{want} {word}` on this trail line."),
            ))

    # Every bucket bullet must have a [L...] prefix; when the trail is non-empty
    # it must also match a trail record. When the prefix is missing, emit only
    # the prefix-mandate violation; the trail-match violation requires the
    # prefix to check.
    for section_label in ("🚨 Outstanding", "⚠️ Low-confidence", "📋 Triaged verifier findings", "💡 Pre-existing"):
        for bullet in extract_bucket_bullets(ctx.body, section_label):
            # Skip style findings (line N: prefix instead of [L...]).
            if bullet.lstrip().startswith("- **line "):
                continue
            prefix = extract_bullet_prefix(bullet)
            # Blocker-tier style findings carry the standard [L<n>] anchor
            # (auto-refresh-gate.py needs it) but have no verification-trail
            # record — Vale findings aren't claims. Exempt them from
            # trail-matching; the prefix mandate above still applies.
            if prefix is not None and "[style-blocker]" in bullet:
                continue
            if prefix is None:
                violations.append(Violation(
                    rule_id="bucket-bullet-line-range-prefix",
                    line_ref=f"<{section_label} bullet>",
                    expected="bullet starts with `- **[L<start>-<end>]**`",
                    actual=bullet.strip()[:100],
                    hint="Add the `**[L<start>-<end>]**` prefix matching the corresponding 🔍 Verification trail record. The prefix is the exact key the validator uses to verify trail/bucket consistency.",
                ))
                continue
            if trail_is_empty:
                continue  # 0-claim / pure-layout PR — nothing in the trail to match against
            if prefix not in trail_refs:
                violations.append(Violation(
                    rule_id="bucket-bullet-trail-match",
                    line_ref=f"<{section_label} {prefix}>",
                    expected=f"a 🔍 Verification trail record with anchor {prefix}",
                    actual="no matching trail record",
                    hint=f"Either add the trail record for {prefix} (a `- L... → ...` line under 🔍 Verification trail) or remove this bucket bullet.",
                ))

    # Every 🚨 trail verdict (`contradicted` / `mismatch`) surfaces in
    # 🚨 Outstanding, OR — when the reviewer triaged it as a verifier false
    # positive or a pre-existing issue — in `📋 Triaged verifier findings` /
    # `💡 Pre-existing` respectively. Keyed on the verdict *word* (schema v8);
    # legacy lines whose first token isn't a canonical word fall back to the
    # emoji. Match by either: (a) bullet's [L...] prefix in ANY of the three
    # eligible sections, OR (b) fuzzy mention of the anchor anywhere in their
    # combined section text. The text-level fallback tolerates legacy bullet
    # formats and missing-prefix bullets — those are flagged separately above
    # so the model still gets a fix instruction.
    # `contradicted` / `mismatch` are hard fact outcomes that MUST land in 🚨
    # Outstanding (or 📋 Triaged / 💡 Pre-existing when triaged as a verifier
    # false-positive / pre-existing). `flagged` is a *detector* verdict whose
    # severity the reviewer decides: a non-blocking coherence finding (e.g. a
    # readthrough redundancy nit, or a reconception routed to a follow-up) lives
    # in ⚠️ Low-confidence — so ⚠️ is an accepted destination for `flagged` only,
    # per the per-verdict table in output-format.md. The requirement is the same
    # in spirit either way: a promoting verdict must surface in *some* actionable
    # bucket rather than vanish from the buckets. Match by either (a) bullet
    # `[L...]` prefix in an eligible section, or (b) fuzzy mention of the anchor
    # anywhere in those sections' combined text (tolerates legacy / missing-prefix
    # bullets, which are flagged separately above).
    strict_sections = ("🚨 Outstanding", "📋 Triaged verifier findings", "💡 Pre-existing")
    flagged_sections = strict_sections + ("⚠️ Low-confidence",)

    def _promote_corpus(sections: tuple[str, ...]) -> tuple[list[str], str]:
        bullets: list[str] = []
        for s in sections:
            bullets.extend(extract_bucket_bullets(ctx.body, s))
        return bullets, "\n".join(section_text(ctx.body, s) for s in sections)

    strict_bullets, strict_text = _promote_corpus(strict_sections)
    flagged_bullets, flagged_text = _promote_corpus(flagged_sections)

    seen_trail_refs = set()
    for r in trail_records:
        if not _trail_is_outstanding(r):
            continue
        ref = r["line_ref"]
        if ref in seen_trail_refs:
            continue  # duplicate trail records — flag once
        seen_trail_refs.add(ref)
        word = r.get("verdict_word")
        is_soft = word in SOFT_PROMOTE_VERDICT_WORDS
        bullets, text = (flagged_bullets, flagged_text) if is_soft else (strict_bullets, strict_text)
        prefix_match = any(extract_bullet_prefix(b) == ref for b in bullets)
        # Fallback: anchor mentioned anywhere in those sections' text.
        text_match = re.search(rf"\b{re.escape(ref)}\b", text) is not None
        if prefix_match or text_match:
            continue
        if is_soft:
            glyph = EXPECTED_TRAIL_EMOJI.get(word, "🚩")
            if word == "flagged":
                what = "detector finding"
                place_hint = ("Place it in 🚨 Outstanding if a reader can't reach the page's stated outcome "
                              "without it, otherwise ⚠️ Low-confidence")
            else:
                what = "framing-drift finding (anchor value accurate, published meaning drifted from the source)"
                place_hint = ("Place it in ⚠️ Low-confidence by default; promote to 🚨 Outstanding when the drifted "
                              "phrasing also rides `social.*` frontmatter (marketing publishes it) or materially misleads")
            violations.append(Violation(
                rule_id="trail-verdict-bucket-promotion",
                line_ref=ref,
                expected=f"{glyph} {word} finding at {ref} surfaces in 🚨 Outstanding, ⚠️ Low-confidence, 📋 Triaged, or 💡 Pre-existing via a bucket bullet with `**[{ref}]**` prefix",
                actual="not in any actionable bucket (🚨 / ⚠️ / 📋 / 💡)",
                hint=f"Render a bullet starting with `**[{ref}]**` for this {what}. {place_hint}; use 📋 Triaged / 💡 Pre-existing if it's spurious / pre-existing.",
            ))
            continue
        violations.append(Violation(
            rule_id="trail-verdict-bucket-promotion",
            line_ref=ref,
            expected=f"🚨 trail verdict at {ref} surfaces in 🚨 Outstanding (or 📋 Triaged / 💡 Pre-existing when triaged) via a bucket bullet with `**[{ref}]**` prefix",
            actual="not in 🚨 Outstanding, 📋 Triaged verifier findings, or 💡 Pre-existing",
            hint=f"Render a bullet starting with `**[{ref}]**` that quotes the contradicted/mismatch finding. Place it in 🚨 Outstanding for a real finding; move it to 📋 Triaged verifier findings (with a `**Spurious:**` prefix) for a verifier false positive; move it to 💡 Pre-existing (with a `**Pre-existing:**` prefix) if the issue was already there on a line this PR didn't touch.",
        ))

    return violations


def _parse_line_token(tok: str) -> tuple[int, int] | None:
    """Parse 'L42' / 'L42-47' → (42, 42) / (42, 47). Returns None if unparseable."""
    m = re.fullmatch(r"L(\d+)(?:-(\d+))?", tok.strip())
    if not m:
        return None
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else a
    return (min(a, b), max(a, b))


def _parse_line_ranges(line_range: str) -> list[tuple[int, int]]:
    """Parse a claim's `line_range` ('L42', 'L42-47', or 'L12, L88, L91') into ranges."""
    out: list[tuple[int, int]] = []
    for m in re.finditer(r"L\d+(?:-\d+)?", line_range or ""):
        r = _parse_line_token(m.group(0))
        if r:
            out.append(r)
    return out


def _ranges_overlap(ra: list[tuple[int, int]], rb: list[tuple[int, int]], window: int = 2) -> bool:
    for a1, b1 in ra:
        for a2, b2 in rb:
            if a1 <= b2 + window and a2 <= b1 + window:
                return True
    return False


STANCES_HEADING = "#### Editorial stances introduced by this PR"
_STANCE_BULLET_RE = re.compile(r"^-\s+(L\d+(?:-L?\d+)?)\b")
_STANCE_VERDICT_RE = re.compile(
    r"(?:✅|🤝|➖|🤷|❌|⚔️|🚩|🌀|\bverdict:|→\s*(?:verified|matches|not-a-claim|unverifiable|"
    r"contradicted|mismatch|flagged|framing-drift)\b)")


# Where the stance H4 lives per surface: under ⚠️ Low-confidence on the v2
# monolith, under the brief's ⚠️ Check-these section on v3 (the author card
# never carries it — a stance is reviewer-check material with no verdict and
# nothing for the author to answer).
_STANCE_HOST_SECTION = {"v2": "⚠️ Low-confidence", "v3": "⚠️ Check these before approving"}


def stance_block_lines(body: str, host_section: str = "⚠️ Low-confidence") -> list[str] | None:
    """The lines under `#### Editorial stances introduced by this PR` inside
    `host_section`, or None when the H4 is absent."""
    span = find_section(body, host_section)
    if span is None:
        return None
    lines = body.splitlines()[span[0]:span[1]]
    try:
        start = next(i for i, ln in enumerate(lines) if ln.strip() == STANCES_HEADING)
    except StopIteration:
        return None
    out = []
    for ln in lines[start + 1:]:
        if ln.startswith("#### ") or ln.startswith("##### "):
            break
        out.append(ln)
    return out


def check_editorial_stances_coverage(ctx: Context) -> list[Violation]:
    """Schema v21: the "Editorial stances introduced by this PR" list under ⚠️
    matches the extractor's positioning/comparison records for the diff, both
    ways — every record has a `- L<n> …` bullet whose line ref overlaps it,
    every bullet answers to a record, and no bullet carries a verdict. These
    rows are deliberately verdict-free (a page's own framing has no external
    ground truth), so this is the one place an agent-asserted "fastest" /
    "the only" / "recommended" is guaranteed to reach a human. Mirrors
    `candidate-claims-coverage`: non-surgical, the gap is surfaced loudly.
    """
    stances = ctx.candidate_stances
    if stances is None:
        return []  # artifact absent or pre-v2 — nothing to hold the review to
    host = _STANCE_HOST_SECTION.get(ctx.surface, "⚠️ Low-confidence")
    # v3: the block is on the brief (`ctx.brief`); the rule is body-scoped
    # otherwise, so it reads the card that hosts the section explicitly.
    host_body = (ctx.brief or "") if ctx.surface == "v3" else ctx.body
    lines = stance_block_lines(host_body, host)
    violations: list[Violation] = []
    if lines is None:
        if not stances:
            return []  # nothing to list and nothing listed: fine on a pre-v2 body
        violations.append(Violation(
            rule_id="editorial-stances-coverage",
            line_ref=host,
            expected=f"the `{STANCES_HEADING}` block under {host}",
            actual=f"block absent; `.candidate-claims.json` carries {len(stances)} stance record(s)",
            hint=(f"Render `{STANCES_HEADING}` under {host} with one `- L<n> `<file>` — "
                  "*\"<text>\"* — <positioning|comparison>` bullet per record in the artifact's "
                  "`stances` list — no verdict emoji or word on these rows."),
        ))
        return violations
    bullets = [(m.group(1), ln) for ln in lines for m in [_STANCE_BULLET_RE.match(ln.strip())] if m]
    bullet_ranges = [(_parse_line_token(ref), ln) for ref, ln in bullets]
    for pr_, ln in bullet_ranges:
        # Scan only the metadata tail after the quoted claim text (the part
        # after the closing `*`): a stance extracted from a comparison table
        # row like `| Unlike Terraform | ✅ | ❌ |` carries those glyphs inside
        # its own quotation, and that is the composer rendering it correctly,
        # not a verdict. A bullet with no italic span is scanned whole.
        tail = ln.rsplit("*", 1)[-1] if "*" in ln else ln
        if _STANCE_VERDICT_RE.search(tail):
            violations.append(Violation(
                rule_id="editorial-stances-coverage",
                line_ref=ln.strip()[:40],
                expected="a stance bullet with no verdict",
                actual=f"stance bullet carries a verdict marker: {ln.strip()[:120]!r}",
                hint="Stance rows are verdict-free by design; drop the emoji/verdict word. A stance that IS a checkable fact belongs in the trail as a claim instead.",
            ))
    for c in stances:
        lr = c.get("line_range", "")
        claim_ranges = _parse_line_ranges(lr)
        if not claim_ranges:
            continue
        if any(pr_ and _ranges_overlap(claim_ranges, [pr_]) for pr_, _ in bullet_ranges):
            continue
        text = (c.get("text", "") or "").strip()
        violations.append(Violation(
            rule_id="editorial-stances-coverage",
            line_ref=lr or "<stance>",
            expected=f"a `- L…` bullet under `{STANCES_HEADING}` overlapping {lr}",
            actual=f"no stance bullet covers [{c.get('type', 'positioning')}]: \"{text[:120]}\"",
            hint=(f"Add `- {lr} `{c.get('file', '')}` — *\"…\"* — {c.get('type', 'positioning')}` under "
                  f"`{STANCES_HEADING}`; you may not silently drop one."),
        ))
    # Every bullet needs a record; with no records at all, every bullet is
    # reported here.
    for pr_, ln in bullet_ranges:
        if pr_ and any(_ranges_overlap(_parse_line_ranges(c.get("line_range", "")), [pr_]) for c in stances):
            continue
        violations.append(Violation(
            rule_id="editorial-stances-coverage",
            line_ref=ln.strip()[:40],
            expected="a stance bullet backed by an extractor record",
            actual=f"stance bullet has no record in `.candidate-claims.json` `stances`: {ln.strip()[:120]!r}",
            hint="The list mirrors the extractor; a stance you found yourself is a regular ⚠️ finding (with a trail record), not a stance row.",
        ))
    return violations


def check_candidate_claims_coverage(ctx: Context) -> list[Violation]:
    """Schema v7: every entry in `.candidate-claims.json` has a 🔍 Verification
    trail record whose line reference overlaps the claim's line range (± a
    small window). The claim list is the *floor* — the review must verify (or
    account for) every entry; it may add more. A dropped candidate claim is
    the failure mode this rule exists for, and a missing trail entry can't be
    honestly synthesized by the surgical fixer — so this is non-surgical and soft-floors
    loudly, surfacing the gap to the maintainer.
    """
    claims = ctx.candidate_claims
    if claims is None:
        return []  # pre-step didn't run (local mode) — skip the rule
    if not claims:
        return []  # pre-step ran, found no claims — nothing to cover

    trail_records = extract_trail_records(ctx.body)
    # Flatten every trail record's line refs into (record, [parsed ranges]).
    trail_ranges: list[list[tuple[int, int]]] = []
    for r in trail_records:
        rngs = []
        for tok in r.get("line_refs", [r.get("line_ref", "")]):
            pr = _parse_line_token(tok)
            if pr:
                rngs.append(pr)
        if rngs:
            trail_ranges.append(rngs)

    violations: list[Violation] = []
    for c in claims:
        lr = c.get("line_range", "")
        claim_ranges = _parse_line_ranges(lr)
        if not claim_ranges:
            continue  # malformed line_range in the artifact — not the review's fault
        covered = any(_ranges_overlap(claim_ranges, tr) for tr in trail_ranges)
        if covered:
            continue
        text = (c.get("text", "") or "").strip()
        ctype = c.get("type", "claim")
        fb = "+".join(c.get("found_by", [])) or "?"
        violations.append(Violation(
            rule_id="candidate-claims-coverage",
            line_ref=lr or "<candidate claim>",
            expected=f"a 🔍 Verification trail record whose line ref overlaps {lr}",
            actual=f"no trail entry covers candidate claim [{ctype}, found_by={fb}]: \"{text[:120]}\"",
            hint=(
                f"`.candidate-claims.json` is the claim floor — add a 🔍 Verification trail line for {lr} "
                "(`- L… \"<claim>\" → <emoji> <verdict>`). Verdict word is `verified`/`unverifiable`/`contradicted`/"
                "`matches`/`mismatch`/`not-a-claim`/`framing-drift` with the per-verdict emoji per `docs-review:references:output-format` "
                "(✅ `verified` · 🤝 `matches` · ➖ `not-a-claim` · 🤷 `unverifiable` · ❌ `contradicted` · ⚔️ `mismatch` · 🌀 `framing-drift`); "
                "if the candidate is a regex-layer false positive (git metadata, a Dockerfile-comment tag, a faithful "
                "description of the author's own design — see `docs-review:references:claim-extraction` §\"What is NOT a "
                "claim\"), record `➖ not-a-claim — <one-line reason>` so the demotion is traced. You MAY also add claims "
                "the artifact missed; you may NOT silently drop one."
            ),
        ))
    return violations


# Direction matters: the dangerous trail-vs-artifact drift is the trail HIDING
# a problem the artifact recorded. `not-a-claim` has no forbidden set — the
# review re-promoting a demoted candidate to a real verdict is fine (more
# scrutiny, not less).
_TRAIL_DRIFT_FORBIDDEN = {
    "contradicted": {"verified", "matches", "not-a-claim"},
    "mismatch": {"verified", "matches", "not-a-claim"},
    "framing-drift": {"verified", "matches", "not-a-claim"},
    "unverifiable": {"verified", "matches"},
    "verified": {"contradicted", "mismatch", "framing-drift"},
    "matches": {"contradicted", "mismatch", "framing-drift"},
}


def _trail_entries_with_word(body: str) -> list[tuple[list[tuple[int, int]], str | None, str]]:
    """(parsed line ranges, verdict_word, raw line) for each 🔍 trail record."""
    out: list[tuple[list[tuple[int, int]], str | None, str]] = []
    for r in extract_trail_records(body):
        rngs: list[tuple[int, int]] = []
        for tok in r.get("line_refs", [r.get("line_ref", "")]):
            pr = _parse_line_token(tok)
            if pr:
                rngs.append(pr)
        if rngs:
            out.append((rngs, r.get("verdict_word"), r.get("raw", "")))
    return out


def check_verified_claims_trail_faithful(ctx: Context) -> list[Violation]:
    """Schema v8: the rendered 🔍 Verification trail's verdict word for a claim
    must not contradict `.verified-claims.json`'s verdict for the same claim
    (matched by line-range overlap).

    Direction matters — the dangerous drift is the trail HIDING a problem the
    artifact recorded (`contradicted`/`unverifiable` → `verified`/`matches`/
    `not-a-claim`): the "✅ verified against a 404'd citation" /
    "✅ verified against a stale cached price" verification-layer false-positive
    class. The reverse (artifact `verified` → trail `contradicted`/`mismatch`)
    is also flagged: the review can't invent a problem the verifier didn't
    find. Schema v14→v15 made it surgically fixable: the violation strings
    carry the wrong word + the right word + the right emoji, and the Haiku
    splice in validator-fix.py restores `<emoji> <verdict>` from the
    artifact's record. The hint still tells the model to dispute via a
    follow-up issue rather than silently overwrite the trail — the surgical
    restore covers the "edit slipped through" case, not the "the verdict is
    actually wrong" case. Skipped in local mode (no `.verified-claims.json`).
    """
    verdicts = ctx.verified_claims
    if not verdicts:
        return []  # pre-step didn't run / produced nothing — skip
    trail_entries = _trail_entries_with_word(ctx.body)

    # Pairing strategy: bucket both artifact verdicts and trail entries by
    # (file, normalized first-range) keys and pair within each bucket BY
    # INDEX. The composer renders trail entries 1:1 with artifact verdicts in
    # source order, so the Nth artifact at (file, range) corresponds to the
    # Nth trail entry at the same (file, range). Bucketing handles the case
    # where multiple distinct claims share a line range — e.g., two sentences
    # at L82 in the same file with different verdicts — which the earlier
    # "first overlapping trail entry" approach cross-paired, producing false
    # positives where claim A's verdict was checked against claim B's trail.
    from collections import defaultdict as _defaultdict
    trail_buckets: dict[tuple[str, tuple[int, int]], list[tuple[str | None, str]]] = _defaultdict(list)
    for tr_ranges, tr_word, raw in trail_entries:
        if not tr_ranges:
            continue
        tfile_m = re.search(r"L\d+(?:-\d+)?\s+in\s+`([^`]+)`", raw)
        tfile = tfile_m.group(1) if tfile_m else ""
        trail_buckets[(tfile, tr_ranges[0])].append((tr_word, raw))
    bucket_cursors: dict[tuple[str, tuple[int, int]], int] = _defaultdict(int)

    violations: list[Violation] = []
    for v in verdicts:
        if not isinstance(v, dict):
            continue
        av = v.get("verdict")
        forbidden = _TRAIL_DRIFT_FORBIDDEN.get(av)
        if not forbidden:
            continue
        claim_ranges = _parse_line_ranges(str(v.get("line_range") or ""))
        if not claim_ranges:
            continue
        artifact_file = (v.get("file") or "").strip()
        key = (artifact_file, claim_ranges[0])
        bucket = trail_buckets.get(key, [])
        idx = bucket_cursors[key]
        if idx >= len(bucket):
            # No corresponding trail entry for this artifact verdict —
            # missing-trail-entry is caught by candidate-claims-coverage; this
            # rule only flags drift on entries that exist.
            continue
        tr_word, _raw = bucket[idx]
        bucket_cursors[key] = idx + 1
        if tr_word is None or tr_word not in forbidden:
            continue
        lr = str(v.get("line_range") or "<verified claim>")
        # Encode the artifact's file path inside line_ref so downstream
        # consumers (splicer.py, validator-fix.py) can replicate the
        # same-file filter when locating the trail line to splice.
        if artifact_file:
            lr = f"{lr} in `{artifact_file}`"
        route = v.get("route", "?")
        ev = (str(v.get("evidence") or ""))[:160]
        violations.append(Violation(
            rule_id="verified-claims-trail-faithful",
            line_ref=lr,
            expected=f"the 🔍 Verification trail verdict for {lr} matches `.verified-claims.json` (`{av}`, route={route})",
            actual=f"trail says `{tr_word}`; artifact says `{av}` — evidence: \"{ev}\"",
            hint=(f"`.verified-claims.json` is the verdict source — `verify-claims.py` already verified this claim. "
                  f"Render the trail line for {lr} as `{EXPECTED_TRAIL_EMOJI.get(av, '')} {av}` with the artifact's "
                  f"`evidence`/`source` fields. You may NOT silently overwrite the artifact's verdict in the trail; "
                  f"if you believe it's wrong, render it as recorded and dispute it in a follow-up issue."),
        ))
    return violations


_WEBSEARCH_QUERY_RE = re.compile(r'WebSearch ran query\s+"([^"]+)"', re.IGNORECASE)


def check_pass3_evidence_faithful(ctx: Context) -> list[Violation]:
    """Schema v8: for each `route: pass3` verdict in `.verified-claims.json`
    whose `source` records a `WebSearch ran query "<q>"` pointer, the matching
    🔍 Verification trail entry must quote the *same* query — the trail can't
    attribute a search the verifier didn't run (a Pass 3 verdict citing a query
    that didn't actually produce the cited evidence). Skipped in local mode."""
    verdicts = ctx.verified_claims
    if not verdicts:
        return []
    trail_entries = _trail_entries_with_word(ctx.body)
    violations: list[Violation] = []
    for v in verdicts:
        if not isinstance(v, dict) or v.get("route") != "pass3":
            continue
        src = str(v.get("source") or "")
        qm = _WEBSEARCH_QUERY_RE.search(src)
        if not qm:
            continue  # no recorded query — nothing to cross-check
        artifact_q = qm.group(1).strip().lower()
        claim_ranges = _parse_line_ranges(str(v.get("line_range") or ""))
        if not claim_ranges:
            continue
        overlapping = [raw for rngs, _w, raw in trail_entries if _ranges_overlap(claim_ranges, rngs)]
        if not overlapping:
            continue  # missing-entry case is carried by candidate-claims-coverage / verified-claims-trail-faithful
        if any((tm := _WEBSEARCH_QUERY_RE.search(raw)) and tm.group(1).strip().lower() == artifact_q for raw in overlapping):
            continue
        trail_qs = [m.group(1) for raw in overlapping for m in [_WEBSEARCH_QUERY_RE.search(raw)] if m]
        lr = str(v.get("line_range") or "<verified claim>")
        violations.append(Violation(
            rule_id="pass-3-evidence-faithful",
            line_ref=lr,
            expected=f"the 🔍 Verification trail entry for {lr} quotes the Pass 3 search query the verifier ran: `\"{qm.group(1)}\"`",
            actual=(f"trail entry quotes {trail_qs}" if trail_qs else "trail entry quotes no search query"),
            hint=f"`.verified-claims.json` records the Pass 3 query as `\"{qm.group(1)}\"` for this claim. Copy the `source` pointer from the artifact verbatim — the trail must cite the search the verifier actually ran.",
        ))
    return violations


def check_editorial_balance_counts(ctx: Context) -> list[Violation]:
    """Editorial balance numbers (mean/median/std/outliers) match what's actually in the diff.

    Computed from the PR diff's blog markdown. Compares model-rendered numbers
    against re-computation. Only runs on blog PRs with the section present.

    When the workflow's `editorial-balance-detect.py` pre-step ran (i.e.
    `ctx.editorial_balance is not None`), the artifact is the deterministic
    source of truth and `editorial-balance-counts-faithful` is the authority —
    skip this re-computation (the two scripts count section length differently:
    `editorial-balance-detect.py` strips frontmatter and counts non-blank body
    lines per section, while the chunk-split recompute below counts every line
    in the post-`## ` chunk; comparing them was a pre-artifact safety net that
    now just produces false positives). This rule still fires on a local
    invocation with no artifact present.
    """
    if not ctx.is_blog:
        return []
    if ctx.editorial_balance is not None:
        return []
    span = find_section(ctx.body, "📊 Editorial balance")
    if span is None:
        return []
    start, end = span
    section = "\n".join(ctx.body_lines[start:end])
    # If the section is the explicit-empty form, skip.
    if "Single-subject post" in section or "balance check N/A" in section:
        return []

    # Pull the model's claimed `<N> H2 sections (mean <X> lines, median <Y>, std <Z>)`.
    m = re.search(
        r"(\d+)\s+H2\s+sections\s*\(mean\s+([\d.]+)\s+lines,\s*median\s+([\d.]+),\s*std\s+([\d.]+)\)",
        section,
    )
    if not m:
        return []  # different format — covered by other rules

    claimed_n = int(m.group(1))
    claimed_mean = float(m.group(2))
    claimed_median = float(m.group(3))
    claimed_std = float(m.group(4))

    # Recompute from the PR's blog markdown files.
    blog_files = [f for f in ctx.diff_files if f.startswith("content/blog/") and f.endswith(".md")]
    if not blog_files:
        return []

    section_lengths: list[int] = []
    for rel in blog_files:
        path = ctx.repo_root / rel
        if not path.exists():
            continue
        text = path.read_text(errors="replace")
        # Split on H2 headings.
        chunks = re.split(r"^##\s+", text, flags=re.MULTILINE)
        # First chunk is preamble, skip.
        for chunk in chunks[1:]:
            section_lengths.append(len(chunk.splitlines()))

    if not section_lengths:
        return []

    actual_n = len(section_lengths)
    actual_mean = round(statistics.mean(section_lengths), 1)
    actual_median = round(statistics.median(section_lengths), 1)
    actual_std = round(statistics.pstdev(section_lengths), 1) if len(section_lengths) > 1 else 0.0

    violations: list[Violation] = []
    # Allow ±10% tolerance on continuous stats (the model rounds differently).
    def diverges(a: float, b: float, tol: float = 0.10) -> bool:
        if a == b:
            return False
        return abs(a - b) > max(tol * max(abs(a), abs(b)), 0.5)

    if claimed_n != actual_n:
        violations.append(Violation(
            rule_id="editorial-balance-section-count",
            line_ref="<### 📊 Editorial balance>",
            expected=f"{actual_n} H2 sections (computed from PR diff)",
            actual=f"{claimed_n} H2 sections claimed",
            hint=f"Recount the H2 sections in the blog post(s) — actual is {actual_n}.",
        ))
    if diverges(claimed_mean, actual_mean):
        violations.append(Violation(
            rule_id="editorial-balance-mean",
            line_ref="<### 📊 Editorial balance>",
            expected=f"mean = {actual_mean}",
            actual=f"mean = {claimed_mean}",
            hint=f"Recompute the mean section length from the PR's blog markdown — actual is {actual_mean} lines.",
        ))
    if diverges(claimed_median, actual_median):
        violations.append(Violation(
            rule_id="editorial-balance-median",
            line_ref="<### 📊 Editorial balance>",
            expected=f"median = {actual_median}",
            actual=f"median = {claimed_median}",
            hint=f"Recompute the median section length — actual is {actual_median} lines.",
        ))
    if diverges(claimed_std, actual_std):
        violations.append(Violation(
            rule_id="editorial-balance-std",
            line_ref="<### 📊 Editorial balance>",
            expected=f"std = {actual_std}",
            actual=f"std = {claimed_std}",
            hint=f"Recompute the section-length standard deviation — actual is {actual_std}.",
        ))
    return violations


def check_editorial_balance_counts_faithful(ctx: Context) -> list[Violation]:
    """Tier 1 faithful counts: rendered section-depth stats match the JSON pre-step.

    Schema v5 companion to `editorial-balance-counts`. The latter recomputes
    stats from the diff at validate time; this rule reads them from
    `.editorial-balance.json` (the workflow pre-step's deterministic source
    of truth). When both agree, both pass; when they diverge, the model has
    drifted from script-computed Tier 1 numbers (the rule the workflow's
    pre-step authored) and the rendered section is unfaithful.

    Skipped when:
      - `.editorial-balance.json` is missing (local mode, non-blog PR).
      - JSON has `trigger=null` AND the rendered section is the empty form.
      - JSON has empty `files` list (no analyzable blog markdown in diff).

    Tier 2 fields (entity counts, FAQ steering ratios) stay model-computed
    and are NOT validated by this rule -- the deterministic floor only
    covers the script's outputs.
    """
    eb = ctx.editorial_balance
    if eb is None:
        return []
    files = eb.get("files") or []
    trigger = eb.get("trigger")

    span = find_section(ctx.body, "📊 Editorial balance")
    if span is None:
        # Mandatory-h3-order rule covers absence on blog PRs; nothing to check here.
        return []
    start, end = span
    section = "\n".join(ctx.body_lines[start:end])
    is_empty_form = ("Single-subject post" in section
                     or "balance check N/A" in section)

    if trigger is None:
        if is_empty_form:
            return []
        return [Violation(
            rule_id="editorial-balance-counts-faithful",
            line_ref="<### 📊 Editorial balance>",
            expected="empty form (`_Single-subject post; balance check N/A._`) when `.editorial-balance.json` reports `trigger=null`",
            actual="rich form rendered despite null trigger",
            hint="The Tier 1 detector found no listicle / FAQ trigger in the PR-changed blog markdown. Render the empty form per `docs-review:references:output-format` §Editorial balance, or override Tier 3 (don't-flag exception) explicitly in the rendered section.",
        )]

    # Trigger fired in the JSON; rich form expected.
    if is_empty_form:
        return [Violation(
            rule_id="editorial-balance-counts-faithful",
            line_ref="<### 📊 Editorial balance>",
            expected=f"rich form rendered (`.editorial-balance.json` reports trigger=`{trigger}`)",
            actual="empty form rendered",
            hint=f"The Tier 1 detector found a {trigger} trigger in the PR-changed blog markdown. Render the rich form with section-depth stats, vendor mentions, and threshold flags per `docs-review:references:output-format` §Editorial balance.",
        )]

    if not files:
        return []

    # Aggregate the JSON's section-depth stats (single file: use as-is;
    # multiple files: take the file with the trigger fired, falling back to
    # the first file with non-empty sections).
    target = next((f for f in files if f.get("trigger_local")), None)
    if target is None:
        target = next((f for f in files if f.get("sections")), None)
    if target is None:
        return []

    json_n = len(target.get("sections") or [])
    json_stats = target.get("stats") or {}
    json_mean = json_stats.get("mean")
    json_median = json_stats.get("median")
    json_std = json_stats.get("std")
    json_outliers = target.get("outliers") or []

    m = re.search(
        r"(\d+)\s+H2\s+sections\s*\(mean\s+([\d.]+)\s+lines,\s*median\s+([\d.]+),\s*std\s+([\d.]+)\)",
        section,
    )
    if not m:
        return []  # state-format violation belongs to a separate rule

    rendered_n = int(m.group(1))
    rendered_mean = float(m.group(2))
    rendered_median = float(m.group(3))
    rendered_std = float(m.group(4))

    def diverges(a: float, b: float, tol: float = 0.10) -> bool:
        if a == b:
            return False
        return abs(a - b) > max(tol * max(abs(a), abs(b)), 0.5)

    violations: list[Violation] = []
    if rendered_n != json_n:
        violations.append(Violation(
            rule_id="editorial-balance-counts-faithful",
            line_ref="<### 📊 Editorial balance: section count>",
            expected=f"{json_n} H2 sections (per `.editorial-balance.json`)",
            actual=f"{rendered_n} H2 sections rendered",
            hint=f"Update the rendered section count to match the deterministic detector ({json_n}).",
        ))
    if json_mean is not None and diverges(rendered_mean, float(json_mean)):
        violations.append(Violation(
            rule_id="editorial-balance-counts-faithful",
            line_ref="<### 📊 Editorial balance: mean>",
            expected=f"mean = {json_mean}",
            actual=f"mean = {rendered_mean}",
            hint=f"Update the rendered mean to match the deterministic detector ({json_mean}).",
        ))
    if json_median is not None and diverges(rendered_median, float(json_median)):
        violations.append(Violation(
            rule_id="editorial-balance-counts-faithful",
            line_ref="<### 📊 Editorial balance: median>",
            expected=f"median = {json_median}",
            actual=f"median = {rendered_median}",
            hint=f"Update the rendered median to match the deterministic detector ({json_median}).",
        ))
    if json_std is not None and diverges(rendered_std, float(json_std)):
        violations.append(Violation(
            rule_id="editorial-balance-counts-faithful",
            line_ref="<### 📊 Editorial balance: std>",
            expected=f"std = {json_std}",
            actual=f"std = {rendered_std}",
            hint=f"Update the rendered std to match the deterministic detector ({json_std}).",
        ))

    # Outlier presence: each JSON outlier should be cited in the rendered
    # section by heading. Rendered outliers without a JSON counterpart aren't
    # flagged here -- the model may also list close-to-3x outliers per its
    # own judgment; that's a Tier 3 call.
    for o in json_outliers:
        h = o.get("heading", "")
        if h and h not in section:
            violations.append(Violation(
                rule_id="editorial-balance-counts-faithful",
                line_ref="<### 📊 Editorial balance: outliers>",
                expected=f"outlier `{h}` ({o.get('lines')} lines, {o.get('ratio')}× median) cited in the rendered section",
                actual="not cited",
                hint=f"Add the outlier `{h}` to the rendered Section depth bullet (the deterministic detector flagged it as ≥3× median).",
            ))
    return violations


def check_frontmatter_sweep_repeats(ctx: Context) -> list[Violation]:
    """Detect repeated factual phrasings across body / meta_desc / social.* in the diff.

    This is a heuristic helper: when the same numeric or named-source phrasing
    appears in multiple frontmatter locations, the model should have noted it in
    the Frontmatter sweep line. We flag mismatches between the model's claim
    and the actual repeats found.
    """
    if not ctx.diff_files:
        return []
    # Look only at blog markdown files (frontmatter sweep is a blog-domain check).
    blog_files = [f for f in ctx.diff_files if f.startswith("content/blog/") and f.endswith(".md")]
    if not blog_files:
        return []

    # For each file, pull body claim phrases (numbers, percentages, quoted
    # named-source text) and check whether they appear duplicated in
    # `meta_desc:` or any `social.*:` value.
    flagged_phrases: list[tuple[str, str]] = []
    NUMBER_RE = re.compile(r"\b\d{1,3}(?:[,.]\d{3})*\s*%?\b")
    for rel in blog_files:
        path = ctx.repo_root / rel
        if not path.exists():
            continue
        text = path.read_text(errors="replace")
        # Split frontmatter from body.
        if not text.startswith("---"):
            continue
        end = text.find("---", 3)
        if end == -1:
            continue
        front = text[3:end]
        body = text[end + 3:]

        meta_desc = ""
        social_blob = ""
        in_social = False
        for line in front.splitlines():
            stripped = line.strip()
            if stripped.startswith("meta_desc:"):
                meta_desc = stripped[len("meta_desc:"):].strip().strip('"\'')
                in_social = False
            elif stripped.startswith("social:"):
                in_social = True
            elif in_social and (stripped.startswith("-") or ":" in stripped):
                social_blob += " " + stripped
            elif in_social and not stripped:
                in_social = False

        body_numbers = set(NUMBER_RE.findall(body))
        for phrase in body_numbers:
            if phrase in meta_desc or phrase in social_blob:
                flagged_phrases.append((rel, phrase))

    # If we found repeats but the model's Frontmatter sweep line says "not run",
    # that's a violation.
    if not flagged_phrases:
        return []
    for line in ctx.body_lines:
        if "Frontmatter sweep" in line and "not run" in line:
            return [Violation(
                rule_id="frontmatter-sweep-missed",
                line_ref="<investigation log: Frontmatter sweep>",
                expected="Frontmatter sweep ran (factual repeats found across body / meta_desc / social.*)",
                actual="not run",
                hint=f"Re-run the Frontmatter sweep — repeated phrasing detected in: {flagged_phrases[:3]}{' ...' if len(flagged_phrases) > 3 else ''}.",
            )]
    return []


def check_temporal_triggers_in_diff(ctx: Context) -> list[Violation]:
    """If the diff contains temporal-trigger words but the model marked the sweep `not run`, flag it."""
    if not ctx.diff_text:
        return []
    diff_lower = ctx.diff_text.lower()
    found_triggers = [t for t in TEMPORAL_TRIGGERS if t in diff_lower]
    if not found_triggers:
        return []
    for line in ctx.body_lines:
        if "Temporal-trigger sweep" in line and "not run" in line:
            return [Violation(
                rule_id="temporal-triggers-missed",
                line_ref="<investigation log: Temporal-trigger sweep>",
                expected="Temporal-trigger sweep ran (triggers present in diff)",
                actual=f"not run, but diff contains: {sorted(set(found_triggers))[:5]}",
                hint="Re-run the Temporal-trigger sweep — the diff includes recency words that should be verified.",
            )]
    return []


def check_internal_link_existence(ctx: Context) -> list[Violation]:
    """Every `/docs/...` or `/blog/...` link in the body resolves to a file."""
    LINK_RE = re.compile(r"\(((?:/docs/|/blog/)[^)\s]+)\)")
    found = LINK_RE.findall(ctx.body)
    if not found:
        return []

    violations: list[Violation] = []
    seen = set()
    for href in found:
        # Skip placeholder paths the model uses in template examples.
        if "<" in href or ">" in href:
            continue
        path = href.split("#", 1)[0].split("?", 1)[0].rstrip("/")
        if path in seen:
            continue
        seen.add(path)
        if not path:
            continue
        # If the link target appears anywhere in the PR diff (added, removed, or
        # context lines), the review is echoing a link from the PR's content —
        # not authoring an invented one. A broken link inside the diff is a
        # content finding the review surfaces (Hugo build catches genuine
        # breakage), not a *review*-quality issue, so don't double-charge.
        if href in ctx.diff_text or path in ctx.diff_text:
            continue
        # Resolve under content/.
        rel = "content" + path
        candidates_rel = [f"{rel}.md", f"{rel}/_index.md", f"{rel}/index.md"]
        candidates = [ctx.repo_root / c for c in candidates_rel]
        if any(c.exists() for c in candidates):
            continue
        # Accept if a candidate file is being added by this PR's diff. Without
        # this check, the validator flags links to pages the PR itself creates.
        if any(c in ctx.diff_files_added for c in candidates_rel):
            continue
        # Cheap alias check: grep all md files under content/ for an `aliases:`
        # list entry like `- /old/path/`. The `-e` flag is required because the
        # pattern starts with `-` — without it `git grep` interprets `-` as an
        # option flag, exits 129, and the validator silently treated every
        # aliased link as missing. (Schema v13→v14 fix.)
        try:
            result = subprocess.run(
                ["git", "grep", "-l", "-e", f"- {path}", "--", "content/"],
                cwd=ctx.repo_root,
                capture_output=True, text=True, timeout=10,
            )
            if result.stdout.strip():
                continue
        except (subprocess.SubprocessError, OSError):
            pass
        violations.append(Violation(
            rule_id="internal-link-existence",
            line_ref="<body>",
            expected=f"link {href} resolves to a file or alias under content/",
            actual="no matching file or alias",
            hint=f"Either fix the link target, add an alias on the destination page, or remove the link.",
        ))
    return violations


def check_shortcode_existence(ctx: Context) -> list[Violation]:
    """Every `{{< shortcode-name >}}` resolves to a layout under layouts/shortcodes/."""
    SC_RE = re.compile(r"\{\{<\s*([a-zA-Z0-9_-]+)")
    found = set(SC_RE.findall(ctx.body))
    if not found:
        return []

    shortcodes_dir = ctx.repo_root / "layouts" / "shortcodes"
    if not shortcodes_dir.is_dir():
        return []  # repo doesn't have shortcodes — skip
    available = {p.stem for p in shortcodes_dir.glob("*.html")}
    available |= {p.stem for p in shortcodes_dir.glob("*.md")}

    violations: list[Violation] = []
    for name in sorted(found):
        if name in available:
            continue
        # Check nested directories too.
        if (shortcodes_dir / name).is_dir():
            continue
        violations.append(Violation(
            rule_id="shortcode-existence",
            line_ref="<body>",
            expected=f"shortcode `{{{{< {name} >}}}}` has a layout under layouts/shortcodes/",
            actual="no matching layout file",
            hint=f"Either fix the shortcode name or add the corresponding layout file.",
        ))
    return violations


# `<TODO: …>` placeholders the composer (`compose-review.py`) seeds into the
# draft for the reviewer to fill. Matches `<TODO:` (with or without a colon) so
# the bare `<TODO>` form is caught too.
_TODO_TOKEN_RE = re.compile(r"<TODO\b[^>]*>")

# An italic explicit-empty-form line (`_No outstanding findings…._`) that still
# carries the composer's reviewer-facing instruction text (`per ci.md §`,
# `surfaced by the composer`, a `docs-review:references:` pointer, `pre-stubbed`)
# instead of the clean reader-facing form — i.e. the reviewer left the seeded
# placeholder verbatim. Anchored on the `^_No ` opener so a *finding* about a
# PR that legitimately edits the docs-review skill (which would discuss those
# strings in prose, with backticks) never trips it.
_PLACEHOLDER_EMPTY_FORM_RE = re.compile(
    r"^\s*_No\b.*(?:per\s+ci\.md|surfaced by the composer|docs-review:references:|pre-stubbed)",
    re.IGNORECASE,
)


def check_no_placeholder_empty_form(ctx: Context) -> list[Violation]:
    """An explicit-empty-form line must be reader-facing — no leftover composer instructions.

    `compose-review.py` seeds the empty 💡 / ✅ (and the no-stubs 🚨 / ⚠️) forms
    as plain reader-facing italics (`_No pre-existing issues in touched files._`,
    `_No items resolved since the last review._`, …); a draft round where the
    reviewer left an *older* placeholder form (`_No pre-existing issues surfaced
    by the composer. Add any … per ci.md §3._`) leaks internal plumbing into the
    public pinned comment. Catch it.
    """
    violations: list[Violation] = []
    for i, line in enumerate(ctx.body_lines, start=1):
        if _PLACEHOLDER_EMPTY_FORM_RE.match(line):
            violations.append(Violation(
                rule_id="no-placeholder-empty-form",
                line_ref=f"<body line {i}>",
                expected="explicit-empty-form line is reader-facing (e.g. `_No pre-existing issues in touched files._`, `_No items resolved since the last review._`, `_No outstanding findings in this PR._`, `_No low-confidence findings._`) — no `per ci.md §`, `composer`, `docs-review:references:`, or `pre-stubbed`",
                actual=f"line {i}: {line.strip()[:120]}",
                hint="Replace the line with the clean reader-facing empty form; the 'what to add here' guidance belongs in ci.md §3, not in the published body.",
            ))
    return violations


TRIAGED_SUMMARY = "I double-checked these and realized they weren't real findings"


def check_triaged_details_wrapper(ctx: Context) -> list[Violation]:
    """📋 Triaged verifier findings keeps its collapsed `<details>` wrapper.

    `compose-review.py:render_triaged` always emits the section inside a
    `<details>` whose `<summary>` carries the line telling a reader what the
    section IS — findings the reviewer checked and concluded were verifier
    noise, not things to act on. The editorial pass then replaces the
    `_No triaged findings._` placeholder with the real `**Spurious:**` /
    `**Mis-sourced:**` bullets, and can take the wrapper out with it. The
    section then renders expanded and unexplained, so triaged NON-findings sit
    open on the page looking exactly like the real findings above them — the
    opposite of what the triage was for.

    Nothing else noticed: no rule covered this, `splicer.py`'s canonical block
    only lands when the section is missing ENTIRELY, and
    `strip-empty-triaged.py` keys on the placeholder the editorial pass just
    removed. Rare but real — 1 of 28 published reviews carrying the section
    (pulumi/docs#20781), and it came from the composer lane's own editorial
    pass, not from a re-render.

    Fires only when the section exists AND carries bullets. The section is
    optional and absent from MANDATORY_H3_SECTIONS, and an empty one belongs to
    `strip-empty-triaged.py`, not to this rule.
    """
    span = find_section(ctx.body, "📋 Triaged verifier findings")
    if span is None:
        return []
    start, end = span
    section = "\n".join(ctx.body_lines[start:end])
    if not extract_bucket_bullets(ctx.body, "📋 Triaged verifier findings"):
        return []
    if TRIAGED_SUMMARY in section and "<details>" in section:
        return []
    missing = "<summary>" if "<details>" in section else "<details> wrapper"
    return [Violation(
        rule_id="triaged-details-wrapper",
        line_ref="<### 📋 Triaged verifier findings>",
        expected=(
            "the 📋 section's bullets wrapped in `<details>` with "
            f"`<summary><em>{TRIAGED_SUMMARY} — click to expand</em></summary>`"
        ),
        actual=f"section has bullets but no {missing}",
        hint=(
            "Re-wrap the bullets: `### 📋 Triaged verifier findings`, blank line, "
            "`<details>`, `<summary><em>I double-checked these and realized they "
            "weren't real findings — click to expand</em></summary>`, blank line, the "
            "bullets, blank line, `</details>`. Keep the bullets exactly as they are — "
            "only the wrapper is missing."
        ),
    )]


def check_no_todo_tokens(ctx: Context) -> list[Violation]:
    """No `<TODO: …>` (or bare `<TODO>`) placeholder survives to the published body.

    `compose-review.py` seeds the review draft with `<TODO>` markers for the
    parts that are the reviewer's to fill (summary paragraph, confidence
    levels, fix prose, cross-sibling read count, review-history summary,
    Tier-2 editorial balance). The reviewer must replace every one before
    posting. Not surgically fixable — the fixer can't write a summary — so a
    survivor soft-floors loudly. The composer's own self-check passes
    `--skip-rule no-todo-tokens` because its draft is `<TODO>`-laden by design;
    the publish path does not skip it.
    """
    violations: list[Violation] = []
    for i, line in enumerate(ctx.body_lines, start=1):
        m = _TODO_TOKEN_RE.search(line)
        if not m:
            continue
        snippet = line.strip()
        if len(snippet) > 120:
            snippet = snippet[:117] + "..."
        violations.append(Violation(
            rule_id="no-todo-tokens",
            line_ref=f"<body line {i}>",
            expected="no `<TODO: …>` placeholder tokens in the published body",
            actual=f"line {i}: {snippet}",
            hint="The composer left a placeholder for you to fill — replace every `<TODO: …>` "
                 "(summary paragraph, review-confidence levels, fix prose / suggestion blocks, "
                 "the cross-sibling read count, the review-history one-line summary, the Tier-2 "
                 "editorial-balance counts) with the actual content before posting.",
        ))
    return violations


def _finding_paragraphs(ctx: Context, heading_substring: str) -> list[tuple[int, str]]:
    """Group a bucket section into (start_line_1indexed, paragraph) pairs.

    A paragraph starts at a column-0 `**`-prefixed line (the same shape
    extract_bucket_bullets counts) and runs to the next one or the section
    end, so annotation lines rendered under a finding (🛡️ Disputed, concede
    reasons) stay attached to it.
    """
    span = find_section(ctx.body, heading_substring)
    if span is None:
        return []
    start, end = span
    paragraphs: list[tuple[int, str]] = []
    current_start = None
    current: list[str] = []
    for i in range(start + 1, end):
        line = ctx.body_lines[i]
        if is_card_furniture(line):
            break
        if FINDING_START_RE.match(line):
            if current:
                paragraphs.append((current_start + 1, "\n".join(current)))
            current_start = i
            current = [line]
        elif current:
            current.append(line)
    if current:
        paragraphs.append((current_start + 1, "\n".join(current)))
    return paragraphs


def check_outcome_annotation_shapes(ctx: Context) -> list[Violation]:
    """Schema v18: outcome annotations must render in their canonical shapes.

    scrape-review-outcomes.py derives the weekly fixed/conceded/disputed
    telemetry (issue #20078 §3.2) from the `🛡️ **Disputed by <author> on
    YYYY-MM-DD, model held.**` line and the `concede: <reason>` annotation
    that `docs-review:references:update` Cases 1/2 prescribe. A freelanced
    shape ("author disputed this", "conceding the point") silently drops the
    finding out of those counts. Fires only when a paragraph *looks* like it
    carries the annotation (loose *_HINT_RE match) but the canonical regex
    doesn't parse it — plain findings never trip it.
    """
    violations: list[Violation] = []
    for heading in ("🚨 Outstanding", "⚠️ Low-confidence"):
        for line_no, paragraph in _finding_paragraphs(ctx, heading):
            if DISPUTED_HINT_RE.search(paragraph) and not DISPUTED_ANNOTATION_RE.search(paragraph):
                violations.append(Violation(
                    rule_id="outcome-annotation-shape",
                    line_ref=f"<body line {line_no}>",
                    expected="held-dispute annotation rendered as `🛡️ **Disputed by <author> on YYYY-MM-DD, model held.**`",
                    actual=f"paragraph mentions a dispute but the canonical annotation doesn't parse: {paragraph.strip().splitlines()[0][:120]}",
                    hint="Render the dispute annotation exactly as `docs-review:references:update` Case 2 "
                         "prescribes — `🛡️ **Disputed by <author> on YYYY-MM-DD, model held.**` on its own "
                         "line directly under the finding text. The weekly outcome telemetry "
                         "(scrape-review-outcomes.py) parses this exact shape.",
                ))
    for line_no, paragraph in _finding_paragraphs(ctx, "✅ Resolved"):
        if CONCEDE_HINT_RE.search(paragraph) and not CONCEDE_ANNOTATION_RE.search(paragraph):
            violations.append(Violation(
                rule_id="outcome-annotation-shape",
                line_ref=f"<body line {line_no}>",
                expected="concession annotated as `concede: <reason>` on the ✅ Resolved bullet",
                actual=f"bullet mentions a concession but carries no `concede:` annotation: {paragraph.strip().splitlines()[0][:120]}",
                hint="Annotate conceded findings as `concede: <reason>` per `docs-review:references:update` "
                     "Case 2 — the weekly outcome telemetry (scrape-review-outcomes.py) distinguishes "
                     "fixed from conceded findings by this token.",
            ))
    return violations


# ---- Rule registry ---------------------------------------------------------

# ---- v3 rule checks (schema v22) --------------------------------------------


def check_v3_markers(ctx: Context) -> list[Violation]:
    """Marker structure: the author card is the machine-read half.

    Each marker must sit on its own line — pinned-comment.sh strips markers
    with EOL-anchored regexes, so a concatenated marker accumulates on every
    re-upsert (v3 design review, finding 9). The author card is the SOLE
    carrier of the machine-read CLAUDE_REVIEW_HEAD; the brief shows only a
    display SHA, so a partial publish can't leave two disagreeing heads
    (finding 10).
    """
    v: list[Violation] = []

    def own_line(text: str, marker: str) -> bool:
        return any(line.strip() == marker for line in text.splitlines())

    if not own_line(ctx.body, V3_AUTHOR_MARKER):
        v.append(Violation("v3-markers", "<author>", f"`{V3_AUTHOR_MARKER}` on its own line",
                           "marker missing or sharing a line",
                           "Keep the marker lines exactly as composed — never edit, merge, or remove them."))
    if not V3_LEGACY_ALIAS_RE.search(ctx.body):
        v.append(Violation("v3-markers", "<author>", "legacy `<!-- CLAUDE_REVIEW 1/1 -->` alias on its own line",
                           "alias missing (transition-window consumers key on it)",
                           "Keep the marker lines exactly as composed — never edit, merge, or remove them."))
    if not V3_HEAD_MARKER_RE.search(ctx.body):
        v.append(Violation("v3-markers", "<author>", "`<!-- CLAUDE_REVIEW_HEAD <sha> -->` on its own line",
                           "head marker missing or malformed",
                           "Keep the marker lines exactly as composed — never edit, merge, or remove them."))
    if FOOTER_SENTINEL not in ctx.body:
        v.append(Violation("v3-markers", "<author>", "footer sentinel present",
                           f"`{FOOTER_SENTINEL}` missing",
                           "Do not remove the footer — pinned-comment.sh re-stamps from it."))
    if ctx.brief is not None:
        if not own_line(ctx.brief, V3_BRIEF_MARKER):
            v.append(Violation("v3-markers", "<brief>", f"`{V3_BRIEF_MARKER}` on its own line",
                               "marker missing or sharing a line",
                               "Keep the marker lines exactly as composed — never edit, merge, or remove them."))
        if "<!-- CLAUDE_REVIEW_HEAD" in ctx.brief:
            v.append(Violation("v3-markers", "<brief>", "brief carries NO machine-read head marker",
                               "found `<!-- CLAUDE_REVIEW_HEAD` in the brief",
                               "The author card is the sole head carrier; the brief renders a display-only sha in its heading."))
        if FOOTER_SENTINEL not in ctx.brief:
            v.append(Violation("v3-markers", "<brief>", "footer sentinel present",
                               f"`{FOOTER_SENTINEL}` missing",
                               "Do not remove the footer — pinned-comment.sh re-stamps from it."))
    return v


def check_v3_section_order(ctx: Context) -> list[Violation]:
    """Both cards render their H3 sections in skeleton order."""
    v: list[Violation] = []
    for where, text, expected in (("author", ctx.body, V3_AUTHOR_SECTIONS),
                                  ("brief", ctx.brief or "", V3_BRIEF_SECTIONS)):
        h3s = [line for line in text.splitlines() if line.startswith("### ")]
        positions = []
        # A card with nothing for the author drops 🚨 and ❓ together
        # (build-evidence.drop_empty_author_sections) — never one alone.
        pair_dropped = where == "author" and not any(
            n in h for h in h3s for n in V3_AUTHOR_DROPPABLE_PAIR)
        for name in expected:
            idx = next((i for i, h in enumerate(h3s) if name in h), None)
            if idx is None:
                if name in V3_OPTIONAL_SECTIONS:
                    continue
                if pair_dropped and name in V3_AUTHOR_DROPPABLE_PAIR:
                    continue
                v.append(Violation("v3-section-order", f"<{where}>",
                                   f"section `### {name}` present", "section missing",
                                   "Render every mandatory section in skeleton order (references/output-format.md §The v3 surface), using its explicit-empty form when there is no content."))
            else:
                positions.append((idx, name))
        if positions != sorted(positions):
            v.append(Violation("v3-section-order", f"<{where}>",
                               " → ".join(expected), " / ".join(n for _, n in positions),
                               "Reorder the sections to skeleton order (references/output-format.md §The v3 surface)."))
    return v


def check_v3_review_state(ctx: Context) -> list[Violation]:
    """The REVIEW_STATE block parses. Corrupt = hard failure: a truncated
    block silently un-answers every finding, so it must never publish."""
    rs = _review_state_mod()
    try:
        state = rs.parse_state(ctx.body)
    except ValueError as e:
        return [Violation("v3-review-state", "<author>", "REVIEW_STATE block parses",
                          str(e),
                          "Restore the `<!-- REVIEW_STATE {…} -->` line exactly as composed — the model must never edit it.")]
    if state is None:
        return [Violation("v3-review-state", "<author>", "REVIEW_STATE block present",
                          "no block found",
                          "Restore the `<!-- REVIEW_STATE {…} -->` line exactly as composed — the model must never edit it.")]
    return []


def check_v3_evidence_link(ctx: Context) -> list[Violation]:
    """Both cards link the evidence page — the token pre-publish, or the
    substituted https URL post-publish."""
    v: list[Violation] = []
    for where, text in (("author", ctx.body), ("brief", ctx.brief or "")):
        # `📎` is the pre-2026-09-25 prefix; live cards still carry it.
        evidence_lines = [line for line in text.splitlines()
                          if line.startswith(("📎 ", "**Full evidence:**"))]
        if any(V3_EVIDENCE_TOKEN in line or "https://" in line for line in evidence_lines):
            continue
        v.append(Violation("v3-evidence-link", f"<{where}>",
                           f"a `**Full evidence:**` line carrying the `{V3_EVIDENCE_TOKEN}` token or its substituted https URL",
                           "no evidence line found" if not evidence_lines else "evidence line carries no link",
                           "Keep the **Full evidence:** line as composed; the publish step substitutes the URL."))
    return v


def check_v3_finding_grammar(ctx: Context) -> list[Violation]:
    """Every top-level bullet in a finding section parses via the shared
    grammar; numbered ids are unique across both cards and never exceed the
    REVIEW_STATE high-water mark (new findings use `F?` — build-evidence.py
    assigns real ids after validation)."""
    v: list[Violation] = []
    seen: dict[str, str] = {}
    high_water = None
    try:
        state = _review_state_mod().parse_state(ctx.body)
        if state is not None:
            high_water = state.get("high_water")
    except ValueError:
        pass  # v3-review-state already fires

    sections = [("author", ctx.body, s) for s in ("🚨 Fix or disagree", "❓ Questions for you")]
    sections.append(("brief", ctx.brief or "", "⚠️ Check these before approving"))
    for where, text, heading in sections:
        for lineno, line, parsed in v3_finding_rows(text, heading):
            if parsed is None:
                # The ⚠️ section is advisory — the model may leave the
                # reviewer a plain prose bullet there (a judgment call, an
                # editorial observation) that is deliberately NOT a tracked
                # finding. Only a line that *tries* to be a finding (a `|`
                # row, or a bullet carrying an F-id or checkbox) must parse.
                # Blocking sections have no such latitude: an untracked
                # blocking row would be invisible to REVIEW_STATE and the
                # Sentinel. (First live fork battery: a legitimate ⚠️ note
                # `- **One editorial call:** …` killed the whole publish.)
                looks_like_finding = line.lstrip().startswith("|") or bool(
                    re.match(r"^\s*-\s*(\[[ x]\]|\*\*F[\d?]+\*\*)", line))
                if where == "brief" and not looks_like_finding:
                    continue
                v.append(Violation("v3-finding-grammar", f"<{where} line {lineno}>",
                                   "every finding renders as a three-column table row `| **F<n>** | `file` L<a>-<b> | <finding> |` under the header `| ID | Where | Finding |` / `|---|---|---|`",
                                   line[:120],
                                   "Edit the Finding cell in place but keep the row shape — exactly three cells: id, Where, Finding; no leading status cell. New findings are new `| **F?** | … | … |` rows; when a section's table was empty, write the composer's header `| ID | Where | Finding |` and separator `|---|---|---|` above the first row. Escape literal pipes in a cell as `\\|`. (Plain advisory bullets are allowed in ⚠️ only.)"))
                continue
            fid = parsed["id"]
            if fid == "F?":
                continue
            if fid in seen:
                v.append(Violation("v3-finding-grammar", f"<{where} line {lineno}>",
                                   f"finding id {fid} appears once across both cards",
                                   f"duplicate (also in {seen[fid]})",
                                   "Ids are assigned by the composer/build-evidence — never copy one onto a new row; use `**F?**` for additions."))
            seen[fid] = f"{where} §{heading}"
            if isinstance(high_water, int) and int(fid[1:]) > high_water:
                v.append(Violation("v3-finding-grammar", f"<{where} line {lineno}>",
                                   f"numbered ids stay ≤ the REVIEW_STATE high-water mark ({high_water})",
                                   f"{fid} exceeds it",
                                   "Never invent an id — a finding you are adding is `**F?**`; build-evidence.py numbers it."))
    return v


_V3_DETAIL_HEADING_RE = re.compile(r"^#### (F\d+|F\?) · Do this\s*$", re.MULTILINE)


def _v3_detail_blocks(text: str) -> list[tuple[str, str]]:
    """(id, block body) per `#### F<n> · Do this` block, fence-aware."""
    blocks: list[tuple[str, str]] = []
    cur = None
    body: list[str] = []
    fenced = False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
            if cur is not None:
                body.append(line)
            continue
        if fenced:
            if cur is not None:
                body.append(line)
            continue
        m = _V3_DETAIL_HEADING_RE.match(line)
        if m:
            if cur is not None:
                blocks.append((cur, "\n".join(body)))
            cur, body = m.group(1), []
            continue
        if cur is not None and (line.startswith("### ") or line.startswith("#### ")
                                or line.startswith("<!-- REVIEW_STATE")
                                or line.startswith("<sub>") or line.startswith(("📎 ", "**Full evidence:**"))):
            blocks.append((cur, "\n".join(body)))
            cur, body = None, []
            continue
        if cur is not None:
            body.append(line)
    if cur is not None:
        blocks.append((cur, "\n".join(body)))
    return blocks


def check_v3_detail_blocks(ctx: Context) -> list[Violation]:
    """Author-card `#### F<n> · Do this` blocks pair 1:1 with open 🚨/❓ rows:
    no orphan blocks, no `F?` blocks, exactly one `**Fix:**` line per block
    (the one-required-action contract from the 2026-09-01 persona pass), and —
    when the composer's evidence base is at hand — no blocking finding left
    without its block. The brief carries no detail blocks."""
    v: list[Violation] = []
    open_ids: set[str] = set()
    rewritten_ids: set[str] = set()
    for _, _, p in (v3_finding_rows(ctx.body, "🚨 Fix or disagree")
                    + v3_finding_rows(ctx.body, "❓ Questions for you")):
        if not p or p["id"] == "F?":
            continue
        # A row the model rewrote as **Spurious:** / **Mis-sourced:** /
        # **Pre-existing:** is dispositioned: build-evidence files it off the
        # card and drops its block, so it neither needs nor forbids one
        # (first fresh v1 after a fix push demanded blocks for two
        # dispositioned rows — fork PR 242, 2026-09-01).
        if _V3_REWRITTEN_RE.match(p["body"]):
            rewritten_ids.add(p["id"])
        else:
            open_ids.add(p["id"])
    seen: set[str] = set()
    for bid, body in _v3_detail_blocks(ctx.body):
        if bid == "F?":
            v.append(Violation("v3-detail-blocks", "<author>",
                               "detail blocks only for numbered ids",
                               "`#### F? · Do this` block found",
                               "A model-added F? row gets NO detail block — keep its Finding cell terse; ids are assigned by build-evidence.py."))
            continue
        if bid in seen:
            v.append(Violation("v3-detail-blocks", f"<{bid}>",
                               "one detail block per finding", "duplicate block",
                               "Merge the two blocks into one."))
        seen.add(bid)
        if bid not in open_ids and bid not in rewritten_ids:
            v.append(Violation("v3-detail-blocks", f"<{bid}>",
                               "every detail block pairs with an open 🚨/❓ row",
                               f"block for {bid} has no open row",
                               "A block never outlives its finding — when a row resolves or is dispositioned, delete its block too."))
        # The label lines are bullets since 2026-09-11 (`- **Fix:** …`); the
        # unbulleted form is still accepted for cards rendered before that.
        n_fix = sum(1 for line in body.splitlines()
                    if line.startswith("**Fix:**") or line.startswith("- **Fix:**"))
        if n_fix != 1:
            v.append(Violation("v3-detail-blocks", f"<{bid}>",
                               "exactly one `**Fix:**` line per block (one required action)",
                               f"{n_fix} found",
                               "State ONE required action first; label an alternative \"**If you'd rather keep it:**\" instead of a second **Fix:**."))
    if ctx.evidence_base is not None:
        for f in ctx.evidence_base.get("findings", []):
            if f.get("bucket") in ("outstanding", "author-answer") and \
                    f.get("id") in open_ids and f.get("id") not in seen:
                v.append(Violation("v3-detail-blocks", f"<{f['id']}>",
                                   "every open blocking finding keeps its `#### F<n> · Do this` block",
                                   "block missing",
                                   "Fill the composed scaffold (the Line (verbatim) / Why / Fix bullets) — don't delete it."))
    if ctx.brief and _v3_detail_blocks(ctx.brief):
        v.append(Violation("v3-detail-blocks", "<brief>",
                           "the reviewer brief carries no detail blocks",
                           "`#### F<n> · Do this` block on the brief",
                           "Detail blocks live under the author card's tables only; keep ⚠️ cells terse."))
    return v


def _v3_demoted_ids(ctx: Context) -> set[str]:
    """Base findings composed as blocking that now sit in the brief's ⚠️ list
    under the readthrough exception (compose-review.v3_may_demote)."""
    base = ctx.evidence_base
    if base is None or not ctx.brief:
        return set()
    in_brief = {p["id"] for _, _, p in
                v3_finding_rows(ctx.brief, "⚠️ Check these before approving") if p}
    may_demote = _compose_mod().v3_may_demote
    return {f.get("id") for f in base.get("findings", [])
            if f.get("id") in in_brief
            and f.get("bucket") in ("outstanding", "author-answer")
            and may_demote(f)}


def check_v3_blocking_count(ctx: Context) -> list[Violation]:
    """The author header's `(N blocking)` is a sanity floor: it must equal the
    🚨+❓ row count, either counting `F?` additions or not (the model adds
    rows without touching the header; build-evidence.py recomputes it)."""
    m = V3_AUTHOR_HEADER_RE.search(ctx.body)
    if not m:
        return [Violation("v3-blocking-count", "<author>",
                          "header `## Author action guide vN — N item(s) block merge` or `## Author action guide vN — nothing blocks merge`",
                          (ctx.body_lines[3] if len(ctx.body_lines) > 3 else "<missing>")[:120],
                          "Keep the composed header shape; only build-evidence.py recomputes the count.")]
    rows = (v3_finding_rows(ctx.body, "🚨 Fix or disagree")
            + v3_finding_rows(ctx.body, "❓ Questions for you"))
    # Blocking = rows without a REVIEW_STATE disposition and not rewritten
    # in place (Spurious/…). A card another run published between this run's
    # fetch and publish can leave a row in ❓ carrying a disposition;
    # build-evidence/apply-update count it as answered, and this rule must
    # agree (fork PR 242, 2026-09-01: a held dispute failed publish here).
    try:
        state = _review_state_mod().parse_state(ctx.body) or {}
    except ValueError:
        state = {}
    answered = {fid for fid, e in (state.get("findings") or {}).items() if isinstance(e, dict)}

    def _open(p: dict | None) -> bool:
        return bool(p) and p["id"] not in answered

    def _blocking(p: dict | None) -> bool:
        return _open(p) and not _V3_REWRITTEN_RE.match(p["body"])

    # Two counts are legal, because the header is recomputed AFTER this
    # rule runs. The model is told never to hand-edit it: a row it rewrites
    # in place as Spurious/Mis-sourced/Pre-existing therefore still shows in
    # the composer's count on the draft (build-evidence.py files the rewrite
    # and recomputes the header before publish), while the published body
    # the update lane re-validates already carries the recomputed,
    # rewrite-excluded count. Accepting only the latter refused every review
    # that dismissed a finding in place (pulumi/docs#21372, 2026-09-03: one
    # 🚨 row rewritten Spurious, header still "1 item", review:error).
    total = sum(1 for _, _, p in rows if _blocking(p) or p is None)
    numbered = sum(1 for _, _, p in rows if _blocking(p) and p["id"] != "F?")
    composed_total = sum(1 for _, _, p in rows if _open(p) or p is None)
    composed_numbered = sum(1 for _, _, p in rows if _open(p) and p["id"] != "F?")
    stated = int(m.group(1)) if m.group(1) else 0
    # A readthrough stub the model moved to the brief's ⚠️ list (the one legal
    # demotion — compose-review.v3_may_demote) has left these rows but is
    # still in the composer's untouched header, so the composed counts are
    # also legal with those rows added back.
    moved = _v3_demoted_ids(ctx)
    legal = {total, numbered, composed_total, composed_numbered,
             composed_total + len(moved), composed_numbered + len(moved)}
    if stated not in legal:
        return [Violation("v3-blocking-count", "<author header>",
                          f"(N blocking) matches the open 🚨+❓ row count ({numbered} composed, {total} with additions; "
                          f"dispositioned rows excluded; rewritten rows may count either way: {composed_numbered}/{composed_total})",
                          f"header says {stated}",
                          "Don't hand-edit the count; if you removed a row, disposition it instead (Spurious/Mis-sourced/Pre-existing rewrite) — build-evidence.py recomputes the header.")]
    return []


def check_v3_bucket_split_faithful(ctx: Context) -> list[Violation]:
    """Promote-only against the composer's evidence base: a base finding may
    move up (reviewer-check → author-answer → outstanding), never down (the
    one exception: a readthrough stub, whose TODO tells the model to bucket
    by reader impact — compose-review.v3_may_demote), and
    may not vanish — it is either in a bucket, rewritten in place with a
    disposition label, or referenced elsewhere (✅ Resolved). Mirrors
    compose-review.split_v3_buckets: `unverifiable` → ❓ (⚠️ in a blog post),
    everything else low-confidence → ⚠️ (and a private-source unverifiable, which
    split_private_source_checks composes in ⚠️ — the base records that
    bucket, so promote-only holds without a special case)."""
    base = ctx.evidence_base
    if base is None:
        return []
    where_of: dict[str, str] = {}
    for text, heading, bucket in (
        (ctx.body, "🚨 Fix or disagree", "outstanding"),
        (ctx.body, "❓ Questions for you", "author-answer"),
        (ctx.brief or "", "⚠️ Check these before approving", "reviewer-check"),
    ):
        for _, _, parsed in v3_finding_rows(text, heading):
            if parsed and parsed["id"] != "F?":
                where_of[parsed["id"]] = bucket
    v: list[Violation] = []
    # The brief's composer-owned "Waiting on the author" table mirrors every
    # open blocking id (`**F<n>**` rows), so it must not count as a
    # "reference" — otherwise a finding deleted from the author card still
    # looks present and the vanished check goes blind.
    brief_wo_waiting = re.sub(
        r"<!-- AUTHOR_STATE_BEGIN -->.*?<!-- AUTHOR_STATE_END -->",
        "", ctx.brief or "", flags=re.DOTALL)
    both = ctx.body + "\n" + brief_wo_waiting
    for f in base.get("findings", []):
        fid, base_bucket = f.get("id"), f.get("bucket")
        if base_bucket not in V3_BUCKET_RANK:
            continue  # preexisting lives on the evidence page only
        now = where_of.get(fid)
        if now is None:
            if f"**{fid}**" in both:
                continue  # rewritten in place or referenced in ✅ Resolved
            v.append(Violation("bucket-split-faithful", f"<{fid}>",
                               f"base finding {fid} ({base_bucket}) present, rewritten, or referenced",
                               "finding vanished from both cards",
                               "Never delete a finding — disposition it: fix, promote, or rewrite its body as `**Spurious:**` / `**Mis-sourced:**` / `**Pre-existing:**` with a reason."))
        elif V3_BUCKET_RANK[now] < V3_BUCKET_RANK[base_bucket]:
            if _compose_mod().v3_may_demote(f):
                continue  # readthrough stub, bucketed by reader impact as its TODO says
            v.append(Violation("bucket-split-faithful", f"<{fid}>",
                               f"{fid} at or above its composed bucket `{base_bucket}`",
                               f"demoted to `{now}`",
                               "The split is promote-only (⚠️ → ❓ → 🚨). To argue a finding down, rewrite it as `**Spurious:** <reason>` — demotion by moving the row is not allowed."))
    return v


RULES = [
    {
        "id": "count-table",
        "desc": "Bucket-count table numbers match actual bullet count in each section; advisory style findings are excluded from ⚠️, [style-blocker] bullets count in 🚨.",
        "hint": "Recount bullets in each section (advisory style bullets under #### Style suggestions are uncounted) and update the table number row.",
        "check": check_count_table_matches_bullets,
    },
    {
        "id": "investigation-log",
        "desc": "8 mandatory investigation-log bullets present in order, each in a recognized state format.",
        "hint": "Render all 8 bullets in spec order with `X of Y`, `ran ...`, or `not run (...)` states.",
        "check": check_investigation_log_bullets,
    },
    {
        "id": "cross-sibling-math",
        "desc": "Cross-sibling reads line: count of named-read equals X; named + skipped equals Y.",
        "hint": "Either fix X/Y to match the listed siblings, or list every read/skipped sibling explicitly.",
        "check": check_cross_sibling_math,
    },
    {
        "id": "style-blocker-provenance",
        "desc": "Every [style-blocker] bullet in 🚨 traces to a blocker entry in .vale-findings.json (the marker exempts trail-matching, so it must not be forgeable).",
        "hint": "Do not author [style-blocker] bullets — that marker is composer-only. Render reviewer-found issues as normal **[L…]** bullets with a trail record.",
        "check": check_style_blocker_provenance,
        "surfaces": ("v2", "v3"),
    },
    {
        "id": "style-advisory-provenance",
        "desc": "On a composed v3 draft, advisory `[style]` bullets trace to .vale-findings.json; model-found ones are tagged `[nit]` (v3-only).",
        "hint": "Tag a bullet you found yourself `[nit]`, not `[style]` — `[style]` asserts Vale produced it.",
        "check": check_style_advisory_provenance,
        "surfaces": ("v2", "v3"),
    },
    {
        "id": "style-render-mode",
        "desc": "Style suggestions render expanded, never hidden behind a <details> block.",
        "hint": "Render advisory style suggestions expanded — remove the <details> wrapper and group them under an `##### <path>` H5 heading per file.",
        "check": check_style_render_mode,
        "surfaces": ("v2", "v3"),
    },
    {
        "id": "mandatory-h3-order",
        "desc": "Mandatory H3 sections present in spec order (output-format.md L81).",
        "hint": "Render every mandatory H3 in order, using the explicit-empty form when content is absent.",
        "check": check_mandatory_h3_order,
    },
    {
        "id": "external-claim-state-format",
        "desc": "Investigation-log External claim verification bullet uses canonical `X of Y claims verified` state form.",
        "hint": "Render the bullet as `X of Y claims verified (N unverifiable, M contradicted) · ...` or `not run (<reason>)`. Compaction is not permitted.",
        "check": check_external_claim_state_format,
    },
    {
        "id": "external-claim-dispatch-metadata",
        "desc": "Investigation-log External claim verification line includes the extraction-specialists tail.",
        "hint": "Append `· N specialists (numerical, cross-reference, capability, framing); K cross-specialist corroborations` to the bullet.",
        "check": check_external_claim_dispatch_metadata,
    },
    {
        "id": "external-claim-routed-metadata",
        "desc": "Investigation-log External claim verification line includes the routed-verification tail.",
        "hint": "Append `· routed: I inline, P Pass 1, F Pass 2` to the bullet (counts must sum to Y).",
        "check": check_external_claim_routed_metadata,
    },
    {
        "id": "external-claim-pass2-outcome",
        "desc": "Investigation-log Pass 2 segment carries `(verified V, contradicted C, unverifiable U)` attribution when F > 0; V+C+U=F.",
        "hint": "Append `(verified V, contradicted C, unverifiable U)` after `F Pass 2` when F > 0; omit when F = 0.",
        "check": check_external_claim_pass2_outcome,
    },
    {
        "id": "external-claim-pass3-outcome",
        "desc": "Schema v5: Investigation-log Pass 3 segment carries `(verified V, contradicted C, unverifiable U)` attribution when S > 0; V+C+U=S.",
        "hint": "Append `(verified V, contradicted C, unverifiable U)` after `S Pass 3` when S > 0; omit when S = 0.",
        "check": check_external_claim_pass3_outcome,
    },
    {
        "id": "pass-2-fetch-faithfulness",
        "desc": "Pass 2 faithfulness: routed-metadata Pass 2 count > 0 requires non-empty `.fetched-urls.json` (v5); plus (v8) every `route: pass2` verdict in `.verified-claims.json` must cite a fetched URL and a `verified` pass2 verdict requires that URL's status to be 2xx (a 404'd citation can't verify a claim).",
        "hint": "Re-route the unrouted external-public claims to Pass 3 and set Pass 2 count to 0; for a `verified` pass2 verdict against a non-2xx URL, render the trail verdict as `❌ contradicted (cited URL returns HTTP <status>)` — and fix the verify-claims pre-step if it recorded the bad verdict.",
        "check": check_pass2_fetch_faithfulness,
    },
    {
        "id": "pass-3-dispatch-mandate",
        "desc": "Schema v5: external-public claims without URLs (`.fetched-urls.json` empty) must route to Pass 3 (S > 0) instead of being silently absorbed into Inline / Pass 1.",
        "hint": "Add `, N Pass 3` to the routed-metadata segment with WebSearch + WebFetch dispatches per claim; Pass 3 is mandatory for external-public claims that lack URLs in the diff.",
        "check": check_pass3_dispatch_mandate,
    },
    {
        "id": "pass-3-unverifiable-evidence",
        "desc": "Schema v5: Pass 3 ⚠️ unverifiable verdicts must carry a search-was-run negative-evidence pointer in the trail entry.",
        "hint": "For each Pass 3 ⚠️ unverifiable verdict, append `WebSearch ran query \"<phrase>\"; top N results didn't address the claim` (or equivalent search-was-run pointer) to the trail entry.",
        "check": check_pass3_unverifiable_evidence,
    },
    {
        "id": "pass-3-evidence-faithful",
        "desc": "Schema v8: a `route: pass3` verdict in `.verified-claims.json` whose `source` records `WebSearch ran query \"<q>\"` requires the matching 🔍 trail entry to quote the same query — the trail can't attribute a search the verifier didn't run.",
        "hint": "Copy the `source` pointer from `.verified-claims.json` verbatim into the trail entry for the claim.",
        "check": check_pass3_evidence_faithful,
    },
    {
        "id": "verified-claims-trail-faithful",
        "desc": "Schema v8: the 🔍 Verification trail's verdict word for a claim must not contradict `.verified-claims.json`'s verdict (matched by line-range overlap) in the dangerous direction — the trail hiding a `contradicted`/`mismatch`/`unverifiable` the verify-claims pre-step recorded, or inventing a `contradicted`/`mismatch` the verifier didn't find.",
        "hint": "Render each trail line with the verdict + `evidence`/`source` from `.verified-claims.json` (per-verdict emoji: ✅ `verified` · 🤝 `matches` · ➖ `not-a-claim` · 🤷 `unverifiable` · ❌ `contradicted` · ⚔️ `mismatch` · 🌀 `framing-drift`). Don't overwrite the artifact's verdict; if you dispute it, render it as recorded and open a follow-up issue.",
        "check": check_verified_claims_trail_faithful,
    },
    {
        "id": "pulumi-internal-trail-provenance",
        "desc": "Schema v6: trail entries must cite canonical-source paths; `gh api repos/.../issues|pulls` and recursive `tree?recursive=...` queries are exploration not verification.",
        "hint": "Per the canonical-source playbook in `docs-review:references:fact-check` §Inline lane → \"Canonical sources for pulumi-internal verification\", verify against `data/docs_menu_sections.yml` (menu), `static/programs/<name>-<lang>/` (example programs), nearest sibling under `content/docs/<closest>/`, or `pulumi/pulumi-<provider>` (schema). Shrug rule: if 3 targeted reads don't close the claim, mark `ambiguous` and route to Pass 1.",
        "check": check_pulumi_internal_trail_provenance,
    },
    {
        "id": "frontmatter-locations",
        "desc": "Frontmatter-sweep listed locations exist in PR diff.",
        "hint": "Restrict the frontmatter sweep to files actually changed in this PR.",
        "check": check_frontmatter_locations_in_diff,
    },
    {
        "id": "trail-bucket-consistency",
        "desc": "Every bucket bullet has [L<a>-<b>] prefix matching a trail record (relaxed: trail-match half skipped when the trail is the explicit-empty form). Every `contradicted`/`mismatch` trail verdict surfaces in 🚨 Outstanding (v8: keyed on the verdict word, not the emoji). Trail lines render the per-verdict emoji (`trail-per-verdict-emoji` nudge for legacy ✅/⚠️/🚨 forms) and a canonical verdict word (`trail-canonical-verdict-word` flags a freelanced token like `source-mismatch` / `author-authored` — v9).",
        "hint": "Add the line-range prefix to bucket bullets; promote `contradicted`/`mismatch` trail verdicts to 🚨 Outstanding without relitigation; render `<per-verdict emoji> <canonical word>` on each trail line — the word is EXACTLY one of ✅ `verified` · 🤝 `matches` · ➖ `not-a-claim` · 🤷 `unverifiable` · ❌ `contradicted` · ⚔️ `mismatch` · 🌀 `framing-drift`; never invent variants.",
        "check": check_trail_bucket_consistency,
    },
    {
        "id": "candidate-claims-coverage",
        "desc": "Schema v7: every entry in `.candidate-claims.json` (the merged claim-extraction floor: regex ∪ two Sonnet passes) has a 🔍 Verification trail record overlapping its line range — the review may add claims, may not silently drop one.",
        "hint": "For each uncovered candidate claim, add a 🔍 Verification trail line `- L… \"<claim>\" → <emoji> <verdict>`. If the candidate is a regex-layer false positive (git metadata, Dockerfile-comment tag, faithful description of the author's own design — see `docs-review:references:claim-extraction`), record `➖ not-a-claim — <reason>` so the demotion is traced.",
        "check": check_candidate_claims_coverage,
    },
    {
        "id": "editorial-stances-coverage",
        "desc": "Schema v21: the `#### Editorial stances introduced by this PR` list under ⚠️ matches `.candidate-claims.json`'s `stances` (positioning/comparison records the verifier never sees) both ways, and its rows carry no verdict.",
        "hint": "One `- L<n> `<file>` — *\"<text>\"* — <positioning|comparison>` bullet per stance record, no verdict emoji or word; drop any bullet the artifact doesn't back.",
        "check": check_editorial_stances_coverage,
        # v3 (schema v22): the block lives on the brief, under ⚠️ Check these.
        "surfaces": ("v2", "v3"),
    },
    {
        "id": "editorial-balance-counts",
        "desc": "Editorial balance section count + mean/median/std match values computed from the PR diff.",
        "hint": "Recompute the H2-section stats from the blog markdown; update the rendered values.",
        "check": check_editorial_balance_counts,
    },
    {
        "id": "editorial-balance-counts-faithful",
        "desc": "Schema v5: rendered Editorial balance section's Tier 1 stats (count, mean, median, std, outliers, trigger / empty-form selection) match `.editorial-balance.json` written by the workflow's `editorial-balance-detect.py` pre-step.",
        "hint": "Source Tier 1 fields (trigger, section count, mean/median/std, outliers) from `.editorial-balance.json`; render the rich vs empty form per the JSON's `trigger` field. Tier 2 fields (entity counts, FAQ steering) remain model-computed.",
        "check": check_editorial_balance_counts_faithful,
    },
    {
        "id": "frontmatter-sweep-repeats",
        "desc": "Frontmatter sweep finds repeats across body / meta_desc / social.* — flag if the model reported `not run`.",
        "hint": "Re-run the frontmatter sweep when factual repeats are present.",
        "check": check_frontmatter_sweep_repeats,
    },
    {
        "id": "temporal-triggers",
        "desc": "Temporal-trigger words present in diff but model said sweep `not run`.",
        "hint": "Run the Temporal-trigger sweep when recency words are in the diff.",
        "check": check_temporal_triggers_in_diff,
    },
    {
        "id": "internal-link-existence",
        "desc": "Every internal /docs/... or /blog/... link resolves to a file or alias under content/.",
        "hint": "Fix the link target, add an alias on the destination page, or remove the link.",
        "check": check_internal_link_existence,
        "surfaces": ("v2", "v3"),
        "brief_too": True,
    },
    {
        "id": "shortcode-existence",
        "desc": "Every {{< shortcode >}} resolves to a layout under layouts/shortcodes/.",
        "hint": "Fix the shortcode name or add the corresponding layout file.",
        "check": check_shortcode_existence,
        "surfaces": ("v2", "v3"),
        "brief_too": True,
    },
    {
        "id": "no-todo-tokens",
        "desc": "Schema v10: no `<TODO: …>` (or bare `<TODO>`) placeholder from compose-review.py's draft survives to the published body.",
        "hint": "Replace every `<TODO: …>` (summary paragraph, confidence levels, fix prose, cross-sibling count, review-history summary, Tier-2 editorial balance) with actual content. The composer's self-check passes `--skip-rule no-todo-tokens`; the publish path does not.",
        "check": check_no_todo_tokens,
        "surfaces": ("v2", "v3"),
        "brief_too": True,
    },
    {
        "id": "outcome-annotation-shape",
        "desc": "Schema v18: re-entrant outcome annotations render in their canonical, machine-scraped shapes — `🛡️ **Disputed by <author> on YYYY-MM-DD, model held.**` under a held finding; `concede: <reason>` on a conceded ✅ Resolved bullet. Fires only when a paragraph looks like it carries the annotation but the canonical form doesn't parse.",
        "hint": "Render dispute/concession annotations exactly per `docs-review:references:update` Case 2: `🛡️ **Disputed by <author> on YYYY-MM-DD, model held.**` on its own line under the held finding, `concede: <reason>` on the conceded ✅ Resolved bullet. scrape-review-outcomes.py keys the weekly outcome telemetry on these shapes.",
        "check": check_outcome_annotation_shapes,
        "surfaces": ("v2", "v3"),
    },
    {
        "id": "no-placeholder-empty-form",
        "desc": "Schema v11: an explicit-empty-form line (`_No …._`) must be reader-facing — no leftover composer instructions (`per ci.md §`, `surfaced by the composer`, `docs-review:references:`, `pre-stubbed`).",
        "hint": "Replace the placeholder line with the clean reader-facing empty form (e.g. `_No pre-existing issues in touched files._`, `_No items resolved since the last review._`); 'what to add here' guidance belongs in ci.md §3, not the published body.",
        "check": check_no_placeholder_empty_form,
        "surfaces": ("v2", "v3"),
        "brief_too": True,
    },
    {
        "id": "triaged-details-wrapper",
        "desc": "Schema v20: a 📋 Triaged verifier findings section with bullets keeps its collapsed <details> wrapper and the summary line explaining what the section is.",
        "hint": "Re-wrap the bullets in `<details>` + `<summary><em>I double-checked these and realized they weren't real findings — click to expand</em></summary>`; leave the bullets themselves alone.",
        "check": check_triaged_details_wrapper,
    },
    # ---- v3-only rules (schema v22). Rules without a "surfaces" key run on
    # v2 only; "brief_too" reruns a body-scoped shared rule against the brief.
    {
        "id": "v3-markers",
        "desc": "Schema v22: author card carries its three markers (legacy alias, AUTHOR, HEAD) each on its own line and is the sole HEAD carrier; brief carries BRIEF marker and no HEAD; both carry the footer sentinel.",
        "hint": "Keep every `<!-- … -->` marker line exactly as composed.",
        "check": check_v3_markers,
        "surfaces": ("v3",),
    },
    {
        "id": "v3-section-order",
        "desc": "Schema v22: author sections (🚨 Fix or disagree → ❓ Questions for you → ✅ Resolved) and brief sections (⚠️ Check these → ✅ What you can rubber-stamp) present in skeleton order.",
        "hint": "Render every mandatory section in order, using its explicit-empty form when there is no content.",
        "check": check_v3_section_order,
        "surfaces": ("v3",),
    },
    {
        "id": "v3-review-state",
        "desc": "Schema v22: the REVIEW_STATE block is present and parses — a corrupt block would silently un-answer every finding, so it hard-fails.",
        "hint": "Restore the `<!-- REVIEW_STATE {…} -->` line exactly as composed; the model never edits it.",
        "check": check_v3_review_state,
        "surfaces": ("v3",),
    },
    {
        "id": "v3-detail-blocks",
        "desc": "Schema v22: author-card `#### F<n> · Do this` blocks pair 1:1 with open 🚨/❓ rows — no orphans, no F? blocks, exactly one **Fix:** per block; none on the brief.",
        "hint": "One block per open blocking finding, one **Fix:** line each; delete a block when its row resolves; never add a block for an F? row.",
        "check": check_v3_detail_blocks,
        "surfaces": ("v3",),
    },
    {
        "id": "v3-evidence-link",
        "desc": "Schema v22: both cards carry the evidence link (%%EVIDENCE_URL%% token pre-publish, https URL post-publish).",
        "hint": "Keep the **Full evidence:** line as composed; the publish step substitutes the URL.",
        "check": check_v3_evidence_link,
        "surfaces": ("v3",),
    },
    {
        "id": "v3-finding-grammar",
        "desc": "Schema v22: every 🚨/❓/⚠️ row parses via the shared finding grammar; numbered ids unique across both cards and ≤ the REVIEW_STATE high-water mark; model additions use `F?` (numbered by build-evidence.py after validation).",
        "hint": "Edit finding text in place, keep the row shape; new findings are `- [ ] **F?** …`.",
        "check": check_v3_finding_grammar,
        "surfaces": ("v3",),
    },
    {
        "id": "v3-blocking-count",
        "desc": "Schema v22: the author header's `(N blocking)` equals the 🚨+❓ row count (with or without `F?` additions — build-evidence.py recomputes the final number).",
        "hint": "Don't hand-edit the header count; disposition rows instead of deleting them.",
        "check": check_v3_blocking_count,
        "surfaces": ("v3",),
    },
    {
        "id": "bucket-split-faithful",
        "desc": "Schema v22: promote-only against `.review-evidence-base.json` — a composed finding may move ⚠️→❓→🚨, never down, and may not vanish without an in-place disposition rewrite.",
        "hint": "To argue a finding down, rewrite its body as `**Spurious:** <reason>` — never move it to a lower bucket or delete the row.",
        "check": check_v3_bucket_split_faithful,
        "surfaces": ("v3",),
    },
]

# Hint is load-bearing — every rule must ship with a non-empty hint or the
# validator refuses to start.
for r in RULES:
    if not r.get("hint"):
        raise SystemExit(f"validate-pinned.py: rule {r['id']} missing required hint")


# ---- Driver ----------------------------------------------------------------


def gh_pr_diff_name_only(repo: str | None, pr: int) -> list[str]:
    cmd = ["gh", "pr", "diff", str(pr), "--name-only"]
    if repo:
        cmd += ["--repo", repo]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]
    except (subprocess.SubprocessError, OSError):
        return []


def gh_pr_diff_added_files(repo: str | None, pr: int) -> set[str]:
    """Return the set of relative paths added (status=A) by this PR.

    Used by `internal-link-existence` to accept links to pages the PR itself
    is creating — the destination doesn't exist on the base branch but will
    once the PR merges, so the link is valid.
    """
    target_repo = repo
    if not target_repo:
        try:
            result = subprocess.run(
                ["gh", "repo", "view", "--json", "nameWithOwner",
                 "--jq", ".nameWithOwner"],
                capture_output=True, text=True, check=True, timeout=10,
            )
            target_repo = result.stdout.strip()
        except (subprocess.SubprocessError, OSError):
            return set()
    cmd = [
        "gh", "api", f"repos/{target_repo}/pulls/{pr}/files",
        "--paginate",
        "--jq", '.[] | select(.status=="added") | .filename',
    ]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
        return {line.strip() for line in result.stdout.splitlines() if line.strip()}
    except (subprocess.SubprocessError, OSError):
        return set()


def gh_pr_diff_text(repo: str | None, pr: int) -> str:
    """The PR diff, or "" when `gh pr diff` fails.

    Several rules (`internal-link-existence`, the temporal-trigger sweep,
    pass-3 evidence) use the diff to tell "the review echoes the PR's
    content" from "the review invented something". An empty diff silently
    disables those exemptions, so a failed fetch is reported as a workflow
    warning rather than swallowed -- an unrun check must not look like a
    clean one.
    """
    cmd = ["gh", "pr", "diff", str(pr)]
    if repo:
        cmd += ["--repo", repo]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=60)
        return result.stdout
    except (subprocess.SubprocessError, OSError) as exc:
        detail = ""
        if isinstance(exc, subprocess.CalledProcessError):
            detail = (exc.stderr or "").strip().splitlines()[-1:] or [""]
            detail = detail[0]
        print(
            f"::warning::validate-pinned: `gh pr diff {pr}` failed ({exc.__class__.__name__}"
            f"{': ' + detail if detail else ''}); diff-dependent exemptions are disabled for this run",
            file=sys.stderr,
        )
        return ""


def load_editorial_balance(explicit_path: str | None) -> dict | None:
    """Load `.editorial-balance.json` if present.

    Returns None when the file isn't present (local mode or workflow didn't
    run the pre-step); returns the parsed dict otherwise. Schema v5 rule
    `editorial-balance-counts-faithful` distinguishes None (skip rule) from
    `{"trigger": null, ...}` (workflow ran, no triggers fired).
    """
    if explicit_path:
        path = Path(explicit_path)
    else:
        path = Path.cwd() / ".editorial-balance.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return data


def load_fetched_urls(explicit_path: str | None) -> list[dict] | None:
    """Load `.fetched-urls.json` if present.

    Returns None when the file isn't present (local mode or workflow didn't
    run the pre-step); returns the parsed list (possibly empty) otherwise.
    Schema v5 rules `pass-2-fetch-faithfulness` and `pass-3-dispatch-mandate`
    distinguish None (skip rule) from `[]` (workflow ran, no URLs in diff).
    """
    if explicit_path:
        path = Path(explicit_path)
    else:
        path = Path.cwd() / ".fetched-urls.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, list):
        return None
    return data


def load_candidate_stances(explicit_path: str | None) -> list[dict] | None:
    """The `stances` list from `.candidate-claims.json` (merge-claims schema v2).

    None when the file is absent or carries no `stances` key (pre-v2), so the
    `editorial-stances-coverage` rule skips; `[]` when the pre-step ran and
    found none, so the rule expects the explicit-empty form.
    """
    path = Path(explicit_path) if explicit_path else Path.cwd() / ".candidate-claims.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    stances = data.get("stances") if isinstance(data, dict) else None
    if not isinstance(stances, list):
        return None
    return [c for c in stances if isinstance(c, dict)]


def load_candidate_claims(explicit_path: str | None) -> list[dict] | None:
    """Load the `claims` list from `.candidate-claims.json` if present.

    Returns None when the file isn't present (local mode or the workflow
    didn't run the claim-extraction pre-step); returns the parsed `claims`
    list (possibly empty) otherwise. The `candidate-claims-coverage` rule
    distinguishes None (skip the rule) from `[]` (pre-step ran, no claims).
    """
    if explicit_path:
        path = Path(explicit_path)
    else:
        path = Path.cwd() / ".candidate-claims.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    claims = data.get("claims")
    if not isinstance(claims, list):
        return None
    return [c for c in claims if isinstance(c, dict)]


def load_verified_claims(explicit_path: str | None) -> list[dict] | None:
    """Load the `verdicts` list from `.verified-claims.json` if present.

    Returns None when the file isn't present (local mode, or the workflow
    didn't run / crashed the `verify-claims.py` pre-step); returns the parsed
    `verdicts` list (possibly empty) otherwise. The schema-v8 artifact rules
    (`verified-claims-trail-faithful`, `pass-2-fetch-faithfulness` part (b),
    `pass-3-evidence-faithful`) distinguish None (skip) from `[]` (pre-step
    ran, produced nothing).
    """
    if explicit_path:
        path = Path(explicit_path)
    else:
        path = Path.cwd() / ".verified-claims.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    verdicts = data.get("verdicts")
    if not isinstance(verdicts, list):
        return None
    return [v for v in verdicts if isinstance(v, dict)]


def load_vale_findings(explicit_path: str | None) -> list[dict] | None:
    """Load `.vale-findings.json` (a flat list) if present, else None.

    None means the pre-step didn't run, which makes `style-blocker-provenance`
    skip rather than fire -- an absent artifact is not evidence of forgery.
    """
    path = Path(explicit_path) if explicit_path else Path.cwd() / ".vale-findings.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, list):
        return None
    return [f for f in data if isinstance(f, dict)]


def repo_root() -> Path:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True, timeout=10,
        )
        return Path(result.stdout.strip())
    except (subprocess.SubprocessError, OSError):
        return Path.cwd()


def run_checks(ctx: Context, skip_rules: set[str] | None = None,
               only_rules: set[str] | None = None) -> list[Violation]:
    """Run every rule, minus `skip_rules`. `only_rules`, when given, narrows the
    set to exactly those ids (and still honours `skip_rules`).

    `only_rules` exists for lanes that cannot afford the full contract but want
    one specific guarantee -- e.g. claude-update.yml, which renders its body
    freehand and would fail most structural rules, running
    `--only-rule style-blocker-provenance` as a non-blocking warning.
    """
    skip_rules = skip_rules or set()
    out: list[Violation] = []
    # v3 (schema v22): body-scoped shared rules marked `brief_too` rerun
    # against the brief via a body-swapped context clone — the check functions
    # stay single-body and the brief's violations are line_ref-prefixed.
    brief_ctx = None
    if ctx.surface == "v3" and ctx.brief is not None:
        brief_ctx = replace(ctx, body=ctx.brief, body_lines=ctx.brief.splitlines(), brief=None)
    for rule in RULES:
        if ctx.surface not in rule.get("surfaces", ("v2",)):
            continue
        if rule["id"] in skip_rules:
            continue
        if only_rules is not None and rule["id"] not in only_rules:
            continue
        try:
            out.extend(rule["check"](ctx))
            if brief_ctx is not None and rule.get("brief_too"):
                for v in rule["check"](brief_ctx):
                    v.line_ref = f"brief:{v.line_ref}"
                    out.append(v)
        except Exception as e:  # don't let one rule's bug abort the validator
            out.append(Violation(
                rule_id=f"{rule['id']}-internal-error",
                line_ref="<validator>",
                expected="rule check completes without error",
                actual=f"{type(e).__name__}: {e}",
                hint=f"Validator bug in rule `{rule['id']}` — report and skip; do not block the post on this.",
            ))
    return out


def render_markdown(violations: list[Violation]) -> str:
    if not violations:
        return "_No violations._\n"
    out = [
        "# validate-pinned.py — fix-me marker",
        "",
        f"{len(violations)} violation(s) found. Re-render the body addressing each violation below, then re-run `validate-pinned.py check`. If a second validation also fails, the workflow publishes with `pinned-comment.sh upsert --soft-floor` — the validator's CI annotation surfaces the residual to the maintainer.",
        "",
    ]
    for v in violations:
        out.append(f"## `{v.rule_id}` — {v.line_ref}")
        out.append(f"- **Expected:** {v.expected}")
        out.append(f"- **Actual:** {v.actual}")
        out.append(f"- **Hint:** {v.hint}")
        out.append("")
    return "\n".join(out)


def write_outputs(violations: list[Violation], json_path: Path,
                  markdown_path: Path, body_path: Path) -> None:
    payload = {
        "schema_version": SCHEMA_VERSION,
        "body_path": str(body_path),
        "violations": [v.to_dict() for v in violations],
    }
    json_path.write_text(json.dumps(payload, indent=2))
    markdown_path.write_text(render_markdown(violations))


def emit_ci_annotation(violations: list[Violation], soft_floor: bool) -> None:
    """Print a GitHub Actions warning annotation per validator outcome."""
    if not violations:
        return
    label = "soft-floor" if soft_floor else "retry-1"
    summary = "; ".join(f"{v.rule_id}@{v.line_ref}" for v in violations[:5])
    if len(violations) > 5:
        summary += f"; (+{len(violations) - 5} more)"
    print(f"::warning::validate-pinned {label} — {len(violations)} violation(s): {summary}",
          file=sys.stderr)


def cmd_check(args: argparse.Namespace) -> int:
    body_path = Path(args.body_file)
    if not body_path.is_file():
        print(f"validate-pinned.py: body file not found: {body_path}", file=sys.stderr)
        return 2

    body = body_path.read_text()

    surface = getattr(args, "surface", "auto") or "auto"
    if surface == "auto":
        surface = "v3" if V3_AUTHOR_MARKER in body else "v2"
    brief = None
    if surface == "v3":
        if not getattr(args, "brief_file", None):
            print("validate-pinned.py: --brief-file is required for the v3 surface "
                  "(the author card and reviewer brief validate together)", file=sys.stderr)
            return 2
        brief_path = Path(args.brief_file)
        if not brief_path.is_file():
            print(f"validate-pinned.py: brief file not found: {brief_path}", file=sys.stderr)
            return 2
        brief = brief_path.read_text()
    evidence_base = None
    if surface == "v3":
        eb_path = Path(getattr(args, "evidence_base", None) or (Path.cwd() / ".review-evidence-base.json"))
        if eb_path.is_file():
            try:
                loaded = json.loads(eb_path.read_text())
                if isinstance(loaded, dict):
                    evidence_base = loaded
            except (OSError, json.JSONDecodeError):
                evidence_base = None  # absent artifact isn't evidence; rule skips

    pr_int = int(args.pr) if args.pr else None
    diff_files = gh_pr_diff_name_only(args.repo, pr_int) if pr_int else []
    diff_files_added = gh_pr_diff_added_files(args.repo, pr_int) if pr_int else set()
    diff_text = gh_pr_diff_text(args.repo, pr_int) if pr_int else ""
    is_blog = any(f.startswith("content/blog/") for f in diff_files)
    fetched_urls = load_fetched_urls(args.fetched_urls)
    editorial_balance = load_editorial_balance(args.editorial_balance)
    candidate_claims = load_candidate_claims(args.candidate_claims)
    candidate_stances = load_candidate_stances(args.candidate_claims)
    verified_claims = load_verified_claims(args.verified_claims)
    vale_findings = load_vale_findings(args.vale_findings)

    ctx = Context(
        body=body,
        body_lines=body.splitlines(),
        pr=pr_int,
        repo=args.repo,
        diff_files=diff_files,
        diff_files_added=diff_files_added,
        diff_text=diff_text,
        repo_root=repo_root(),
        is_blog=is_blog,
        fetched_urls=fetched_urls,
        editorial_balance=editorial_balance,
        candidate_claims=candidate_claims,
        candidate_stances=candidate_stances,
        verified_claims=verified_claims,
        vale_findings=vale_findings,
        surface=surface,
        brief=brief,
        evidence_base=evidence_base,
    )

    known = {r["id"] for r in RULES}
    skip_rules = set(args.skip_rule or [])
    if skip_rules:
        unknown = skip_rules - known
        if unknown:
            print(f"validate-pinned.py: warning: --skip-rule names unknown rule(s): {sorted(unknown)}",
                  file=sys.stderr)
    only_rules = set(args.only_rule or []) or None
    if only_rules:
        unknown = only_rules - known
        if unknown:
            # Unlike --skip-rule, a typo here silently checks NOTHING and exits
            # 0, which reads as "clean". Fail loudly instead.
            print(f"validate-pinned.py: --only-rule names unknown rule(s): {sorted(unknown)}",
                  file=sys.stderr)
            return 2
    violations = run_checks(ctx, skip_rules=skip_rules, only_rules=only_rules)

    json_path = Path(args.output_json or DEFAULT_OUTPUT_JSON)
    md_path = Path(args.output_markdown or DEFAULT_OUTPUT_MARKDOWN)
    write_outputs(violations, json_path, md_path, body_path)

    emit_ci_annotation(violations, soft_floor=bool(args.soft_floor))

    if violations:
        print(f"validate-pinned.py: {len(violations)} violation(s); see {md_path}", file=sys.stderr)
        return 1
    return 0


def cmd_show_rules(_: argparse.Namespace) -> int:
    for r in RULES:
        print(f"{r['id']}: {r['desc']}")
        print(f"  hint: {r['hint']}")
    return 0


def cmd_schema_version(_: argparse.Namespace) -> int:
    print(SCHEMA_VERSION)
    return 0


def cmd_count_buckets(args: argparse.Namespace) -> int:
    """Emit per-bucket bullet counts in `key=value` form for `>> $GITHUB_OUTPUT`.

    The review-state label refactor reads `outstanding` to decide between
    `review:outstanding-issues` (N>0) and `review:no-blockers` (N==0). The
    other counts are emitted for symmetry / future use. Body input is either
    a local file (`--body-file`) or the published pinned comment for a PR
    (`--pr`); the latter pulls the body via `gh api … --paginate` so PRs
    with many comments don't false-negative on pagination.
    """
    if args.body_file:
        try:
            body = Path(args.body_file).read_text(encoding="utf-8")
        except FileNotFoundError:
            print(f"::error::count-buckets: body file not found: {args.body_file}", file=sys.stderr)
            return 1
    elif args.pr:
        repo = args.repo or os.environ.get("GITHUB_REPOSITORY", "")
        if not repo:
            print("::error::count-buckets: --repo or $GITHUB_REPOSITORY required when --pr is set", file=sys.stderr)
            return 1
        cmd = [
            "gh", "api", "--paginate",
            f"repos/{repo}/issues/{args.pr}/comments",
            "--jq", '[.[] | select(.body | test("<!-- CLAUDE_REVIEW")) | .body] | join("\n\n")',
        ]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, check=False)
        except FileNotFoundError:
            print("::error::count-buckets: gh CLI not on PATH", file=sys.stderr)
            return 1
        if r.returncode != 0:
            print(f"::error::count-buckets: gh failed (rc={r.returncode}): {r.stderr.strip()}", file=sys.stderr)
            return 1
        body = r.stdout
    else:
        print("::error::count-buckets: one of --body-file or --pr is required", file=sys.stderr)
        return 1

    if V3_AUTHOR_MARKER in body:
        # v3 (schema v22): blocking = 🚨/❓ rows without a REVIEW_STATE
        # disposition — a fixed/refuted/accepted finding no longer holds the
        # label even before the next re-render. `--pr` mode's marker regex
        # (`<!-- CLAUDE_REVIEW`) already matches both cards' markers, so the
        # joined body carries the brief's ⚠️ section too. A corrupt
        # REVIEW_STATE counts every row as blocking (conservative, warned) —
        # the label driver must never crash or fail open on a bad block.
        dispositioned: set[str] = set()
        try:
            state = _review_state_mod().parse_state(body)
            if state is not None:
                dispositioned = set(state.get("findings", {}))
        except ValueError as e:
            print(f"::warning::count-buckets: REVIEW_STATE unreadable, counting all rows as blocking: {e}",
                  file=sys.stderr)
        blocking_rows = (v3_finding_rows(body, "🚨 Fix or disagree")
                         + v3_finding_rows(body, "❓ Questions for you"))
        outstanding = sum(
            1 for _, _, p in blocking_rows
            if p is None or p["id"] == "F?" or p["id"] not in dispositioned
        )
        print(f"outstanding={outstanding}")
        print(f"low_confidence={sum(1 for _, _, p in v3_finding_rows(body, '⚠️ Check these before approving') if p is not None)}")
        print("triaged=0")
        print("pre_existing=0")
        resolved_rows = v3_finding_rows(body, "✅ Resolved since last review")
        print(f"resolved={sum(1 for _, _, p in resolved_rows if p is not None)}")
        return 0

    print(f"outstanding={len(extract_bucket_bullets(body, '🚨 Outstanding'))}")
    print(f"low_confidence={len(extract_bucket_bullets(body, '⚠️ Low-confidence'))}")
    print(f"triaged={len(extract_bucket_bullets(body, '📋 Triaged'))}")
    print(f"pre_existing={len(extract_bucket_bullets(body, '💡 Pre-existing'))}")
    print(f"resolved={len(extract_bucket_bullets(body, '✅ Resolved'))}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Validate a rendered pinned-review body against the deterministic invariants in the RULES registry (run `show-rules`)."
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_check = sub.add_parser("check", help="Run all rules; write fix-me marker on violations.")
    p_check.add_argument("--body-file", required=True)
    p_check.add_argument("--pr", help="PR number (for gh diff context)")
    p_check.add_argument("--repo", help="owner/repo (defaults to gh resolution)")
    p_check.add_argument("--output-json", help=f"default {DEFAULT_OUTPUT_JSON}")
    p_check.add_argument("--output-markdown", help=f"default {DEFAULT_OUTPUT_MARKDOWN}")
    p_check.add_argument("--soft-floor", action="store_true",
                         help="Annotation labels as soft-floor (second-failure publish-anyway).")
    p_check.add_argument("--skip-rule", action="append", default=[],
                         help="Rule id to skip (repeatable). Used by compose-review.py's self-check "
                              "to suppress `no-todo-tokens` on its `<TODO>`-laden draft; the workflow "
                              "publish chain does NOT pass this.")
    p_check.add_argument("--only-rule", action="append", default=[],
                         help="Run ONLY this rule id (repeatable); everything else is skipped. "
                              "For lanes that render freehand and cannot satisfy the full "
                              "contract but want one specific guarantee — e.g. claude-update.yml "
                              "running `--only-rule style-blocker-provenance` as a warning. "
                              "An unknown id exits 2 rather than vacuously passing.")
    p_check.add_argument("--surface", choices=["auto", "v2", "v3"], default="auto",
                         help="Which comment surface the body speaks. auto (default) detects "
                              "v3 via the <!-- CLAUDE_REVIEW_AUTHOR --> marker.")
    p_check.add_argument("--brief-file",
                         help="v3 only: path to the reviewer-brief body. Required when the "
                              "surface is v3 — the two cards validate together.")
    p_check.add_argument("--evidence-base",
                         help="v3 only: path to `.review-evidence-base.json` from compose_v3. "
                              "Defaults to ./.review-evidence-base.json; absent = "
                              "bucket-split-faithful skips.")
    p_check.add_argument("--fetched-urls",
                         help="Path to `.fetched-urls.json` from the workflow pre-step. "
                              "Defaults to ./.fetched-urls.json. Pass-through to "
                              "schema-v5 Pass 2/3 faithfulness rules.")
    p_check.add_argument("--editorial-balance",
                         help="Path to `.editorial-balance.json` from the workflow "
                              "pre-step. Defaults to ./.editorial-balance.json. "
                              "Pass-through to the editorial-balance-counts-faithful "
                              "rule (Tier 1 deterministic detector).")
    p_check.add_argument("--candidate-claims",
                         help="Path to `.candidate-claims.json` from the claim-extraction "
                              "pre-step (regex ∪ two Sonnet passes). Defaults to "
                              "./.candidate-claims.json. Pass-through to the "
                              "candidate-claims-coverage rule (schema v7).")
    p_check.add_argument("--verified-claims",
                         help="Path to `.verified-claims.json` from the `verify-claims.py` "
                              "pre-step. Defaults to ./.verified-claims.json. Pass-through to "
                              "the schema-v8 artifact rules (verified-claims-trail-faithful, "
                              "pass-2-fetch-faithfulness part (b), pass-3-evidence-faithful).")
    p_check.add_argument("--vale-findings",
                         help="Path to `.vale-findings.json` from the `vale-findings-filter.py` "
                              "pre-step. Defaults to ./.vale-findings.json. Pass-through to the "
                              "style-blocker-provenance rule.")
    p_check.set_defaults(func=cmd_check)

    p_rules = sub.add_parser("show-rules", help="Print the rule registry.")
    p_rules.set_defaults(func=cmd_show_rules)

    p_ver = sub.add_parser("schema-version", help="Print the validator schema version.")
    p_ver.set_defaults(func=cmd_schema_version)

    p_cb = sub.add_parser("count-buckets",
                          help="Emit per-bucket bullet counts (key=value) for $GITHUB_OUTPUT.")
    p_cb.add_argument("--body-file", help="Path to a local review body to count.")
    p_cb.add_argument("--pr", help="PR number; fetch the published <!-- CLAUDE_REVIEW --> comment(s).")
    p_cb.add_argument("--repo", help="owner/repo for --pr (defaults to $GITHUB_REPOSITORY).")
    p_cb.set_defaults(func=cmd_count_buckets)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
