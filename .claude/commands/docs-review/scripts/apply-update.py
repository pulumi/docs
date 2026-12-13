#!/usr/bin/env python3
"""apply-update.py — deterministic renderer for the v3 update lane.

On a v3 PR, `/update-review` inverts the v2 contract: the model ADJUDICATES
(it writes one structured patch, `.review-update.json`) and this script
RENDERS AND PUBLISHES — the model never touches the published comments. That
deletes the whole class of freehand-render failures the v2 lane needed
splice-spine.py, the effort-medium prohibition, and the provenance
spot-check to contain.

The model's patch is a closed action vocabulary over finding ids:

  resolve   the push fixed it → row moves to ✅ Resolved with the annotation
  concede   the model concedes the finding was wrong → ✅ Resolved with a
            `concede: <reason>` annotation (the exact v2 machine-scraped shape)
  hold      dispute adjudicated against the author → row moves to the
            brief's ⚠️ list with `🛡️ **Disputed by <actor> on YYYY-MM-DD,
            model held.**`; stops blocking
  accept    the author accepts the finding as-is → row moves to the brief's
            ⚠️ list with a ✋ marker; stops blocking merge
  reopen    a ✅ Resolved finding comes back (its fix was reverted) → row
            returns to its bucket and the lane's own `fixed` record is shed
  promote   bucket moves up only (reviewer-check → author-answer →
            outstanding); demotion is rejected
  add       a new finding from the push delta; gets the next F-id
  retext    the finding's body text changes; id and anchor preserved

Beside the actions, an optional top-level `summary` replaces the author
card's one-sentence italic summary. The composer's sentence is written once
at v1; when it named open items it went stale the moment they resolved (a
"nothing blocks merge" card still saying four claims "only you can
confirm", pulumi/docs#21871). It's capped at 300 chars and `history_summary`
at 120; an overlong or multi-line one is folded and clipped with a
::warning::, not rejected (pulumi/docs#22863).

An optional top-level `changes` list replaces the bullets under the brief's
"What this PR changes". Those bullets are also written once at v1, and a
later push can change what the PR does: #23277's brief still said the
description fell back to `.Description` after the second commit removed the
fallback. Each bullet is folded to one line and clipped like `summary`.

Disposition mapping (aligned with scrape-review-outcomes.py's v3
classifier, which this must never contradict):
  - `resolve` writes REVIEW_STATE disposition `fixed` (actor `update-lane`,
    sha = the new head): the gate reads it as answered, and the scraper's
    resolved-bucket row reads as `fixed`.
  - `concede` writes disposition `not-applicable` (actor `update-lane`,
    note `conceded: <reason>`). It used to write nothing, on the theory that
    the ✅ row's `concede:` annotation was the machine record — but the card
    itself tells readers "a finding ID absent from [REVIEW_STATE] is OPEN",
    so a card whose four findings were all conceded shipped `{}` and read as
    four open findings to anyone taking it at its word (pulumi/docs#21790,
    and one conceded row each on #21793/#21796/#21798/#21799/#21801/#21828).
    Every ✅ row now carries a disposition. Not `refuted`: that would flip
    the scraper's dispute adjudication from "conceded" (model yielded) to
    "refuted" (author answer standing un-reviewed) — a different claim.
    `not-applicable` leaves the scraper's resolved-bucket `conceded`
    classification (keyed on the annotation) exactly as it was.
  - ✅ rows that predate that change carry no disposition; every refresh
    backfills one (`backfill_resolved_dispositions`) so an old card heals on
    its next update instead of needing a hand edit.
  - `hold` writes NO disposition: the finding is still open; the author may
    still fix it.

The REVIEW_STATE race: another review run can publish the author card while
the model works — a full review triage auto-fired, a `/new-review`, another
update dispatch (#21785, #21871). The publish chain re-fetches the live
author card just before calling this script, and this script parses
REVIEW_STATE from that fresh body and merges its own action-implied
dispositions per finding-id (newest `updated_at` wins) — never a
whole-block overwrite. pinned-comment.sh's stale-publish guard (#21788)
separately refuses a card composed before the one already on the PR.

Evidence: the trail/investigation log live only in S3, not on the cards, so
the credentialed publish step downloads the prior evidence object and passes
it as --prior-evidence; non-finding content is carried forward verbatim,
findings are replaced by the post-application set, and the history gains one
entry. When the prior object can't be fetched (degraded S3, or a review
published before evidence recording existed) the output carries
`"degraded": "prior-evidence-unavailable"` with an empty trail rather than
failing the whole refresh.

Auto-refresh runs (--auto) are strictly fix-response: `concede`, `hold`, and
`add` actions are dropped with a logged warning — an unattended run must
never adjudicate a dispute or raise new findings.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
_REVIEW_V3_DIR = HERE.parents[3] / "scripts" / "review-v3"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, mod)
    spec.loader.exec_module(mod)
    return mod


cr = _load("compose_review", HERE / "compose-review.py")
be = _load("build_evidence", HERE / "build-evidence.py")
review_state = _load("review_state", _REVIEW_V3_DIR / "review_state.py")
validate_evidence_mod = _load("validate_evidence", _REVIEW_V3_DIR / "validate-evidence.py")

ACTIONS = ("resolve", "concede", "hold", "accept", "promote", "add", "retext", "reopen")
# Actions that may target a ✅ Resolved finding: the row is reopened first
# (its fix was reverted, or the model conceded too early). `resolve` and
# `concede` on a resolved row are meaningless and stay rejected.
REOPENING_ACTIONS = ("reopen", "accept", "hold", "retext", "promote")
RESOLVED_SECTION = {"### ✅ Resolved since last review": "resolved"}
# A `resolve` renders `<finding> — ✅ <annotation>`; a `concede` renders
# `<finding> — concede: <reason>` (the scraper keys on `concede:`). Both
# separators are unambiguous, so a reopen can recover the finding text
# without guessing which ` — ` was the model's (finding bodies and
# annotations both contain em dashes).
RESOLVE_SEP = " — ✅ "
CONCEDE_SEP = " — concede: "


def strip_resolution(cell: str) -> str:
    """The finding text of a ✅ cell, with its resolve/concede annotation
    removed. Legacy cells (` — <annotation>` with no marker) fall back to
    the last separator."""
    for sep in (RESOLVE_SEP, CONCEDE_SEP):
        if sep in cell:
            return cell.split(sep, 1)[0].strip()
    return cell.rsplit(" — ", 1)[0].strip() if " — " in cell else cell.strip()
AUTO_FORBIDDEN = ("concede", "hold", "accept", "add")
ADD_BUCKETS = ("outstanding", "author-answer", "reviewer-check")

RESOLVED_HEADING = "### ✅ Resolved since last review"
SUMMARY_MAX = 300
HISTORY_SUMMARY_MAX = 120
CHANGE_BULLET_MAX = 240
RESOLVED_PLACEHOLDER = "_No items resolved since the last review._"
# Same placeholder strings the composer uses, so an emptied section reads
# identically whether the initial lane or a refresh emptied it.
SECTION_EMPTY = {
    "outstanding": cr._V3_EMPTY_OUTSTANDING,
    "author-answer": cr._V3_EMPTY_QUESTIONS,
    "reviewer-check": cr._V3_EMPTY_CHECKS,
}
AUTHOR_HEADINGS = {
    "outstanding": "### 🚨 Fix or disagree",
    "author-answer": "### ❓ Questions for you",
}
BRIEF_HEADING = "### ⚠️ Check these before approving"
_BUCKET_RANK = {"reviewer-check": 0, "author-answer": 1, "outstanding": 2}
_HEAD_RE = re.compile(r"<!-- CLAUDE_REVIEW_HEAD [0-9a-f]{7,40} -->")
_AUTHOR_REV_RE = re.compile(r"^## Author action guide v(\d+) — ", re.M)
_BRIEF_HEADER_RE = re.compile(r"^## Reviewer's guide v\d+ — not for the author", re.M)
_SUB_RE = re.compile(r"<sub>(?:Review )?v\d+ · updated [^<]+</sub>")
_HINT_RE = re.compile(r"^_Editing in the browser\?[^\n]*\n(?:\n)?", re.M)
# The 🔄 banner the auto-refresh gate stamps under the markers. This lane
# re-renders from the LIVE body, so the banner must be stripped here — the
# first live auto-refresh published a fresh card still promising a refresh.
_BANNER_RE = re.compile(r"^> 🔄 \*\*Re-review in progress\*\*[^\n]*\n(?:\n)?", re.M)
_EVIDENCE_LINK_RE = re.compile(r"((?:📎 )?\*\*Full evidence:\*\* \[[^\]]+\]\()[^)]*(\))")


def set_evidence_url(body: str, url: str) -> str:
    """Point the evidence line at this refresh's evidence page. The composer's
    token is long gone from a published card, so a refresh must rewrite the
    live URL — on the fork's artifact-only path the link otherwise keeps
    pointing at the FIRST run's artifact forever."""
    if not url:
        return body
    body = body.replace(cr.V3_EVIDENCE_TOKEN if hasattr(cr, "V3_EVIDENCE_TOKEN") else "%%EVIDENCE_URL%%", url)
    return _EVIDENCE_LINK_RE.sub(lambda m: m.group(1) + url + m.group(2), body, count=1)


class UpdateError(Exception):
    """A contract violation in the model's patch — exit 2, never guess."""


# Envelope slips the model has actually made (fork PR 242, 2026-09-01: no
# `schema`, no `case`, the list under `actions`) with an otherwise correct
# adjudication inside. Normalizing them is cheaper than failing the publish
# and stranding the PR on review:error; every repair is logged as a
# ::warning:: so the prompt drift stays visible.
_FINDINGS_ALIASES = ("actions", "entries", "updates", "patch")


_SENTENCE_END_RE = re.compile(r"[.!?](?=\s)")
# A `changes` bullet copied from the card keeps its `> - ` lead.
_BULLET_LEAD_RE = re.compile(r"^(?:>\s*)?[-*]\s+")


def clip_one_line(text: str, limit: int) -> tuple[str, str]:
    """Return (text folded to one line and fitted to `limit` chars, a note
    saying what changed — "" when nothing did).

    Whitespace runs (newlines included) collapse to one space. An overlong
    result keeps its last whole sentence that fits, if that's at least half
    the budget; otherwise it's cut at the last word boundary and ends in "…"
    (counted in the limit). Never raises, never returns more than `limit`."""
    folded = " ".join(text.split())
    how = []
    if folded != text.strip():
        how.append("folded to one line")
    if len(folded) > limit:
        ends = [m.end() for m in _SENTENCE_END_RE.finditer(folded + " ") if m.end() <= limit]
        if ends and ends[-1] >= limit // 2:
            clipped = folded[:ends[-1]]
        else:
            cut = folded[:limit - 1]
            space = cut.rfind(" ")
            if space >= limit // 2:
                cut = cut[:space]
            clipped = cut.rstrip(" ,;:—-") + "…"
        how.append(f"clipped {len(folded)} → {len(clipped)} chars (limit {limit})")
        folded = clipped
    return folded, ", ".join(how)


def normalize_update(update: dict) -> tuple[dict, list[str]]:
    """Return (normalized copy, list of repairs). Never raises."""
    notes: list[str] = []
    if not isinstance(update, dict):
        return update, notes
    u = dict(update)
    if "findings" not in u:
        for alias in _FINDINGS_ALIASES:
            if isinstance(u.get(alias), list):
                u["findings"] = u.pop(alias)
                notes.append(f"`{alias}` → `findings`")
                break
    if "schema" not in u:
        u["schema"] = 1
        notes.append("`schema` defaulted to 1")
    # `summary` is optional, and "optional" slips into the envelope as "",
    # null, or the prompt's own `<…>` placeholder copied verbatim. All mean
    # "leave the sentence alone" — none may fail an otherwise good refresh or
    # put a placeholder on the card.
    if "summary" in u:
        sv = u["summary"]
        text = sv.strip() if isinstance(sv, str) else sv
        if text is None or text == "" or (isinstance(text, str) and text.startswith("<") and text.endswith(">")):
            del u["summary"]
            notes.append("empty/placeholder `summary` dropped")
    # Both summaries are one-liners with a documented length, and the model
    # overshoots them: a 300+ char `summary` failed two /update-review runs
    # in a row on pulumi/docs#22863 (runs 43065200879, 43073551781), and a
    # retry writes much the same sentence, so the PR was stranded on
    # review:error until a full /new-review. The adjudication was fine; the
    # prose just ran long. Fold to one line and clip instead of failing.
    for key, limit in (("summary", SUMMARY_MAX), ("history_summary", HISTORY_SUMMARY_MAX)):
        if isinstance(u.get(key), str):
            fixed, how = clip_one_line(u[key], limit)
            if how:
                u[key] = fixed
                notes.append(f"`{key}` {how}")
    # `changes` gets the same treatment as `summary`: an empty value or a
    # copied placeholder means "leave the bullets alone", and a bullet that
    # carries its own list marker or runs long is repaired, not rejected.
    if "changes" in u and u["changes"] in (None, "", []):
        del u["changes"]
        notes.append("empty `changes` dropped")
    if isinstance(u.get("changes"), list) and all(isinstance(b, str) for b in u["changes"]):
        bullets = []
        for i, raw in enumerate(u["changes"]):
            text = _BULLET_LEAD_RE.sub("", raw.strip())
            if not text or (text.startswith("<") and text.endswith(">")):
                notes.append(f"`changes[{i}]` empty/placeholder, dropped")
                continue
            fixed, how = clip_one_line(text, CHANGE_BULLET_MAX)
            if how:
                notes.append(f"`changes[{i}]` {how}")
            elif text != raw.strip():
                notes.append(f"`changes[{i}]` list marker stripped")
            bullets.append(fixed)
        if bullets:
            u["changes"] = bullets
        else:
            del u["changes"]
    if isinstance(u.get("findings"), list):
        fixed = []
        for e in u["findings"]:
            if isinstance(e, dict) and e.get("action") == "add" and isinstance(e.get("bucket"), str):
                raw = e["bucket"].strip()
                mapped = _BUCKET_ALIASES.get(raw.lower(), _BUCKET_ALIASES.get(raw))
                if raw not in ADD_BUCKETS and mapped:
                    e = dict(e, bucket=mapped)
                    notes.append(f"add bucket `{raw}` → `{mapped}`")
            fixed.append(e)
        u["findings"] = fixed
    if u.get("case") is None and isinstance(u.get("findings"), list):
        acts = {e.get("action") for e in u["findings"] if isinstance(e, dict)}
        if acts and acts <= {"resolve", "add"}:
            case = "fix-response"
        elif acts & {"concede", "hold", "accept"}:
            case = "dispute"
        else:
            case = "mixed"
        u["case"] = case
        notes.append(f"`case` inferred as {case}")
    return u, notes


# The card's own vocabulary leaks into `add` buckets: the header says "N items
# block merge", so the model wrote `bucket: "blocking"` and the whole refresh
# failed (run 35626815279, #21761). Map the words and glyphs a card shows to
# the closed set; an unmapped value still fails validation.
_BUCKET_ALIASES = {
    "blocking": "outstanding", "block": "outstanding", "blocker": "outstanding",
    "must-fix": "outstanding", "fix": "outstanding", "🚨": "outstanding",
    "question": "author-answer", "questions": "author-answer", "author": "author-answer",
    "❓": "author-answer",
    "low-confidence": "reviewer-check", "reviewer": "reviewer-check",
    "advisory": "reviewer-check", "check": "reviewer-check", "⚠️": "reviewer-check",
}


def drop_stale_targets(update: dict, known_ids: set[str],
                       resolved_ids: set[str]) -> tuple[dict, list[str]]:
    """Drop entries that target a finding this card no longer has open.

    Two shapes, both observed, neither worth failing a refresh over:
      - `resolve`/`concede` on an id already in ✅: a concurrent refresh
        resolved it while this run's model read the older card (#21614,
        run 34988034588 — six ids, the whole refresh lost). The finding is
        already where the action would put it.
      - any non-`add` action on an id the card never had: the model gave an
        untracked ⚠️ prose bullet an invented id (#21785, run 35650017269).
    Dropping is the safe direction: an open finding the model failed to
    name stays open. Every drop is logged; nothing else is repaired here.
    """
    if not isinstance(update, dict) or not isinstance(update.get("findings"), list):
        return update, []
    kept, notes = [], []
    for entry in update["findings"]:
        if not isinstance(entry, dict) or entry.get("action") == "add" or entry.get("action") not in ACTIONS:
            kept.append(entry)
            continue
        fid = entry.get("id")
        if not isinstance(fid, str) or fid in known_ids:
            kept.append(entry)
        elif fid in resolved_ids and entry["action"] in ("resolve", "concede"):
            notes.append(f"{entry['action']} {fid}: already resolved (concurrent refresh) — no-op")
        elif fid in resolved_ids:
            kept.append(entry)  # a reopening action; validate_update decides
        elif re.match(r"^F\d+$", fid):
            notes.append(f"{entry['action']} {fid}: not a finding on this card — dropped")
        else:
            kept.append(entry)
    return dict(update, findings=kept), notes


def validate_update(update: dict, known_ids: set[str],
                    resolved_ids: set[str] | None = None) -> list[str]:
    problems: list[str] = []
    resolved_ids = resolved_ids or set()
    if update.get("schema") != 1:
        problems.append("update.schema must be 1")
    if update.get("case") not in ("fix-response", "dispute", "re-verify", "mixed"):
        problems.append(f"update.case {update.get('case')!r} not in the closed set")
    if not str(update.get("history_summary", "")).strip():
        problems.append("update.history_summary is required")
    if "summary" in update:
        summary = update.get("summary")
        if not isinstance(summary, str) or not summary.strip():
            problems.append("update.summary, when present, must be a non-empty string")
        elif "\n" in summary.strip():
            problems.append("update.summary must be one line")
        elif len(summary.strip()) > SUMMARY_MAX:
            problems.append(f"update.summary must be ≤{SUMMARY_MAX} chars")
    if "changes" in update:
        changes = update.get("changes")
        if (not isinstance(changes, list) or not changes
                or not all(isinstance(b, str) and b.strip() for b in changes)):
            problems.append("update.changes, when present, must be a non-empty list of non-empty strings")
        elif any("\n" in b.strip() or len(b.strip()) > CHANGE_BULLET_MAX for b in changes):
            problems.append(f"update.changes bullets must be one line of ≤{CHANGE_BULLET_MAX} chars")
    findings = update.get("findings")
    if not isinstance(findings, list):
        return problems + ["update.findings must be a list"]
    for i, entry in enumerate(findings):
        where = f"findings[{i}]"
        if not isinstance(entry, dict):
            problems.append(f"{where} must be an object")
            continue
        action = entry.get("action")
        if action not in ACTIONS:
            problems.append(f"{where}.action {action!r} not in {ACTIONS}")
            continue
        if action == "add":
            if entry.get("bucket") not in ADD_BUCKETS:
                problems.append(f"{where}: add bucket {entry.get('bucket')!r} not in {ADD_BUCKETS}")
            if not str(entry.get("file", "")).strip() or not str(entry.get("text", "")).strip():
                problems.append(f"{where}: add requires file and text")
        else:
            fid = entry.get("id")
            if not isinstance(fid, str) or not re.match(r"^F\d+$", fid):
                problems.append(f"{where}: {action} requires an F<n> id")
            elif fid in known_ids:
                pass
            elif fid in resolved_ids and action in REOPENING_ACTIONS:
                pass  # a ✅ row the model is reopening (pulumi/docs#21395: fix reverted)
            elif fid in resolved_ids:
                problems.append(f"{where}: {fid} is already resolved; use reopen/accept/hold/retext on it")
            else:
                problems.append(f"{where}: {fid} is not an open finding on this review")
            if action == "reopen" and not str(entry.get("reason", "")).strip():
                problems.append(f"{where}: reopen requires a reason")
        if action == "promote" and entry.get("to") not in ("author-answer", "outstanding"):
            problems.append(f"{where}: promote target {entry.get('to')!r} invalid")
        if action in ("concede", "hold", "accept", "promote") and not str(entry.get("reason", "")).strip():
            problems.append(f"{where}: {action} requires a reason")
        if action == "retext" and not str(entry.get("text", "")).strip():
            problems.append(f"{where}: retext requires text")
        if action == "retext" and "detail" in entry:
            detail = entry.get("detail")
            if not isinstance(detail, dict):
                problems.append(f"{where}: retext.detail must be an object {{why, fix[, keep]}}")
            else:
                for key in ("why", "fix"):
                    if not str(detail.get(key, "")).strip():
                        problems.append(f"{where}: retext.detail.{key} is required")
                if "keep" in detail and not str(detail.get("keep", "")).strip():
                    problems.append(f"{where}: retext.detail.keep must be non-empty when present")
        if action == "resolve" and not str(entry.get("annotation", "")).strip():
            problems.append(f"{where}: resolve requires an annotation")
    return problems


def _collect_rows(author_body: str, brief_body: str) -> dict[str, dict]:
    """id → {bucket, doc, parsed, raw} for every open finding row."""
    rows: dict[str, dict] = {}
    for doc, body, headings in (
        ("author", author_body, be.AUTHOR_SECTIONS),
        ("brief", brief_body, be.BRIEF_SECTIONS),
    ):
        for bucket, _idx, parsed, raw in be._walk(body, headings, doc):
            if parsed["id"] == "F?":
                raise UpdateError(f"{doc}: un-numbered F? row on a published card: {raw!r}")
            rows[parsed["id"]] = {"bucket": bucket, "doc": doc, "parsed": parsed, "raw": raw}
    return rows


def _collect_resolved_rows(author_body: str) -> dict[str, dict]:
    """id → {parsed, raw} for every ✅ Resolved row (the reopen source)."""
    out: dict[str, dict] = {}
    for _bucket, _idx, parsed, raw in be._walk(author_body, RESOLVED_SECTION, "author"):
        if parsed and parsed["id"] != "F?":
            out[parsed["id"]] = {"parsed": parsed, "raw": raw}
    return out


def _reopen_row(fid: str, resolved: dict, prior_findings: dict) -> dict:
    """Rebuild an open row from a ✅ row: the cell minus its resolve/concede
    annotation, in the bucket the prior evidence record names (🚨 when there
    is no record — the documented degraded path)."""
    parsed = dict(resolved["parsed"])
    prior = prior_findings.get(fid) or {}
    bucket = prior.get("bucket") if prior.get("bucket") in _BUCKET_RANK else "outstanding"
    # The text comes from the ✅ cell itself (the evidence record's text for
    # a resolved finding carries the annotation too); prior evidence supplies
    # the bucket and file.
    parsed["body"] = strip_resolution(parsed["body"])
    if not parsed.get("file") and prior.get("file"):
        parsed["file"] = prior["file"]
    return {"bucket": bucket, "doc": "brief" if bucket == "reviewer-check" else "author",
            "parsed": parsed, "raw": resolved["raw"], "reopened": True}


def backfill_resolved_dispositions(state: dict, resolved_rows: list[str], *,
                                   sha: str = "", now: datetime | None = None) -> dict:
    """Give every ✅ Resolved row a REVIEW_STATE disposition it lacks.

    The contract (compose-review.py's note under the block, Sentinel G2,
    review-worklist.py) is that the block is the complete disposition
    record. A ✅ row with no entry breaks it: the row is closed on screen and
    open by the letter of the block. A `concede:` cell backfills to
    `not-applicable` (the concede action's own mapping), anything else to
    `fixed`. Existing entries are never touched — a human's answer wins.
    """
    findings = state.get("findings", {})
    for line in resolved_rows:
        parsed = cr.parse_finding_line(line)
        if not parsed or parsed["id"] == "F?" or parsed["id"] in findings:
            continue
        body = parsed["body"]
        if CONCEDE_SEP in body:
            reason = body.split(CONCEDE_SEP, 1)[1].strip() or "conceded"
            state = review_state.set_disposition(
                state, parsed["id"], "not-applicable", actor="update-lane",
                note=f"conceded: {reason}", sha=sha, now=now)
        else:
            state = review_state.set_disposition(
                state, parsed["id"], "fixed", actor="update-lane", sha=sha, now=now)
        findings = state.get("findings", {})
    return state


# ---- brief/summary drift after a rework --------------------------------
#
# The brief's "What this PR changes" bullets and Review-confidence notes, and
# the author card's one-sentence summary, are composed once by the full
# review and carried verbatim by every refresh. After a rework they describe
# a diff that no longer exists: #21801's brief still listed
# `use-terraform-module.md` (moved out of the PR), its confidence notes said
# "→ see F1" about a conceded finding, #21798/#21799/#21828 pointed at an
# empty ⚠️ list, and #21790's card said "these four need a source from you"
# under "nothing blocks merge". The model may send a new `summary` or new
# `changes` bullets, but when it sends neither, nothing makes the carried
# text agree with the live card. These repairs are
# deterministic and only ever REMOVE or neutralize a statement the card
# itself now contradicts; they never write new analysis.

_CHANGES_BULLET_RE = re.compile(r"^> - `([^`]+)` — ")
_CONF_ROW_RE = re.compile(r"^(> \| [^|]+\| [^|]+\| )(.*?)( \|\s*)$")
_POINTER_RE = re.compile(r"→ see|list below|row below|on the author'?s card|⚠️ list", re.I)
_FID_RE = re.compile(r"\bF(\d+)\b")
SETTLED_NOTE = "Settled since this was written — see ✅ Resolved on the author card."
# The summary names open work FOR THE AUTHOR: an ask addressed to them
# about a counted set of items ("these four need a source from you").
# Only consulted when nothing blocks — a card with open items may say so.
# Deliberately narrow, because a match deletes the sentence. An ask phrase
# alone isn't enough: summaries describe what a PR's page asks of ITS reader
# ("steps that need your input from the IdP console", "what you need to
# configure"), and say that work is done ("nothing more is needed from
# you"). So the sentence also needs a count of items and no negation; a
# count alone isn't enough either ("checked two claims … confirmed both").
_ASK_RE = re.compile(
    r"\bfrom you\b|\bonly you can\b|\bwaiting on you\b"
    r"|\b(need|needs|needing|awaiting|await) your "
    r"(answer|confirmation|input|source|decision|call|review|reply)s?\b",
    re.I)
_COUNT_RE = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten|both|these|those)\b", re.I)
_NEGATED_RE = re.compile(r"\b(nothing|none|no longer|no more|not needed)\b", re.I)


def _names_open_work(text: str) -> bool:
    return bool(_ASK_RE.search(text) and _COUNT_RE.search(text) and not _NEGATED_RE.search(text))


# A "What this PR changes" bullet names a file when its lead is one token
# with a slash or an extension. Anything else (`restamp_body()`,
# `review:stale`, `pinned-comment.sh prune-legacy`) isn't a path, and the
# file list can't say whether the PR still changes it.
_PATHLIKE_RE = re.compile(r"^[\w.@+-]*(/[\w.@+-]*)*$")
_EXT_RE = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,7}$")
_CHANGES_HEAD_RE = re.compile(r"^> \*\*What this PR changes:?\*\*")


def _names_a_file(name: str) -> bool:
    # `@pulumi/aws` has a slash but is a package, not a path, and
    # `/docs/iac/concepts/stacks/` is a site URL, not a repo path.
    return (not name.startswith(("@", "/")) and bool(_PATHLIKE_RE.match(name))
            and ("/" in name or bool(_EXT_RE.search(name))))


def _still_changed(name: str, pr_files: list[str]) -> bool:
    if name.endswith("/"):
        return any(p.startswith(name) or ("/" + name) in p for p in pr_files)
    return any(p == name or p.endswith("/" + name) for p in pr_files)


def prune_changes_bullets(brief: str, pr_files: list[str] | None) -> tuple[str, list[str]]:
    """Drop "What this PR changes" bullets naming a file the PR no longer
    changes. Only bullets inside that block whose lead names a file (see
    `_names_a_file`) are candidates; a file survives when any PR path equals
    it or ends with `/<it>`, a directory (`dir/`) while any PR path sits
    under it. No file list → no change."""
    if not pr_files:
        return brief, []
    dropped = []
    out = []
    in_block = False
    for line in brief.splitlines():
        if _CHANGES_HEAD_RE.match(line):
            in_block = True
        elif in_block and (not line.startswith(">") or line.startswith("> **")):
            in_block = False
        m = _CHANGES_BULLET_RE.match(line) if in_block else None
        if m:
            name = m.group(1).strip()
            if _names_a_file(name) and not _still_changed(name, pr_files):
                dropped.append(name)
                continue
        out.append(line)
    return "\n".join(out) + ("\n" if brief.endswith("\n") else ""), dropped


def replace_changes_bullets(brief: str, bullets: list[str]) -> tuple[str, bool]:
    """Swap the bullets under the brief's "What this PR changes" for
    `bullets`. Only the bullet run under the label changes: the sentences
    after it and the confidence table stay. Returns (brief, False) when the
    brief has no such label."""
    lines = brief.splitlines()
    head = next((i for i, ln in enumerate(lines) if _CHANGES_HEAD_RE.match(ln)), None)
    if head is None:
        return brief, False
    n = len(lines)
    i = head + 1
    while i < n and lines[i].strip() == ">":
        i += 1
    in_run = False
    # A wrapped bullet continues on `>` lines indented past the marker.
    while i < n and (lines[i].startswith("> - ")
                     or (in_run and lines[i].startswith(">  ") and lines[i].strip() != ">")):
        in_run = True
        i += 1
    while i < n and lines[i].strip() == ">":
        i += 1
    new = [">", *(f"> - {b}" for b in bullets)]
    if i < n and lines[i].startswith(">"):
        new.append(">")
    lines[head + 1:i] = new
    return "\n".join(lines) + ("\n" if brief.endswith("\n") else ""), True


def settle_confidence_pointers(brief: str, open_ids: set[str], open_checks: bool,
                               open_author: bool | None = None) -> tuple[str, int]:
    """A Review-confidence note that points at a finding which is no longer
    open (by id), or at a ⚠️ list / author card with nothing open on it,
    is replaced by SETTLED_NOTE. The level cell is left alone."""
    n = 0
    out = []
    for line in brief.splitlines():
        m = _CONF_ROW_RE.match(line)
        if m and _POINTER_RE.search(m.group(2)) and m.group(2).strip() != SETTLED_NOTE:
            note = m.group(2)
            ids = {f"F{x}" for x in _FID_RE.findall(note)}
            if ids:
                stale = not (ids & open_ids)
            elif re.search(r"author'?s card", note, re.I):
                stale = not (open_author if open_author is not None else open_ids)
            else:
                stale = not open_checks
            if stale:
                line = f"{m.group(1)}{SETTLED_NOTE}{m.group(3)}"
                n += 1
        out.append(line)
    return "\n".join(out) + ("\n" if brief.endswith("\n") else ""), n


def drop_stale_summary(author: str, n_blocking: int) -> tuple[str, bool]:
    """With nothing blocking, an italic summary that still names open work
    for the author contradicts the header right above it; remove it (the
    header and sections carry the live state). Anything else is kept."""
    if n_blocking:
        return author, False
    lines = author.splitlines()
    for i, ln in enumerate(lines):
        st = ln.strip()
        if st.startswith("_") and st.endswith("_") and len(st) > 2 and not st.startswith("_No ") \
                and not st.startswith("_Nothing") and _names_open_work(st.strip("_")):
            del lines[i]
            if i < len(lines) and not lines[i].strip() and i > 0 and not lines[i - 1].strip():
                del lines[i]
            return "\n".join(lines) + ("\n" if author.endswith("\n") else ""), True
        if st.startswith("### "):
            break  # the summary sits above the first section
    return author, False


def refresh_carried_text(brief: str, author: str, state: dict, n_blocking: int,
                         pr_files: list[str] | None) -> tuple[str, str]:
    """Apply the three drift repairs above against the live cards."""
    answered = set((state or {}).get("findings", {}))
    open_author = {r[0] for r in (_walk_ids(author, be.AUTHOR_SECTIONS, "author"))} - answered
    open_checks = bool(_walk_ids(brief, be.BRIEF_SECTIONS, "brief"))
    open_ids = open_author | {r[0] for r in _walk_ids(brief, be.BRIEF_SECTIONS, "brief")}
    brief, dropped = prune_changes_bullets(brief, pr_files)
    brief, settled = settle_confidence_pointers(brief, open_ids, open_checks, bool(open_author))
    author, gone = drop_stale_summary(author, n_blocking)
    notes = []
    if dropped:
        notes.append("dropped change bullet(s) for files no longer in the PR: " + ", ".join(dropped))
    if settled:
        notes.append(f"{settled} review-confidence note(s) pointed at settled findings")
    if gone:
        notes.append("removed a summary sentence that named open work under 'nothing blocks merge'")
    if notes:
        print("::notice::apply-update: " + "; ".join(notes), file=sys.stderr)
    return brief, author


def _walk_ids(body: str, headings, doc: str) -> list[tuple[str]]:
    return [(parsed["id"],) for _b, _i, parsed, _raw in be._walk(body, headings, doc)
            if parsed and parsed.get("id") != "F?"]


def _collect_resolved(author_body: str) -> list[str]:
    lines = author_body.splitlines()
    out: list[str] = []
    in_section = False
    for line in lines:
        if line.startswith(RESOLVED_HEADING):
            in_section = True
            continue
        if in_section and be.is_section_terminator(line):
            break
        if in_section and line.startswith("|") and not cr.is_table_furniture(line):
            out.append(line)
    return out


def replace_summary(body: str, text: str) -> str:
    """Swap the author card's italic one-sentence summary for `text`.

    The summary is the first single-line `_…_` paragraph between the H2
    header and the first section heading (the browser hint is also italic
    but sits below the tables, and starts with its own fixed prefix). A card
    with no summary line gets one after the orienting callout rather than
    silently dropping the model's refresh."""
    text = " ".join(text.split()).strip("_ ")
    lines = body.splitlines()
    head = next((i for i, ln in enumerate(lines) if _AUTHOR_REV_RE.match(ln)), None)
    if head is None:
        return body
    end = next((i for i in range(head + 1, len(lines)) if lines[i].startswith("### ")), len(lines))
    for i in range(head + 1, end):
        ln = lines[i]
        if (len(ln) > 2 and ln.startswith("_") and ln.endswith("_")
                and not ln.startswith(cr.V3_BROWSER_HINT_PREFIX)):
            lines[i] = f"_{text}_"
            break
    else:
        # Right after the orienting callout (or the header, if it has none).
        at = head + 1
        callout = [i for i in range(head + 1, end) if lines[i].startswith(">")]
        if callout:
            at = callout[-1] + 1
        lines[at:at] = ["", f"_{text}_"]
    return "\n".join(lines) + ("\n" if body.endswith("\n") else "")


def _render_row(fid: str, ref: str, file: str, body: str,
                link_base: str = "", edit_base: str = "") -> str:
    return cr.render_finding_row(fid, ref=ref, file=file, body=body,
                                 link_base=link_base, edit_base=edit_base)


def _strip_detail_blocks(body: str) -> tuple[str, dict[str, list[str]]]:
    """Remove every `#### F<n> · Do this` block; return (body, id → block lines).

    Blocks are re-inserted after their finding's table at render time, so a
    resolved/conceded finding's block drops and a promoted finding's block
    moves with its row."""
    spans, _texts = be.collect_detail_blocks(body)
    lines = body.splitlines()
    blocks: dict[str, list[str]] = {}
    drop: set[int] = set()
    for fid, (start, end) in spans.items():
        blocks[fid] = lines[start:end]
        drop.update(range(start, end))
        # swallow one leading blank line so stripping is symmetric with insertion
        if start > 0 and start - 1 not in drop and not lines[start - 1].strip():
            drop.add(start - 1)
    kept = [ln for i, ln in enumerate(lines) if i not in drop]
    return "\n".join(kept) + ("\n" if body.endswith("\n") else ""), blocks


# The rubber-stamp **Facts** bullet is re-derived by build-evidence.py
# (shared with the initial lane, which has the same post-disposition drift).
refresh_facts_line = be.refresh_facts_line


def _rebuild_detail_block(fid: str, old: list[str], detail: dict) -> list[str]:
    """A retext with `detail` refreshes the finding's Do-this block: the
    verbatim line is kept (the flagged text didn't change), Why/Fix/keep are
    replaced — same shape as the composer scaffold."""
    # Accept both the bulleted form and the pre-2026-09-11 paragraph form
    # (cards rendered before the change stay live); always emit bullets.
    verbatim = next((ln for ln in old if _unbullet(ln).startswith("**Line (verbatim):**")), None)
    out = [f"#### {fid} · Do this", ""]
    if verbatim:
        out.append(f"- {_unbullet(verbatim)}")
    out.append(f"- **Why:** {str(detail['why']).strip()}")
    out.append(f"- **Fix:** {str(detail['fix']).strip()}")
    keep = str(detail.get("keep", "")).strip()
    if keep:
        out.append(f"- **If you'd rather keep it:** {keep}")
    # A group question's claim list (or the pointer a fit left in its place)
    # isn't part of Why/Fix; carry it over or the retext loses it.
    tail = _group_list_tail(old)
    if tail:
        out += ["", *tail]
    return out


def _group_list_tail(block: list[str]) -> list[str]:
    for i, ln in enumerate(block):
        if be._GROUP_POINTER_RE.match(ln.strip()):
            return [ln]
        if (ln == "<details>" and i + 1 < len(block)
                and block[i + 1].endswith(cr.GROUP_LIST_SUMMARY_SUFFIX)):
            end = next((j for j in range(i + 2, len(block)) if block[j] == "</details>"), None)
            return block[i:end + 1] if end is not None else []
    return []


def _unbullet(line: str) -> str:
    """`- **Why:** …` → `**Why:** …`; a non-bulleted line is returned as-is."""
    return line[2:] if line.startswith("- ") else line


def apply(
    author_body: str,
    brief_body: str,
    update: dict,
    *,
    head_sha: str,
    actor: str,
    auto: bool,
    repo: str = "",
    pr: int = 0,
    now: datetime | None = None,
    head_repo: str = "",
    head_branch: str = "",
    prior: dict | None = None,
) -> tuple[str, str, dict, dict]:
    """Returns (author_out, brief_out, model_state, applied_report)."""
    prior_findings = {f["id"]: f for f in (prior or {}).get("findings", []) if isinstance(f, dict) and f.get("id")}
    now = now or datetime.now(timezone.utc)
    today = now.date().isoformat()
    timestamp = now.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    link_base = (f"https://github.com/{repo}/pull/{pr}/files"
                 if repo and pr else "")
    edit_base = (f"https://github.com/{head_repo}/edit/{head_branch}/"
                 if head_repo and head_branch else "")
    # Display revision: the card's own vN + 1. Equals the evidence history
    # length in the healthy path, and still counts correctly when the prior
    # evidence object was unavailable (degraded update).
    m_rev = _AUTHOR_REV_RE.search(author_body)
    new_rev = (int(m_rev.group(1)) + 1) if m_rev else 2

    author_body = _BANNER_RE.sub("", author_body)
    # A nothing-for-you card publishes without 🚨/❓; restore them so a
    # reopened, added, or promoted row has a section to land in.
    author_body = be.ensure_author_sections(author_body)
    fitted = be.was_fitted(author_body)
    author_body, detail_blocks = _strip_detail_blocks(author_body)
    rows = _collect_rows(author_body, brief_body)
    if fitted:
        # The last publish ran over budget and shed blocks; bring them back
        # from evidence, and main() sheds again only what still doesn't fit.
        detail_blocks = be.restore_shed_blocks(
            detail_blocks,
            [fid for fid, r in rows.items()
             if r["doc"] == "author" and r["bucket"] in ("outstanding", "author-answer")],
            prior_findings)
    resolved_rows = _collect_resolved(author_body)
    resolved_by_id = _collect_resolved_rows(author_body)
    reopened: list[str] = []
    state = review_state.parse_state(author_body)
    if state is None:
        raise UpdateError("author card has no REVIEW_STATE block")
    high_water = int(state.get("high_water", 0))

    update, repairs = normalize_update(update)
    if repairs:
        print("::warning::apply-update repaired the patch envelope: " + "; ".join(repairs),
              file=sys.stderr)
    update, dropped_targets = drop_stale_targets(update, set(rows), set(resolved_by_id))
    if dropped_targets:
        print("::warning::apply-update dropped action(s) on findings this card no longer has open: "
              + "; ".join(dropped_targets), file=sys.stderr)
    problems = validate_update(update, set(rows), set(resolved_by_id))
    if problems:
        raise UpdateError("; ".join(problems))

    actions = list(update.get("findings", []))
    dropped: list[str] = []
    if auto:
        kept = []
        for entry in actions:
            if entry.get("action") in AUTO_FORBIDDEN:
                dropped.append(f"{entry.get('action')} {entry.get('id', '(new)')}")
            else:
                kept.append(entry)
        actions = kept
        if dropped:
            print(
                "::warning::apply-update --auto dropped adjudication action(s): "
                + ", ".join(dropped)
                + " — auto-refresh is strictly fix-response",
                file=sys.stderr,
            )

    disposition_state = review_state.empty_state()
    disposition_state["high_water"] = high_water

    for entry in actions:
        action = entry["action"]
        if action == "add":
            high_water += 1
            fid = f"F{high_water}"
            ref = ""
            lines_val = entry.get("lines")
            if isinstance(lines_val, list) and lines_val:
                ref = f"L{lines_val[0]}"
                if len(lines_val) > 1 and lines_val[1] != lines_val[0]:
                    ref += f"-{lines_val[1]}"
            rows[fid] = {
                "bucket": entry["bucket"],
                "doc": "brief" if entry["bucket"] == "reviewer-check" else "author",
                "parsed": {"id": fid, "ref": ref, "file": entry["file"],
                           "body": entry["text"].strip()},
                "raw": "",
                "added": True,
            }
            continue

        fid = entry["id"]
        if fid not in rows and fid in resolved_by_id:
            # A ✅ row coming back: its fix was reverted, or it was resolved
            # too early. Rebuild the open row, drop it from the ✅ table, and
            # remember to clear the lane's own `fixed` record below.
            rows[fid] = _reopen_row(fid, resolved_by_id[fid], prior_findings)
            resolved_rows = [ln for ln in resolved_rows if not ln.startswith(f"| **{fid}** |")]
            reopened.append(fid)
        row = rows[fid]
        if action == "reopen":
            reason = entry["reason"].strip()
            text = str(entry.get("text", "")).strip()
            if text:
                row["parsed"]["body"] = text
            elif reason and reason not in row["parsed"]["body"]:
                row["parsed"]["body"] = row["parsed"]["body"].rstrip() + f" — reopened: {reason}"
            if isinstance(entry.get("detail"), dict):
                detail_blocks[fid] = _rebuild_detail_block(fid, detail_blocks.get(fid, []), entry["detail"])
        elif action == "resolve":
            annotation = entry["annotation"].strip()
            resolved_rows.append(_render_row(
                fid, row["parsed"]["ref"], row["parsed"]["file"],
                f"{row['parsed']['body']}{RESOLVE_SEP}{annotation}",
                link_base=link_base))
            del rows[fid]
            disposition_state = review_state.set_disposition(
                disposition_state, fid, "fixed",
                actor="update-lane", sha=head_sha[:12], now=now)
        elif action == "concede":
            reason = entry["reason"].strip()
            resolved_rows.append(_render_row(
                fid, row["parsed"]["ref"], row["parsed"]["file"],
                f"{row['parsed']['body']}{CONCEDE_SEP}{reason}",
                link_base=link_base))
            del rows[fid]
            disposition_state = review_state.set_disposition(
                disposition_state, fid, "not-applicable",
                actor="update-lane", note=f"conceded: {reason}",
                sha=head_sha[:12], now=now)
        elif action == "hold":
            # The author answered and the model still disagrees: that is a
            # judgment call for the human reviewer, not a lock on the author.
            # The row moves to the brief's ⚠️ list carrying the canonical
            # shield (scrape-review-outcomes keys on it) plus the hold reason,
            # and the author's answer is recorded as `refuted` so the merge
            # gate stops counting it — the promise footer-author.md makes
            # ("it stops blocking merge in both cases").
            reason = entry["reason"].strip()
            shield = f"🛡️ **Disputed by {actor} on {today}, model held.** {reason}"
            if "model held" not in row["parsed"]["body"]:
                row["parsed"]["body"] = row["parsed"]["body"].rstrip() + " " + shield
            row["bucket"] = "reviewer-check"
            row["doc"] = "brief"
            disposition_state = review_state.set_disposition(
                disposition_state, fid, "refuted",
                actor=actor, note=reason, sha=head_sha[:12], now=now)
        elif action == "accept":
            # The author accepted the finding as-is (the footer's third verb).
            # Their to-do is done — but a knowingly-shipped finding is exactly
            # what the human reviewer should weigh, so the row moves to the
            # brief's ⚠️ list with a ✋ marker, and REVIEW_STATE records
            # `accepted` (bulk-flagged when the mention accepted everything).
            reason = entry["reason"].strip()
            marker = f"✋ **Accepted as-is by {actor} on {today}.** {reason}"
            if "Accepted as-is by" not in row["parsed"]["body"]:
                row["parsed"]["body"] = row["parsed"]["body"].rstrip() + " " + marker
            row["bucket"] = "reviewer-check"
            row["doc"] = "brief"
            disposition_state = review_state.set_disposition(
                disposition_state, fid, "accepted",
                actor=actor, note=reason, sha=head_sha[:12],
                bulk=bool(entry.get("bulk", False)), now=now)
        elif action == "promote":
            target = entry["to"]
            if _BUCKET_RANK[target] < _BUCKET_RANK[row["bucket"]]:
                raise UpdateError(
                    f"promote {fid}: {row['bucket']} → {target} is not upward — promote-only")
            # Equal is a no-op: a reopened row already sits at 🚨 when the
            # evidence record is missing, and a promote to 🚨 must not error.
            row["bucket"] = target
            row["doc"] = "brief" if target == "reviewer-check" else "author"
        elif action == "retext":
            row["parsed"]["body"] = entry["text"].strip()
            if isinstance(entry.get("detail"), dict):
                # A reopened row has no block (resolving it dropped one);
                # _rebuild_detail_block tolerates an empty `old`.
                detail_blocks[fid] = _rebuild_detail_block(fid, detail_blocks.get(fid, []), entry["detail"])

    # Merge action-implied dispositions with the LIVE card's state — whatever
    # another run published while the model worked survives unless this run
    # is newer.
    merged_state = review_state.merge_states(state, disposition_state)
    merged_state["high_water"] = max(merged_state["high_water"], high_water)
    # A reopened finding sheds the lane's own machine-recorded `fixed` entry,
    # or it would still count as answered. A human's disposition (one an
    # earlier run recorded, or an accept/hold applied above) is kept — newer
    # wins in the merge, and an answered finding stays answered.
    for fid in reopened:
        live = merged_state["findings"].get(fid)
        if isinstance(live, dict) and live.get("actor") == "update-lane" and fid not in disposition_state["findings"]:
            del merged_state["findings"][fid]
    merged_state = backfill_resolved_dispositions(
        merged_state, resolved_rows, sha=head_sha[:12], now=now)

    author_out = _render_doc(author_body, rows, resolved_rows, doc="author",
                             link_base=link_base, edit_base=edit_base,
                             detail_blocks=detail_blocks)
    if resolved_rows and RESOLVED_HEADING not in author_out:
        # the composer omits ✅ Resolved while empty — insert it on first resolve
        a_lines = author_out.splitlines()
        at = next((i for i, ln in enumerate(a_lines) if ln.startswith(cr.EVIDENCE_LINE_PREFIXES)), len(a_lines))
        a_lines[at:at] = [RESOLVED_HEADING, "", *cr.render_resolved_block(resolved_rows), ""]
        author_out = "\n".join(a_lines) + ("\n" if author_out.endswith("\n") else "")
    brief_out = _render_doc(brief_body, rows, resolved_rows, doc="brief",
                            link_base=link_base)

    open_findings = [{"id": fid, "bucket": r["bucket"],
                      "text": r["parsed"]["body"]}
                     for fid, r in sorted(rows.items(), key=lambda kv: int(kv[0][1:]))
                     if r["bucket"] in ("outstanding", "author-answer")]
    brief_out = cr.replace_waiting_block(
        brief_out, open_findings, merged_state.get("findings", {}))
    author_out = review_state.replace_block(author_out, merged_state)
    # Blocking = author-card rows WITHOUT a disposition: an answer an earlier
    # run recorded must not be counted back in.
    n_blocking = be.count_blocking(open_findings, merged_state.get("findings", {}))
    author_out = be._fix_header(author_out, n_blocking, rev=new_rev)
    _contrib = cr.contributing_url_for(repo)
    author_out = be.restamp_footer(author_out, cr.render_author_footer(_contrib, n_blocking))
    brief_out = be.restamp_footer(brief_out, cr.render_reviewer_footer(_contrib))
    brief_out = be.restamp_brief_orient(brief_out)
    author_out = be.drop_empty_author_sections(author_out)
    if str(update.get("summary") or "").strip():
        author_out = replace_summary(author_out, update["summary"])
    if update.get("changes"):
        brief_out, swapped = replace_changes_bullets(brief_out, update["changes"])
        if not swapped:
            print("::warning::apply-update: the brief has no 'What this PR changes' block; "
                  "`changes` was not applied", file=sys.stderr)
    author_out = _HEAD_RE.sub(f"<!-- CLAUDE_REVIEW_HEAD {head_sha} -->", author_out, count=1)
    brief_out = _BRIEF_HEADER_RE.sub(
        f"## Reviewer's guide v{new_rev} — not for the author", brief_out, count=1)
    new_sub = f"<sub>Review v{new_rev} · updated {timestamp} · head commit {head_sha[:7]}</sub>"
    author_out = _SUB_RE.sub(new_sub, author_out, count=1)
    brief_out = _SUB_RE.sub(new_sub, brief_out, count=1)

    # Section replacement pads with blank lines; without this a card grows a
    # blank line per refresh (observed on the fork after one update).
    author_out = author_out.rstrip("\n") + "\n"
    brief_out = brief_out.rstrip("\n") + "\n"
    report = {
        "blocking": n_blocking,
        "resolved": len(resolved_rows),
        "dropped_in_auto": dropped,
        "reopened": reopened,
        "high_water": merged_state["high_water"],
        "timestamp": timestamp,
    }
    return author_out, brief_out, merged_state, report


def _render_doc(body: str, rows: dict[str, dict], resolved_rows: list[str], doc: str,
                link_base: str = "", edit_base: str = "",
                detail_blocks: dict[str, list[str]] | None = None) -> str:
    """Re-render the finding sections of one card, everything else verbatim.

    Rows carry no display state — REVIEW_STATE is the state, the section a
    row lives in is the display.
    """
    if doc == "author":
        # The browser hint is re-derived below: present iff the card still
        # has rows to edit (an emptied card kept an orphaned hint on the fork).
        body = _HINT_RE.sub("", body)
    lines = body.splitlines()
    headings = be.AUTHOR_SECTIONS if doc == "author" else be.BRIEF_SECTIONS
    spans = be._sections(body, headings)
    if doc == "author":
        spans = spans + _resolved_span(lines)
    author_rows_left = any(by_bucket_key in ("outstanding", "author-answer")
                           for by_bucket_key in
                           {r["bucket"] for r in rows.values() if r["doc"] == "author"})

    by_bucket: dict[str, list[str]] = {}
    for fid in sorted(rows, key=lambda f: int(f[1:])):
        row = rows[fid]
        if row["doc"] != doc:
            continue
        by_bucket.setdefault(row["bucket"], []).append(_render_row(
            fid, row["parsed"]["ref"], row["parsed"]["file"], row["parsed"]["body"],
            link_base=link_base, edit_base=edit_base))
        by_bucket.setdefault(row["bucket"] + ":ids", []).append(fid)

    def _table(rows_out: list[str]) -> list[str]:
        return [cr.FINDING_TABLE_HEADER, cr.FINDING_TABLE_SEPARATOR, *rows_out]

    replacements: list[tuple[int, int, list[str]]] = []
    for bucket, start, end in spans:
        if bucket == "resolved":
            new_lines = cr.render_resolved_block(resolved_rows) if resolved_rows else [RESOLVED_PLACEHOLDER]
        else:
            bucket_rows = by_bucket.get(bucket)
            empty = SECTION_EMPTY.get(bucket, "")
            if bucket == "reviewer-check":
                # A stances H4 directly below the ⚠️ span still needs a human
                # eye; the sentinel says so (same rule as the composer).
                empty = cr.empty_checks_sentinel(end < len(lines) and lines[end].startswith(cr.STANCES_HEADING))
            new_lines = _table(bucket_rows) if bucket_rows else [empty]
            if doc == "author" and detail_blocks:
                for fid in by_bucket.get(bucket + ":ids", []):
                    if fid in detail_blocks:
                        new_lines = new_lines + [""] + detail_blocks[fid]
            if doc == "author" and bucket == "author-answer" and edit_base and author_rows_left:
                new_lines = new_lines + ["", cr.V3_BROWSER_HINT]
        replacements.append((start, end, [""] + new_lines + [""]))

    for start, end, new_lines in sorted(replacements, reverse=True):
        lines[start:end] = new_lines
    return "\n".join(lines) + ("\n" if body.endswith("\n") else "")


def _resolved_span(lines: list[str]) -> list[tuple[str, int, int]]:
    for i, line in enumerate(lines):
        if line.startswith(RESOLVED_HEADING):
            end = len(lines)
            for j in range(i + 1, len(lines)):
                if be.is_section_terminator(lines[j]):
                    end = j
                    break
            return [("resolved", i + 1, end)]
    return []


def assemble_evidence(
    prior: dict | None,
    author_out: str,
    brief_out: str,
    merged_state: dict,
    update: dict,
    *,
    repo: str,
    pr: int,
    head_sha: str,
    run_id: str,
    timestamp: str,
) -> dict:
    rows = _collect_rows(author_out, brief_out)
    prior_findings = {f["id"]: f for f in (prior or {}).get("findings", [])}
    _spans, detail_texts = be.collect_detail_blocks(author_out)
    findings: list[dict] = []
    for fid in sorted(rows, key=lambda f: int(f[1:])):
        row = rows[fid]
        carried = prior_findings.get(fid, {})
        body_text = row["parsed"]["body"]
        if "model held" in body_text:
            status = "disputed-held"
        elif "Accepted as-is by" in body_text:
            status = "accepted-as-is"
        else:
            status = "open"
        record = {
            "id": fid,
            "bucket": row["bucket"],
            "file": row["parsed"]["file"] or carried.get("file") or "(unknown)",
            "text": row["parsed"]["body"],
            "origin": carried.get("origin") or "model",
            "status": status,
            "disposition": merged_state["findings"].get(fid) or carried.get("disposition"),
        }
        lines_val = cr._lines_from_ref(row["parsed"]["ref"])
        if lines_val:
            record["lines"] = lines_val
        elif carried.get("lines"):
            record["lines"] = carried["lines"]
        detail = detail_texts.get(fid) or carried.get("detail")
        if detail:
            record["detail"] = detail
        if carried.get("members"):
            record["members"] = carried["members"]
        findings.append(record)
    # ✅ rows and prior preexisting carry through with their terminal status.
    resolved_ids = set()
    for line in _collect_resolved(author_out):
        parsed = cr.parse_finding_line(line)
        if not parsed or parsed["id"] in rows:
            continue
        resolved_ids.add(parsed["id"])
        carried = prior_findings.get(parsed["id"], {})
        conceded = "concede" in parsed["body"].lower()
        resolved = {
            "id": parsed["id"],
            "bucket": carried.get("bucket") or "outstanding",
            "file": parsed["file"] or carried.get("file") or "(unknown)",
            "text": parsed["body"],
            "origin": carried.get("origin") or "model",
            "status": "conceded" if conceded else "resolved",
            "disposition": merged_state["findings"].get(parsed["id"]) or carried.get("disposition"),
        }
        if carried.get("members"):
            resolved["members"] = carried["members"]
        findings.append(resolved)
    for fid, f in prior_findings.items():
        if f.get("bucket") == "preexisting" and fid not in rows and fid not in resolved_ids:
            findings.append(f)

    # main() hands this the patch as the model wrote it, so fit the line here
    # too; apply() already logged the repair.
    history_line, _ = clip_one_line(str(update["history_summary"]), HISTORY_SUMMARY_MAX)
    entry = {"ts": timestamp, "summary": history_line, "sha": head_sha[:12]}
    evidence = {
        "schema_version": 1,
        "repo": repo,
        "pr": pr,
        "head_sha": head_sha,
        "run_id": run_id,
        "generated_at": timestamp,
        "high_water": merged_state["high_water"],
        "findings": findings,
        "trail": (prior or {}).get("trail", []),
        "investigation_log": (prior or {}).get("investigation_log", {}),
        "history": list((prior or {}).get("history", [])) + [entry],
    }
    for key in ("editorial_balance", "triaged", "confidence", "summary", "stances"):
        if prior and key in prior:
            evidence[key] = prior[key]
    # NOT carried from `prior`: derived from the card being published, the
    # same way build-evidence derives it, so the count can only ever describe
    # the block a reader sees. The refresh passes that block through verbatim
    # today, but a prior record written before `[nit]` bullets existed held a
    # Vale-only count, and nothing about the card should depend on that.
    n_style, n_nits = be.count_style_bullets(author_out)
    evidence["style_suggestions_count"] = n_style + n_nits
    if prior is None:
        evidence["degraded"] = "prior-evidence-unavailable"
    problems = validate_evidence_mod.validate_evidence(evidence)
    if problems:
        raise UpdateError("assembled evidence invalid: " + "; ".join(problems))
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--author-card", required=False)
    parser.add_argument("--brief-card", required=False)
    parser.add_argument("--update", required=False)
    parser.add_argument("--prior-evidence", default=None)
    parser.add_argument("--head-sha", required=False)
    parser.add_argument("--actor", required=False, default="update-lane")
    parser.add_argument("--repo", default="")
    parser.add_argument("--pr", type=int, default=0)
    parser.add_argument("--run-id", default="")
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--author-out", default=".review-card-author.out.md")
    parser.add_argument("--brief-out", default=".review-card-brief.out.md")
    parser.add_argument("--evidence-out", default=".review-evidence.json")
    parser.add_argument("--head-repo", default="", help="head repo full name for ✏️ edit links")
    parser.add_argument("--head-branch", default="", help="head branch for ✏️ edit links")
    parser.add_argument("--evidence-url", default="", help="URL for the evidence line on both cards")
    parser.add_argument("--pr-files", default="",
                        help="file of the PR's changed paths, one per line (prunes stale brief bullets)")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return _self_test()
    for req in ("author_card", "brief_card", "update", "head_sha", "repo", "pr", "run_id"):
        if not getattr(args, req):
            parser.error(f"--{req.replace('_', '-')} is required")

    author_body = Path(args.author_card).read_text()
    brief_body = Path(args.brief_card).read_text()
    try:
        update = json.loads(Path(args.update).read_text())
    except json.JSONDecodeError as exc:
        print(f"apply-update: .review-update.json is not valid JSON: {exc}", file=sys.stderr)
        return 2

    prior = None
    if args.prior_evidence and Path(args.prior_evidence).exists():
        try:
            prior = json.loads(Path(args.prior_evidence).read_text())
        except json.JSONDecodeError:
            print("apply-update: prior evidence unreadable; proceeding degraded", file=sys.stderr)

    pr_files = None
    if args.pr_files and Path(args.pr_files).is_file():
        pr_files = [ln.strip() for ln in Path(args.pr_files).read_text().splitlines() if ln.strip()] or None
    try:
        author_out, brief_out, merged_state, report = apply(
            author_body, brief_body, update,
            head_sha=args.head_sha, actor=args.actor, auto=args.auto,
            repo=args.repo, pr=args.pr,
            head_repo=args.head_repo, head_branch=args.head_branch, prior=prior)
        evidence = assemble_evidence(
            prior, author_out, brief_out, merged_state, update,
            repo=args.repo, pr=args.pr, head_sha=args.head_sha,
            run_id=args.run_id, timestamp=report["timestamp"])
        brief_out = refresh_facts_line(brief_out, evidence["findings"])
        brief_out, author_out = refresh_carried_text(
            brief_out, author_out, merged_state, report["blocking"], pr_files)
        # The brief's rubber-stamp Style line follows the card too (the
        # evidence count moves with it inside assemble_evidence). No empty-block
        # drop here: build-evidence already removed any empty block before the
        # card was first published, and the refresh doesn't re-render it.
        brief_out = be.refresh_style_line(brief_out, *be.count_style_bullets(author_out))
        author_out = set_evidence_url(author_out, args.evidence_url)
        brief_out = set_evidence_url(brief_out, args.evidence_url)
        # After the evidence (which keeps every block) and the URL (so the
        # measurement is the published size).
        author_out = be.fit_and_report("author", author_out, be.fit_author_card)
        brief_out = be.fit_and_report("brief", brief_out, be.fit_brief_card)
    except UpdateError as exc:
        print(f"apply-update: contract violation: {exc}", file=sys.stderr)
        return 2

    Path(args.author_out).write_text(author_out)
    Path(args.brief_out).write_text(brief_out)
    Path(args.evidence_out).write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(report))
    return 0


def _fixture_paths() -> tuple[Path, Path]:
    td = HERE / "testdata"
    return td / "v3-fixture-author.md.txt", td / "v3-fixture-brief.md.txt"


def _self_test() -> int:
    author_p, brief_p = _fixture_paths()
    author = author_p.read_text()
    brief = brief_p.read_text()
    sha = "b" * 40
    update = {
        "schema": 1, "case": "mixed", "history_summary": "resolved F1, held F3",
        "findings": [
            {"id": "F1", "action": "resolve", "annotation": "fixed in b1b2b3"},
            {"id": "F3", "action": "hold", "reason": "evidence: docs say otherwise"},
            {"id": "F4", "action": "promote", "to": "outstanding", "reason": "also in social copy"},
            {"action": "add", "bucket": "reviewer-check", "file": "content/docs/iac/x.md",
             "lines": [200], "text": "new soft mismatch worth a look", "origin": "model"},
        ],
    }
    a_out, b_out, state, report = apply(author, brief, update, head_sha=sha, actor="cam", auto=False,
                                        head_repo="example/docs-fork", head_branch="fix/component-doc")
    assert "**F1**" in a_out and "fixed in b1b2b3" in a_out, "F1 resolved row rendered"
    assert a_out.index("fixed in b1b2b3") > a_out.index(RESOLVED_HEADING)
    assert state["findings"]["F1"]["disposition"] == "fixed"
    assert "model held" in b_out and "Disputed by cam on " in b_out, "held row moved to the brief ⚠️ list"
    assert "docs say otherwise" in b_out, "hold reason rendered beside the shield"
    assert "**F3**" not in a_out.split("<!-- REVIEW_STATE")[0], "held row left the author card"
    assert "#### F3 · Do this" not in a_out, "held row's Do-this block dropped with it"
    assert state["findings"]["F3"]["disposition"] == "refuted", "hold records the author's answer"
    assert state["findings"]["F3"]["note"] == "evidence: docs say otherwise"
    assert a_out.index("**F4**") < a_out.index("### ❓"), "F4 promoted into 🚨"
    assert "**F5**" in b_out and "new soft mismatch" in b_out, "add landed in brief with next id"
    assert f"<!-- CLAUDE_REVIEW_HEAD {sha} -->" in a_out
    assert "## Author action guide v2 — 2 items block merge" in a_out, f"count refreshed and rev bumped: {report}"
    assert a_out.count("**Full evidence:**") == 1, "evidence line survives the re-render"
    assert a_out.count(cr.V3_BROWSER_HINT_PREFIX) == 1, "browser hint survives, exactly once"
    assert "<sub>Review v2 · updated " in a_out and "<sub>Review v2 · updated " in b_out, "sub line rewritten on both cards"
    assert f"· head commit {sha[:7]}</sub>" in a_out and "." not in a_out.split("· updated ")[1].split(" ·")[0], "sub: 7-char sha, no microseconds"
    assert not a_out.endswith("\n\n") and not b_out.endswith("\n\n"), "no trailing blank growth"
    reparsed = review_state.parse_state(a_out)
    assert reparsed is not None and reparsed["high_water"] == 5

    # A racing disposition survives: the live author card carries one for F2.
    from datetime import datetime, timezone
    live = review_state.set_disposition(
        review_state.parse_state(author), "F2", "refuted", actor="author", note="n",
        now=datetime(2026, 8, 31, 23, 0, tzinfo=timezone.utc))
    author_live = review_state.replace_block(author, live)
    a2, _b2, state2, _ = apply(author_live, brief, update, head_sha=sha, actor="cam", auto=False)
    assert state2["findings"]["F2"]["disposition"] == "refuted", "racing disposition merged, not clobbered"
    assert review_state.parse_state(a2)["findings"]["F2"]["disposition"] == "refuted"

    # Auto mode drops adjudication actions but keeps resolve.
    update_auto = {
        "schema": 1, "case": "fix-response", "history_summary": "auto",
        "findings": [
            {"id": "F1", "action": "resolve", "annotation": "fixed in c1c2c3"},
            {"id": "F2", "action": "concede", "reason": "nope"},
        ],
    }
    a3, _b3, state3, r3 = apply(author, brief, update_auto, head_sha=sha, actor="auto-refresh", auto=True)
    assert state3["findings"].get("F1", {}).get("disposition") == "fixed"
    assert "concede: nope" not in a3 and r3["dropped_in_auto"] == ["concede F2"]

    # Demotion rejected. An unknown id is dropped (logged), not fatal:
    # the finding it failed to name stays open (#21785).
    a99, _b99, s99, _r99 = apply(author, brief, {
        "schema": 1, "case": "mixed", "history_summary": "x",
        "findings": [{"id": "F99", "action": "resolve", "annotation": "a"}]},
        head_sha=sha, actor="x", auto=False)
    assert "F99" not in s99["findings"]
    for bad in (
        {"schema": 1, "case": "mixed", "history_summary": "x",
         "findings": [{"id": "F1", "action": "promote", "to": "author-answer", "reason": "r"}]},
    ):
        try:
            apply(author, brief, bad, head_sha=sha, actor="x", auto=False)
        except UpdateError:
            pass
        else:
            raise AssertionError(f"expected rejection: {bad}")

    # Evidence assembly: prior carried forward; degraded without prior.
    base = json.loads((HERE / "testdata" / "v3-fixture-evidence-base.json").read_text())
    ev = assemble_evidence(base, a_out, b_out, state, update,
                           repo="pulumi/docs", pr=999, head_sha=sha, run_id="t1",
                           timestamp="2026-08-31T23:30:00Z")
    assert ev["trail"] == base["trail"] and "degraded" not in ev
    assert ev["history"][-1]["summary"] == "resolved F1, held F3"
    f1 = next(f for f in ev["findings"] if f["id"] == "F1")
    assert f1["status"] == "resolved" and f1["disposition"]["disposition"] == "fixed"
    ev2 = assemble_evidence(None, a_out, b_out, state, update,
                            repo="pulumi/docs", pr=999, head_sha=sha, run_id="t1",
                            timestamp="2026-08-31T23:30:00Z")
    assert ev2["degraded"] == "prior-evidence-unavailable" and ev2["trail"] == []

    print("apply-update self-test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
