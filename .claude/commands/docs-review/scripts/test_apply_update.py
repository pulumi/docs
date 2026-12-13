#!/usr/bin/env python3
"""Tests for apply-update.py — the v3 update lane's deterministic renderer.

The heavy truth-table lives in the script's own `--self-test` (every action,
the racing-disposition merge, auto-mode drops, demotion/unknown-id rejection, evidence
carry-forward + degraded path); this file makes pytest collection run it and
adds the cases that read better as separate tests.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # before exec — @dataclass needs the module registered
    spec.loader.exec_module(mod)
    return mod


au = _load("apply_update", HERE / "apply-update.py")

AUTHOR = (HERE / "testdata" / "v3-fixture-author.md.txt").read_text()
BRIEF = (HERE / "testdata" / "v3-fixture-brief.md.txt").read_text()
SHA = "c" * 40


def _update(findings, case="mixed"):
    return {"schema": 1, "case": case, "history_summary": "test", "findings": findings}


def test_self_test_suite():
    assert au._self_test() == 0


def test_retext_preserves_id_and_anchor():
    up = _update([{"id": "F3", "action": "retext", "text": "sharper question for the author"}])
    a_out, _, state, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert "sharper question for the author" in a_out
    assert "| **F3** | `content/docs/iac/x.md` L61 |" in a_out
    assert "F3" not in state["findings"], "retext writes no disposition"


def test_resolve_without_annotation_rejected():
    up = _update([{"id": "F1", "action": "resolve"}])
    try:
        au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    except au.UpdateError as exc:
        assert "annotation" in str(exc)
    else:
        raise AssertionError("resolve without annotation must be rejected")


def test_emptied_section_gets_placeholder():
    up = _update([
        {"id": "F1", "action": "resolve", "annotation": "fixed in d4d5d6"},
        {"id": "F2", "action": "resolve", "annotation": "fixed in d4d5d6"},
    ])
    a_out, _, _, report = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert au.SECTION_EMPTY["outstanding"] in a_out
    assert report["blocking"] == 1  # F3 still open in ❓


def test_assembled_evidence_passes_validator():
    base = json.loads((HERE / "testdata" / "v3-fixture-evidence-base.json").read_text())
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in e7e8e9"}])
    a_out, b_out, state, report = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    ev = au.assemble_evidence(base, a_out, b_out, state, up,
                              repo="pulumi/docs", pr=999, head_sha=SHA, run_id="t",
                              timestamp=report["timestamp"])
    assert au.validate_evidence_mod.validate_evidence(ev) == []


def test_malformed_update_json_is_exit_2_shape():
    up = {"schema": 2, "case": "nope", "findings": "not-a-list"}
    try:
        au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    except au.UpdateError as exc:
        msg = str(exc)
        assert "schema" in msg and "case" in msg and "findings" in msg
    else:
        raise AssertionError("malformed update must be rejected")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"  ok: {name}")
    print("test_apply_update: all passed")


def _open_author_ids(a_out: str) -> set[str]:
    return {r["parsed"]["id"] for r in au._collect_rows(a_out, "").values()}


def test_last_section_rerender_keeps_evidence_line_and_hint():
    # Regression: the first live /update-review (fork PR 242, 2026-09-01) lost
    # the 📎 line — the ❓ section's detail block swallowed the browser hint and
    # the section span ran through the 📎 line behind it.
    up = _update([{"id": "F3", "action": "retext", "text": "*\"x\"* — sharper, still open"}])
    a_out, b_out, _, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False,
                                  head_repo="example/docs-fork", head_branch="fix/component-doc")
    assert a_out.count("**Full evidence:**") == 1
    assert a_out.count(au.cr.V3_BROWSER_HINT_PREFIX) == 1
    _spans, texts = au.be.collect_detail_blocks(a_out)
    assert set(texts) == {"F1", "F2", "F3"}
    assert not any("Editing in the browser" in t for t in texts.values()), "hint never inside a block"
    assert a_out.index(au.cr.V3_BROWSER_HINT_PREFIX) < a_out.index("**Full evidence:**")


def test_hold_moves_row_to_brief_and_records_refuted():
    up = _update([{"id": "F3", "action": "hold", "reason": "no published source; reviewer's call"}],
                 case="dispute")
    a_out, b_out, state, report = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert "F3" not in _open_author_ids(a_out)
    assert "**F3**" in b_out and "model held.** no published source" in b_out
    assert state["findings"]["F3"]["disposition"] == "refuted"
    assert state["findings"]["F3"]["actor"] == "cam"
    assert report["blocking"] == 2
    assert "**F3**" not in b_out.split("<!-- AUTHOR_STATE_END -->")[0], "held row left the Waiting table"
    assert au.SECTION_EMPTY["author-answer"] in a_out


def test_retext_detail_rebuilds_block_keeping_verbatim_line():
    up = _update([{"id": "F1", "action": "retext", "text": "*\"q\"* — narrowed",
                   "detail": {"why": "new why", "fix": "Attribute it inline.",
                              "keep": "cite the study"}}])
    a_out, _, _, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    _spans, texts = au.be.collect_detail_blocks(a_out)
    block = texts["F1"]
    assert block.startswith("- **Line (verbatim):**")
    assert "- **Why:** new why" in block and "- **Fix:** Attribute it inline." in block
    assert "**If you'd rather keep it:** cite the study" in block
    assert block.count("**Fix:**") == 1


def test_retext_detail_shape_is_validated():
    bad = _update([{"id": "F1", "action": "retext", "text": "t", "detail": {"why": "w"}}])
    try:
        au.apply(AUTHOR, BRIEF, bad, head_sha=SHA, actor="cam", auto=False)
    except au.UpdateError as e:
        assert "detail.fix" in str(e)
    else:
        raise AssertionError("missing detail.fix accepted")


def test_accept_moves_row_to_brief_and_records_accepted_bulk():
    up = _update([{"id": "F3", "action": "accept", "reason": "shipping as-is", "bulk": True}],
                 case="dispute")
    a_out, b_out, state, report = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert "F3" not in _open_author_ids(a_out)
    assert "**F3**" in b_out and "✋ **Accepted as-is by cam on " in b_out and "shipping as-is" in b_out
    d = state["findings"]["F3"]
    assert d["disposition"] == "accepted" and d["bulk"] is True and d["note"] == "shipping as-is"
    assert report["blocking"] == 2
    ev = au.assemble_evidence(None, a_out, b_out, state, up, repo="pulumi/docs", pr=999,
                              head_sha=SHA, run_id="t", timestamp=report["timestamp"])
    f3 = next(f for f in ev["findings"] if f["id"] == "F3")
    assert f3["status"] == "accepted-as-is" and f3["bucket"] == "reviewer-check"
    assert au.validate_evidence_mod.validate_evidence(ev) == []


def test_header_excludes_rows_dispositioned_by_resolve_lane():
    from datetime import datetime, timezone
    live = au.review_state.set_disposition(
        au.review_state.parse_state(AUTHOR), "F2", "accepted", actor="alice", note="ok",
        now=datetime(2026, 9, 1, 20, 0, tzinfo=timezone.utc))
    author_live = au.review_state.replace_block(AUTHOR, live)
    up = _update([{"id": "F1", "action": "retext", "text": "*\"q\"* — still open"}])
    a_out, b_out, _, report = au.apply(author_live, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert "— 2 items block merge" in a_out and report["blocking"] == 2
    assert "✋ accepted as-is by the author" in b_out


def test_refresh_facts_line_recounts_from_findings():
    brief = ("x\n- **Facts:** 3 factual claims checked — 1 verified clean, "
             "2 open on the author's card (\"Waiting on the author\" above).\ny\n")
    findings = [
        {"id": "F1", "bucket": "outstanding", "status": "open", "origin": "verdict:contradicted", "text": "*\"a\"* — bad"},
        {"id": "F2", "bucket": "outstanding", "status": "conceded", "origin": "model", "text": "*\"b\"* — concede: fine"},
    ]
    out = au.refresh_facts_line(brief, findings)
    assert ("- **Facts:** 3 factual claims checked — 1 verified clean, "
            "1 open on the author's card (\"Waiting on the author\" above), "
            "1 settled — see the evidence page.") in out
    findings[0]["bucket"] = "reviewer-check"
    out = au.refresh_facts_line(brief, findings)
    assert "1 flagged in the ⚠️ list, 1 settled — see the evidence page." in out
    assert au.refresh_facts_line("no facts line", findings) == "no facts line"


def test_envelope_slips_are_normalized():
    # The exact shape the model wrote on fork PR 242 (2026-09-01): correct
    # adjudication, wrong envelope.
    slipped = {"history_summary": "F1 verified fixed.",
               "actions": [{"action": "resolve", "id": "F1", "annotation": "fixed in b42ef052"}]}
    a_out, _, state, report = au.apply(AUTHOR, BRIEF, slipped, head_sha=SHA, actor="cam", auto=False)
    assert state["findings"]["F1"]["disposition"] == "fixed" and report["blocking"] == 2
    norm, notes = au.normalize_update(slipped)
    assert norm["schema"] == 1 and norm["case"] == "fix-response" and "findings" in norm
    assert len(notes) == 3
    norm2, _ = au.normalize_update({"findings": [{"action": "hold", "id": "F1", "reason": "r"}]})
    assert norm2["case"] == "dispute"
    # a genuinely broken patch still fails
    try:
        au.apply(AUTHOR, BRIEF, {"findings": "nope"}, head_sha=SHA, actor="cam", auto=False)
    except au.UpdateError:
        pass
    else:
        raise AssertionError("non-list findings accepted")


def test_browser_hint_follows_author_rows():
    up_all = _update([{"id": f, "action": "resolve", "annotation": "fixed in a1a1a1"} for f in ("F1", "F2", "F3")])
    a_out, _, _, _ = au.apply(AUTHOR, BRIEF, up_all, head_sha=SHA, actor="cam", auto=False,
                              head_repo="example/docs-fork", head_branch="fix/component-doc")
    assert au.cr.V3_BROWSER_HINT_PREFIX not in a_out, "no rows left → no hint"
    up_one = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in a1a1a1"}])
    a_out, _, _, _ = au.apply(AUTHOR, BRIEF, up_one, head_sha=SHA, actor="cam", auto=False,
                              head_repo="example/docs-fork", head_branch="fix/component-doc")
    assert a_out.count(au.cr.V3_BROWSER_HINT_PREFIX) == 1
    assert a_out.index(au.cr.V3_BROWSER_HINT_PREFIX) < a_out.index("**Full evidence:**")


def test_add_ref_collapses_single_line_and_evidence_url_rewrites():
    up = _update([{"action": "add", "bucket": "reviewer-check", "file": "content/docs/iac/x.md",
                   "lines": [1158, 1158], "text": "same line twice", "origin": "model"}])
    _, b_out, _, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False,
                              repo="pulumi/docs", pr=999)
    assert "` L1158](" in b_out and "L1158-1158" not in b_out
    body = "x\n📎 **Full evidence:** [verification trail](https://old.example/1).\n"
    assert "(https://new.example/2)" in au.set_evidence_url(body, "https://new.example/2")
    assert au.set_evidence_url(body, "") == body
    tok = "📎 **Full evidence:** %%EVIDENCE_URL%%\n"
    assert au.set_evidence_url(tok, "https://n/3") == "📎 **Full evidence:** https://n/3\n"
    # The 📎 above is the legacy prefix live cards still carry; the current
    # composer writes the line without it, and both must rewrite.
    new_body = "x\n**Full evidence:** [verification trail](https://old.example/1).\n"
    assert au.set_evidence_url(new_body, "https://new.example/2") == \
        "x\n**Full evidence:** [verification trail](https://new.example/2).\n"


def test_refresh_strips_the_auto_refresh_banner():
    banner = "> 🔄 **Re-review in progress** for your push `abc1234` — this card is out of date until it refreshes.\n\n"
    marker = "<!-- CLAUDE_REVIEW_HEAD "
    at = AUTHOR.index(marker)
    at = AUTHOR.index("\n", at) + 1
    stamped = AUTHOR[:at] + banner + AUTHOR[at:]
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in a1a1a1"}])
    a_out, _, _, _ = au.apply(stamped, BRIEF, up, head_sha=SHA, actor="auto-refresh", auto=True)
    assert "Re-review in progress" not in a_out
    assert "## Author action guide v2" in a_out


def test_no_script_uses_per_commit_pr_patch():
    # `gh pr diff --patch` is a per-commit mailbox: lines an early commit added
    # and a later one removed still get extracted (stale F-rows on fork PR 242).
    import re as _re
    bad = _re.compile(r'\["gh",\s*"pr",\s*"diff",\s*[^\]]*"--patch"')
    offenders = [p.name for p in HERE.glob("*.py") if p.name != Path(__file__).name and bad.search(p.read_text())]
    assert offenders == [], offenders


def _resolved_fixture():
    """A card where the lane itself resolved F1 (`fixed`, actor update-lane) —
    the state pulumi/docs#21395 was in when the fix commit was reverted."""
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 1cb28d8"}], case="fix-response")
    a1, b1, state1, _ = au.apply(AUTHOR, BRIEF, up, head_sha="1" * 40, actor="update-lane", auto=False)
    assert state1["findings"]["F1"]["disposition"] == "fixed" and state1["findings"]["F1"]["actor"] == "update-lane"
    assert "F1" not in _open_author_ids(a1)
    return a1, b1


def test_resolved_section_is_collapsed_and_stays_one_fold_across_refreshes():
    """Reader feedback 2026-09-25: resolved rows are history, so they fold
    away under a count. The H3 stays outside the fold (every parser anchors
    on it), and a second resolve re-renders the span into ONE fold rather
    than nesting a new one inside the old."""
    a1, b1 = _resolved_fixture()
    section = a1.split(au.RESOLVED_HEADING, 1)[1].split("**Full evidence:**", 1)[0]
    assert section.count("<details>") == 1 and section.count("</details>") == 1
    assert "<summary>1 resolved item — click to expand</summary>\n\n| ID | Where | Finding |" in section
    assert section.index("| **F1** |") < section.index("</details>"), "the row is inside the fold"
    up = _update([{"id": "F2", "action": "resolve", "annotation": "fixed in 2cb28d8"}], case="fix-response")
    a2, b2, _, _ = au.apply(a1, b1, up, head_sha="2" * 40, actor="update-lane", auto=False)
    section = a2.split(au.RESOLVED_HEADING, 1)[1].split("**Full evidence:**", 1)[0]
    assert section.count("<details>") == 1 and section.count("</details>") == 1
    assert "<summary>2 resolved items — click to expand</summary>" in section
    assert [ln.split("|")[1].strip() for ln in au._collect_resolved(a2)] == ["**F1**", "**F2**"]
    vp = _load("validate_pinned_for_resolved_fold", HERE / "validate-pinned.py")
    assert [r[1] for r in vp.v3_finding_rows(a2, "✅ Resolved since last review")] == au._collect_resolved(a2)


def test_accept_on_a_resolved_finding_reopens_it_first():
    """pulumi/docs#21395: the fix for F2 was reverted and the author had
    accepted the finding as-is; the model's `accept` was refused as "not an
    open finding" and the lane errored twice. The ✅ row is reopened and the
    accept applied on top."""
    a1, b1 = _resolved_fixture()
    up = _update([{"id": "F1", "action": "accept", "reason": "author's call; the fix was reverted"}], case="re-verify")
    a2, b2, state2, report = au.apply(a1, b1, up, head_sha="2" * 40, actor="alice", auto=False)
    assert report["reopened"] == ["F1"]
    assert "| **F1** |" not in "\n".join(au._collect_resolved(a2)), "row left the ✅ table"
    assert "**F1**" in b2 and "✋ **Accepted as-is by alice on " in b2
    assert state2["findings"]["F1"]["disposition"] == "accepted"
    ev = au.assemble_evidence(None, a2, b2, state2, up, repo="pulumi/docs", pr=999,
                              head_sha="2" * 40, run_id="t", timestamp=report["timestamp"])
    f1 = next(f for f in ev["findings"] if f["id"] == "F1")
    assert f1["status"] == "accepted-as-is" and f1["bucket"] == "reviewer-check"
    assert au.validate_evidence_mod.validate_evidence(ev) == []


def test_reopen_returns_row_to_its_bucket_and_clears_the_lane_fixed_state():
    a1, b1 = _resolved_fixture()
    prior = {"findings": [{"id": "F1", "bucket": "outstanding", "text": "original F1 text", "file": "content/docs/iac/x.md"}]}
    up = _update([{"id": "F1", "action": "reopen", "reason": "c9551b1 reverted the fix"}], case="re-verify")
    a2, b2, state2, report = au.apply(a1, b1, up, head_sha="2" * 40, actor="update-lane", auto=False, prior=prior)
    assert report["reopened"] == ["F1"]
    assert "F1" in _open_author_ids(a2)
    assert "— reopened: c9551b1 reverted the fix" in a2
    assert "fixed in 1cb28d8" not in a2.split("### ✅")[0], "the resolve annotation is stripped, not the finding"
    assert "F1" not in state2["findings"], "the lane's own `fixed` record is gone"
    assert report["blocking"] == 3 and "— 3 items block merge" in a2
    # Without prior evidence the row falls back to 🚨 with the same text.
    a3, _, _, _ = au.apply(a1, b1, up, head_sha="2" * 40, actor="update-lane", auto=False)
    assert "fixed in 1cb28d8" not in a3.split("### ✅")[0] and "F1" in _open_author_ids(a3)


def test_reopen_strips_only_the_resolution_even_with_em_dashes_inside():
    """Finding bodies and annotations both contain ` — `; the resolve/concede
    separators are unambiguous so the reopen never guesses."""
    body = '*"claim"* — verdict: contradicted — see the docs'
    assert au.strip_resolution(f"{body}{au.RESOLVE_SEP}fixed in abc — see the thread") == body
    assert au.strip_resolution(f"{body}{au.CONCEDE_SEP}author is right — moving on") == body
    assert au.strip_resolution("legacy cell — old annotation") == "legacy cell"


def test_retext_on_a_resolved_finding_reopens_with_a_fresh_detail_block():
    a1, b1 = _resolved_fixture()
    up = _update([{"id": "F1", "action": "retext", "text": "still wrong after the revert",
                   "detail": {"why": "the revert restored it", "fix": "apply the earlier fix"}}], case="re-verify")
    a2, _, state2, report = au.apply(a1, b1, up, head_sha="2" * 40, actor="update-lane", auto=False)
    assert report["reopened"] == ["F1"] and "F1" in _open_author_ids(a2)
    assert "#### F1 · Do this" in a2 and "- **Fix:** apply the earlier fix" in a2
    assert "F1" not in state2["findings"]


def test_promote_to_the_same_bucket_is_a_no_op():
    a1, b1 = _resolved_fixture()
    # No prior evidence → the reopened row already sits at 🚨; promoting it there must not error.
    up = _update([{"id": "F1", "action": "promote", "to": "outstanding", "reason": "back"}], case="re-verify")
    a2, _, _, report = au.apply(a1, b1, up, head_sha="2" * 40, actor="update-lane", auto=False)
    assert report["reopened"] == ["F1"] and "F1" in _open_author_ids(a2)


def test_reopen_keeps_a_human_disposition_that_landed_meanwhile():
    from datetime import datetime, timezone
    a1, b1 = _resolved_fixture()
    live = au.review_state.set_disposition(au.review_state.parse_state(a1), "F1", "accepted", actor="alice",
                                           note="shipping", now=datetime(2030, 1, 1, tzinfo=timezone.utc))
    a1 = au.review_state.replace_block(a1, live)
    up = _update([{"id": "F1", "action": "reopen", "reason": "reverted"}], case="re-verify")
    _, _, state2, _ = au.apply(a1, b1, up, head_sha="2" * 40, actor="update-lane", auto=False)
    assert state2["findings"]["F1"]["disposition"] == "accepted" and state2["findings"]["F1"]["actor"] == "alice"


def test_resolve_and_concede_on_a_resolved_finding_are_no_ops():
    """#21614 run 34988034588: a concurrent refresh resolved six ids while this
    run's model read the older card, and "already resolved" failed the whole
    publish. The finding is already where the action would put it."""
    a1, b1 = _resolved_fixture()
    for action, extra in (("resolve", {"annotation": "x"}), ("concede", {"reason": "x"})):
        up = _update([{"id": "F1", "action": action, **extra},
                      {"id": "F2", "action": "resolve", "annotation": "fixed in 2cb28d8"}])
        a2, _, state, _ = au.apply(a1, b1, up, head_sha="2" * 40, actor="cam", auto=False)
        assert au._collect_resolved(a2).count(next(l for l in au._collect_resolved(a1) if "**F1**" in l)) == 1
        assert state["findings"]["F1"]["disposition"] == "fixed", "the first resolution stands"
        assert state["findings"]["F2"]["disposition"] == "fixed", "the rest of the patch still applies"
    up = _update([{"id": "F1", "action": "reopen"}])
    try:
        au.apply(a1, b1, up, head_sha="2" * 40, actor="cam", auto=False)
    except au.UpdateError as exc:
        assert "reason" in str(exc)
    else:
        raise AssertionError("reopen without a reason must be rejected")


def test_rebuild_detail_block_accepts_the_legacy_paragraph_form_and_emits_bullets():
    legacy = [
        "#### F2 · Do this", "",
        '**Line (verbatim):** "old line"',
        "**Why:** old why",
        "**Fix:** old fix",
    ]
    out = au._rebuild_detail_block("F2", legacy, {"why": "new why", "fix": "new fix", "keep": "keep it"})
    assert out == [
        "#### F2 · Do this", "",
        '- **Line (verbatim):** "old line"',
        "- **Why:** new why",
        "- **Fix:** new fix",
        "- **If you'd rather keep it:** keep it",
    ]
    bulleted = ["#### F2 · Do this", "", '- **Line (verbatim):** "b"', "- **Why:** w", "- **Fix:** f"]
    assert au._rebuild_detail_block("F2", bulleted, {"why": "w2", "fix": "f2"})[2] == '- **Line (verbatim):** "b"'


def test_summary_replaces_the_stale_sentence_and_nothing_else():
    """pulumi/docs#21871: the v1 sentence named four claims "only you can
    confirm" and stayed on the card after all four resolved."""
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 9f9f9f9"}])
    up["summary"] = "Adds a component doc; the review fact-checked 12 claims and the build."
    a_out, _, _, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert "_Adds a component doc; the review fact-checked 12 claims and the build._" in a_out
    assert "<TODO: one sentence" not in a_out
    head = a_out.split("### ", 1)[0]
    assert head.count("\n_") == 1, "exactly one summary line above the first section"
    no_summary, _, _, _ = au.apply(AUTHOR, BRIEF, _update([{"id": "F1", "action": "resolve",
                                                            "annotation": "fixed in 9f9f9f9"}]),
                                   head_sha=SHA, actor="cam", auto=False)
    assert "<TODO: one sentence" in no_summary, "an omitted summary leaves the line alone"


def test_summary_is_inserted_when_the_card_has_none():
    body = "\n".join(ln for ln in AUTHOR.splitlines() if not ln.startswith("_<TODO: one sentence"))
    out = au.replace_summary(body + "\n", "A new sentence.")
    lines = out.splitlines()
    i = lines.index("_A new sentence._")
    assert lines[i - 1] == "" and lines[i - 2].startswith(">"), "lands right under the callout"
    assert i < next(j for j, ln in enumerate(lines) if ln.startswith("### "))


def test_summary_shape_is_validated():
    """A non-string summary is still a contract violation; length and line
    breaks are repaired upstream (see the clip tests below), but
    validate_update keeps rejecting them as a backstop."""
    up = _update([])
    up["summary"] = 42
    try:
        au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    except au.UpdateError as exc:
        assert "non-empty" in str(exc), exc
    else:
        raise AssertionError("a non-string summary must be rejected")
    for bad, needle in (("two\nlines", "one line"), ("x" * 301, "≤300")):
        up = _update([])
        up["summary"] = bad
        assert any(needle in p for p in au.validate_update(up, set())), bad[:10]


# The summary pulumi/docs#22863's refresh died on, give or take: well-formed,
# just long. 380 chars, three sentences.
_LONG_SUMMARY = (
    "Adds a guide for configuring OIDC trust between Pulumi Cloud and AWS, "
    "including the IAM role, the trust policy, and the ESC environment that "
    "consumes it. The review fact-checked 14 claims against the AWS and ESC "
    "docs and ran the example program in all four languages. Both earlier "
    "findings about the audience value and the session duration are now fixed "
    "in the latest push."
)


def test_overlong_summary_is_clipped_and_the_refresh_publishes(capsys):
    """pulumi/docs#22863 (runs 43065200879, 43073551781): an overlong
    `summary` failed the whole publish with exit 2, and the retry wrote the
    same sentence. Now the adjudication lands, the sentence is clipped at a
    sentence boundary, and the repair is a ::warning::."""
    assert len(_LONG_SUMMARY) > au.SUMMARY_MAX
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 9f9f9f9"}])
    up["summary"] = _LONG_SUMMARY
    a_out, _, state, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert state["findings"]["F1"]["disposition"] == "fixed", "the adjudication still publishes"
    line = next(ln for ln in a_out.splitlines() if ln.startswith("_Adds a guide"))
    text = line.strip("_")
    assert len(text) <= au.SUMMARY_MAX
    assert text.endswith("all four languages."), "kept whole sentences, no mid-word cut"
    assert "<TODO: one sentence" not in a_out, "the clipped summary replaced the old one"
    err = capsys.readouterr().err
    assert "::warning::apply-update repaired the patch envelope" in err
    assert "`summary` clipped" in err


def test_clip_falls_back_to_a_word_boundary_with_an_ellipsis():
    run_on = "the review checked " + "this and that " * 40
    out, how = au.clip_one_line(run_on, au.SUMMARY_MAX)
    assert len(out) <= au.SUMMARY_MAX and out.endswith("…") and "clipped" in how
    assert out[:-1].endswith(("this", "that")), "cut between words, not inside one"
    blob = "x" * 400
    out, _ = au.clip_one_line(blob, au.SUMMARY_MAX)
    assert len(out) == au.SUMMARY_MAX and out.endswith("…"), "no spaces at all still fits"
    assert au.clip_one_line("fits fine.", au.SUMMARY_MAX) == ("fits fine.", "")


def test_multiline_summary_is_folded_onto_one_line(capsys):
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 9f9f9f9"}])
    up["summary"] = "Adds a component doc;\n  the review checked 12 claims."
    a_out, _, _, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert "_Adds a component doc; the review checked 12 claims._" in a_out
    assert "`summary` folded to one line" in capsys.readouterr().err


def test_history_summary_gets_the_same_treatment():
    """Documented ≤120 and one line, like `summary` ≤300 — clipped the same
    way, both on the normalized patch and in the evidence history main()
    builds from the patch as written."""
    long_hist = "Resolved F1 and F2 after the author's fix push; held F3 because the registry still lists the old default value for this field."
    assert len(long_hist) > au.HISTORY_SUMMARY_MAX
    norm, notes = au.normalize_update({"schema": 1, "case": "mixed", "findings": [],
                                       "history_summary": long_hist + "\nsecond line"})
    assert len(norm["history_summary"]) <= au.HISTORY_SUMMARY_MAX
    assert "\n" not in norm["history_summary"]
    assert any(n.startswith("`history_summary` folded to one line, clipped") for n in notes)
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 9f9f9f9"}])
    up["history_summary"] = long_hist
    a_out, b_out, state, report = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    ev = au.assemble_evidence(None, a_out, b_out, state, up, repo="pulumi/docs", pr=999,
                              head_sha=SHA, run_id="1", timestamp=report["timestamp"])
    hist = ev["history"][-1]["summary"]
    assert len(hist) <= au.HISTORY_SUMMARY_MAX and hist.endswith("…")
    assert long_hist.startswith(hist[:-1]), "a prefix of what the model wrote, cut between words"


def test_main_publishes_an_overlong_summary(tmp_path, monkeypatch, capsys):
    """End to end through the CLI the workflow runs: exit 0, not 2."""
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 9f9f9f9"}])
    up["summary"] = _LONG_SUMMARY
    paths = {n: tmp_path / n for n in ("a.md", "b.md", "u.json", "ao.md", "bo.md", "ev.json")}
    paths["a.md"].write_text(AUTHOR)
    paths["b.md"].write_text(BRIEF)
    paths["u.json"].write_text(json.dumps(up))
    monkeypatch.setattr(sys, "argv", [
        "apply-update.py", "--author-card", str(paths["a.md"]), "--brief-card", str(paths["b.md"]),
        "--update", str(paths["u.json"]), "--head-sha", SHA, "--repo", "pulumi/docs",
        "--pr", "22863", "--run-id", "43073551781",
        "--author-out", str(paths["ao.md"]), "--brief-out", str(paths["bo.md"]),
        "--evidence-out", str(paths["ev.json"])])
    assert au.main() == 0
    assert "contract violation" not in capsys.readouterr().err
    assert "_Adds a guide" in paths["ao.md"].read_text()


def _all_answered():
    up = _update([
        {"id": "F1", "action": "resolve", "annotation": "fixed in 5a5a5a5"},
        {"id": "F2", "action": "resolve", "annotation": "fixed in 5a5a5a5"},
        {"id": "F3", "action": "concede", "reason": "author named the source"},
    ])
    return au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)


def test_empty_blocking_sections_drop_together_when_nothing_is_left():
    """Reader feedback 2026-09-25: a nothing-for-you card spent eight lines
    on two sections each saying "nothing here" under a NOTE that already
    said so."""
    a_out, b_out, _, report = _all_answered()
    assert report["blocking"] == 0 and "— nothing blocks merge" in a_out
    assert "\n### 🚨" not in a_out and "\n### ❓" not in a_out
    assert au.cr._V3_EMPTY_OUTSTANDING not in a_out and au.cr._V3_EMPTY_QUESTIONS not in a_out
    assert "\n\n\n" not in a_out.split("<!-- CLAUDE_REVIEW_FOOTER -->")[0], "no blank-line pile-up"
    assert [ln.split("|")[1].strip() for ln in au._collect_resolved(a_out)] == ["**F1**", "**F2**", "**F3**"]
    import test_validate_pinned_v3 as tv
    assert [v.rule_id for v in tv.check(a_out, b_out)] == []


def test_dropped_sections_come_back_for_a_reopened_row():
    a1, b1, _, _ = _all_answered()
    up = _update([{"id": "F2", "action": "reopen", "reason": "d1d1d1d reverted it"}], case="re-verify")
    a2, _, _, report = au.apply(a1, b1, up, head_sha="d" * 40, actor="update-lane", auto=False)
    assert report["blocking"] == 1
    assert "### 🚨 Fix or disagree" in a2 and "### ❓ Questions for you" in a2
    assert "F2" in _open_author_ids(a2)
    assert a2.index("\n### 🚨") < a2.index("\n### ❓") < a2.index("\n" + au.RESOLVED_HEADING)


def test_dropped_sections_come_back_for_an_added_row():
    a1, b1, _, _ = _all_answered()
    up = _update([{"action": "add", "bucket": "author-answer", "file": "content/docs/iac/x.md",
                   "lines": [70], "text": "*\"new claim\"* — verdict: unverifiable"}], case="re-verify")
    a2, _, _, report = au.apply(a1, b1, up, head_sha="e" * 40, actor="update-lane", auto=False)
    assert report["blocking"] == 1 and "### ❓ Questions for you" in a2
    assert au.cr._V3_EMPTY_OUTSTANDING in a2, "the other section returns in its empty form"


def test_a_row_in_either_section_keeps_both():
    be = au.be
    assert be.drop_empty_author_sections(AUTHOR) == AUTHOR
    one_left = AUTHOR.replace(au.cr._V3_EMPTY_QUESTIONS, "- a stray prose line")
    assert be.drop_empty_author_sections(one_left) == one_left
    assert be.ensure_author_sections(AUTHOR) == AUTHOR, "no-op when the headings exist"


def test_evidence_line_never_reads_as_a_resolved_finding():
    """Review finding 2026-09-25: the unprefixed `**Full evidence:**` line
    matches FINDING_START_RE, so the ✅ Resolved paragraph walk swallowed it
    and the REVIEW_STATE block behind it; a hold reason saying "conceding"
    then tripped outcome-annotation-shape and failed the publish."""
    import test_validate_pinned_v3 as tv
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 5a5a5a5"},
                  {"id": "F2", "action": "hold", "reason": "Holding rather than conceding: the registry lists 300."}])
    a_out, b_out, _, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="alice", auto=False)
    assert "outcome-annotation-shape" not in [v.rule_id for v in tv.check(a_out, b_out)]
    vp = tv.vp
    assert vp.extract_bucket_bullets(a_out, "✅ Resolved") == []


def test_empty_or_placeholder_summary_is_treated_as_absent():
    """Review finding 2026-09-25: the model writes the optional key as "",
    null, or the prompt's placeholder copied verbatim; none may fail the
    refresh or reach the card."""
    for val in ("", "   ", None, "<optional: one sentence>"):
        up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 9f9f9f9"}])
        up["summary"] = val
        a_out, _, _, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
        assert "<TODO: one sentence" in a_out and "<optional" not in a_out


# ---- footers are re-stamped on refresh -------------------------------------

_ALL_ACCEPTED = [{"id": fid, "action": "accept", "reason": "shipping as-is"} for fid in ("F1", "F2", "F3")]
HOW = "<summary><strong>How to answer</strong>"


def _footer(body: str) -> str:
    return body[body.index(au.cr.FOOTER_SENTINEL):]


def test_how_to_answer_fold_leaves_when_nothing_blocks():
    assert HOW in AUTHOR, "fixture blocks merge, so it carries the fold"
    a_out, _, _, report = au.apply(AUTHOR, BRIEF, _update(_ALL_ACCEPTED, case="dispute"),
                                   head_sha=SHA, actor="cam", auto=False, repo="pulumi/docs", pr=999)
    assert report["blocking"] == 0
    assert HOW not in a_out and "Every 🚨 and ❓ item" not in a_out
    assert _footer(a_out).rstrip().endswith("Please don't edit or delete this comment; it's the review's record.")


def test_how_to_answer_fold_returns_when_a_finding_reopens():
    resolve_all = [{"id": fid, "action": "resolve", "annotation": "fixed in 1cb28d8"} for fid in ("F1", "F2", "F3")]
    a1, b1, _, r1 = au.apply(AUTHOR, BRIEF, _update(resolve_all, case="fix-response"),
                             head_sha=SHA, actor="update-lane", auto=False, repo="pulumi/docs", pr=999)
    assert r1["blocking"] == 0 and HOW not in a1
    prior = {"findings": [{"id": "F1", "bucket": "outstanding", "text": "original F1 text", "file": "content/docs/iac/x.md"}]}
    a2, _, _, r2 = au.apply(a1, b1, _update([{"id": "F1", "action": "reopen", "reason": "reverted"}], case="re-verify"),
                            head_sha=SHA, actor="update-lane", auto=False, repo="pulumi/docs", pr=999, prior=prior)
    assert r2["blocking"] == 1
    assert _footer(a2).count(HOW) == 1
    assert "https://github.com/pulumi/docs/blob/master/CONTRIBUTING.md#ai-assisted-contributions" in _footer(a2)


def test_old_card_footer_is_replaced_by_the_current_one():
    # Cards published before the fold shipped carry an expanded
    # "### How to answer" and the old reviewer footer; a refresh re-stamps both.
    old_author = AUTHOR[:AUTHOR.index(au.cr.FOOTER_SENTINEL)] + (
        au.cr.FOOTER_SENTINEL + "\n\n---\n\n### How to answer\n\nEvery 🚨 and ❓ item above needs one "
        "of these before merge:\n\n1. **Fix it**\n\nPlease don't edit, hide, or delete this comment — "
        "it is the review's record.\n")
    old_brief = BRIEF[:BRIEF.index(au.cr.FOOTER_SENTINEL)] + (
        au.cr.FOOTER_SENTINEL + "\n\n---\n\n**For the reviewer:** the ⚠️ items above are the minutes "
        "that matter — …\n")
    up = _update([{"id": "F3", "action": "retext", "text": "sharper question"}])
    a_out, b_out, _, _ = au.apply(old_author, old_brief, up, head_sha=SHA, actor="cam", auto=False,
                                  repo="pulumi/docs", pr=999)
    assert "### How to answer" not in a_out and _footer(a_out).count(HOW) == 1
    assert "minutes that matter" not in b_out
    new_tip = "\n".join(au.cr.render_brief_orient())
    old_brief_tip = old_brief.replace(new_tip, "> [!TIP]\n> **This is the reviewer's guide.** Work through the ⚠️ checklist below.")
    assert old_brief_tip != old_brief, "fixture carries the current TIP to swap out"
    _, b_tip, _, _ = au.apply(old_author, old_brief_tip, up, head_sha=SHA, actor="cam", auto=False,
                              repo="pulumi/docs", pr=999)
    assert "This is the reviewer's guide" not in b_tip and new_tip in b_tip
    assert _footer(b_out) == au.cr.render_reviewer_footer("x").rstrip("\n") + "\n"


def test_concede_records_a_disposition_so_the_block_is_complete():
    """pulumi/docs#21790: four conceded findings, a `{}` REVIEW_STATE — and a
    note under that block saying an id absent from it is OPEN. A conceded
    finding is closed; the block has to say so."""
    up = _update([{"id": "F2", "action": "concede", "reason": "author named the source"}], case="dispute")
    a_out, _, state, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    entry = state["findings"]["F2"]
    assert entry["disposition"] == "not-applicable"
    assert entry["actor"] == "update-lane", "a reopen sheds it like a lane `fixed`"
    assert entry["note"] == "conceded: author named the source"
    assert "concede: author named the source" in a_out, "the scraper's annotation is unchanged"
    assert "F2" not in _open_author_ids(a_out)


def test_resolved_rows_without_a_disposition_are_backfilled_on_refresh():
    """Cards published before concede wrote a disposition heal on their next
    refresh: every ✅ row leaves with an entry, and a human's is untouched."""
    up = _update([{"id": "F2", "action": "concede", "reason": "fine"},
                  {"id": "F1", "action": "resolve", "annotation": "fixed in 1cb28d8"}])
    a1, b1, _, _ = au.apply(AUTHOR, BRIEF, up, head_sha="1" * 40, actor="cam", auto=False)
    # Simulate the pre-fix card: strip both entries from the block.
    rs = au.review_state
    st = rs.parse_state(a1)
    st["findings"] = {}
    a1 = rs.replace_block(a1, st)
    a2, _, state2, _ = au.apply(a1, b1, _update([]), head_sha="2" * 40, actor="cam", auto=False)
    assert state2["findings"]["F2"]["disposition"] == "not-applicable"
    assert state2["findings"]["F2"]["note"] == "conceded: fine"
    assert state2["findings"]["F1"]["disposition"] == "fixed"
    assert rs.parse_state(a2)["findings"].keys() >= {"F1", "F2"}
    # A human disposition already present is never overwritten.
    st = rs.set_disposition(rs.parse_state(a2), "F1", "accepted", actor="cam", note="mine")
    out = au.backfill_resolved_dispositions(st, au._collect_resolved(a2))
    assert out["findings"]["F1"]["disposition"] == "accepted"


def test_an_invented_id_is_dropped_and_the_rest_applies():
    """#21785 run 35650017269: the model gave an untracked ⚠️ prose bullet an
    id the card never had, and the refresh failed outright."""
    up = _update([{"id": "F42", "action": "resolve", "annotation": "fixed"},
                  {"id": "F1", "action": "resolve", "annotation": "fixed in 1cb28d8"}])
    a_out, _, state, _ = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert "F42" not in state["findings"] and state["findings"]["F1"]["disposition"] == "fixed"


def test_add_bucket_uses_the_cards_words():
    """#21761 run 35626815279: `bucket: "blocking"` — the card's header word —
    failed the whole refresh. It means 🚨."""
    up = _update([{"action": "add", "bucket": "blocking", "file": "content/docs/iac/x.md",
                   "lines": [3, 3], "text": "a new problem"}])
    a_out, _, state, report = au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    assert "a new problem" in a_out.split("### ❓")[0], "landed in 🚨"
    bad = _update([{"action": "add", "bucket": "whatever", "file": "x.md", "text": "t"}])
    try:
        au.apply(AUTHOR, BRIEF, bad, head_sha=SHA, actor="cam", auto=False)
    except au.UpdateError as exc:
        assert "bucket" in str(exc)
    else:
        raise AssertionError("an unmappable bucket is still a contract violation")


_BRIEF_21801 = """<!-- CLAUDE_REVIEW_BRIEF -->
> [!NOTE]
> **What this PR changes:**
>
> - `from-terraform.md` — adds an HCL tab.
> - `use-terraform-module.md` — adds an HCL tab for a module.
>
> **Review confidence:**
>
> | Dimension | Level | Notes |
> | :--- | :---: | :--- |
> | mechanics | HIGH | |
> | facts | MEDIUM | One CLI claim contradicts another page in this same PR — → see F1. |
> | code correctness | MEDIUM | one AWS argument may not exist — → see the `from-serverless.md` row below. |
> | cross-sibling | MEDIUM | differ in scoping — → see F7. |

### ⚠️ Check these before approving

_No findings to check._
"""


def test_brief_drift_after_a_rework_is_settled_not_carried():
    """#21801: a file that left the PR stays in "What this PR changes", and
    notes point at a conceded F1 and an empty ⚠️ list. A pointer at a still
    open finding (F7) is kept."""
    files = ["content/docs/iac/guides/migration/migrating-to-pulumi/from-terraform.md"]
    out, dropped = au.prune_changes_bullets(_BRIEF_21801, files)
    assert dropped == ["use-terraform-module.md"] and "`from-terraform.md`" in out
    assert au.prune_changes_bullets(_BRIEF_21801, None)[0] == _BRIEF_21801, "no file list → untouched"
    out, n = au.settle_confidence_pointers(out, open_ids={"F7"}, open_checks=False)
    assert n == 2
    assert "→ see F1" not in out and "row below" not in out
    assert "→ see F7" in out
    assert out.count(au.SETTLED_NOTE) == 2
    assert au.settle_confidence_pointers(out, {"F7"}, False)[1] == 0, "idempotent"


def test_a_summary_naming_open_work_goes_when_nothing_blocks():
    """#21790: "these four need a source from you" under "nothing blocks
    merge". Removed only when nothing blocks; a neutral summary stays."""
    card = ("## Author action guide v3 — nothing blocks merge\n\n"
            "_This PR adds pricing claims; these four need a source from you before merge._\n\n"
            "### 🚨 Fix or disagree\n")
    out, gone = au.drop_stale_summary(card, 0)
    assert gone and "need a source" not in out and "### 🚨" in out
    assert au.drop_stale_summary(card, 2) == (card, False)
    neutral = card.replace("these four need a source from you before merge", "the review checked each claim")
    assert au.drop_stale_summary(neutral, 0) == (neutral, False)


def test_change_bullets_that_do_not_name_a_file_are_kept():
    """Adversarial review of #21948: a bullet led by a function, a label, or
    a directory was pruned because no PR path equalled or ended with it.
    Only a file-looking name is checked against the PR's paths, a directory
    survives while the PR changes anything under it, and nothing outside the
    "What this PR changes" block is touched."""
    brief = ("> [!NOTE]\n"
             "> **What this PR changes:**\n"
             ">\n"
             "> - `restamp_body()` — moves the head markers.\n"
             "> - `review:stale` — now clears after a base merge.\n"
             "> - `content/docs/iac/` — retitles three pages.\n"
             "> - `scripts/review-v3/` — new cleanup script.\n"
             "> - `gone.py` — removed later.\n"
             "> - `pinned-comment.sh prune-legacy` — new subcommand.\n"
             "> - `@pulumi/aws` — bumped to v7.\n"
             "> - `/docs/iac/concepts/stacks/` — the page this retitles.\n"
             "> - `old-name.md` — renamed; the REST list carries it as previous_filename.\n"
             ">\n"
             "> **Review confidence:**\n"
             ">\n"
             "> - `elsewhere.py` — a bullet outside the changes block.\n")
    files = ["content/docs/iac/concepts/stacks.md",
             ".claude/commands/docs-review/scripts/pinned-comment.sh",
             "content/docs/new-name.md", "content/docs/old-name.md"]
    out, dropped = au.prune_changes_bullets(brief, files)
    assert dropped == ["scripts/review-v3/", "gone.py"]
    for kept in ("`restamp_body()`", "`review:stale`", "`content/docs/iac/`",
                 "`pinned-comment.sh prune-legacy`", "`@pulumi/aws`",
                 "`/docs/iac/concepts/stacks/`", "`old-name.md`", "`elsewhere.py`"):
        assert kept in out, kept
    assert au.prune_changes_bullets(out, files) == (out, []), "idempotent"


def test_a_summary_that_reports_settled_checks_is_kept():
    """Adversarial review of #21948: count words and "need … confirm"
    matched summaries that describe completed checks, deleting a correct
    summary on every refresh."""
    for text in (
        "the review checked two claims about stack outputs and confirmed both hold",
        "This PR documents a setting your stacks need; the review confirmed the default",
        "three findings from the first pass are fixed, and no open findings remain",
        "The page explains what you need to configure before the first deploy",
        "the guide notes you have to set PULUMI_ACCESS_TOKEN first",
        "both claims checked out, so nothing more is needed from you",
        "It documents the steps that need your input from the IdP console",
    ):
        card = ("## Author action guide v3 — nothing blocks merge\n\n"
                f"_{text}._\n\n### ✅ Resolved\n")
        assert au.drop_stale_summary(card, 0) == (card, False), text
    for text in (
        "these four need a source from you before merge",
        "only you can confirm these two figures",
        "two claims still need your confirmation",
        "three rows are waiting on you",
    ):
        card = ("## Author action guide v3 — nothing blocks merge\n\n"
                f"_{text}._\n\n### ✅ Resolved\n")
        assert au.drop_stale_summary(card, 0)[1], text


_BRIEF_23277 = """<!-- CLAUDE_REVIEW_BRIEF -->
## Reviewer's guide v1 — not for the author

> [!NOTE]
> **What this PR changes:**
>
> - `layouts/docs/single.md`: `description` now uses `meta_desc`, falling back to `.Description`.
> - `layouts/docs/list.md`: the same change for docs section pages.
>
> The risk is malformed front matter. The Hugo build passes.
>
> **Review confidence:**
>
> | Dimension | Level | Notes |
> | :--- | :---: | :--- |
> | mechanics | HIGH | |

### ⚠️ Check these before approving

_Nothing needs a human eye beyond the rubber-stamp list below._
"""


def test_changes_replaces_the_brief_bullets_and_nothing_else():
    """pulumi/docs#23277: a second commit removed the `.Description` fallback,
    and the refreshed brief still described the first commit."""
    new = ["`layouts/docs/single.md`: `description` reads `meta_desc` only, written as a quoted string.",
           "`layouts/docs/list.md`: the same change for docs section pages.",
           "`title` is now a quoted string on every docs page."]
    out, swapped = au.replace_changes_bullets(_BRIEF_23277, new)
    assert swapped and "falling back" not in out
    lines = out.splitlines()
    head = lines.index("> **What this PR changes:**")
    assert lines[head + 1:head + 6] == [">", *(f"> - {b}" for b in new), ">"]
    assert lines[head + 6] == "> The risk is malformed front matter. The Hugo build passes."
    untouched = _BRIEF_23277.split("> The risk is", 1)[1]
    assert out.endswith(untouched), "everything after the bullets is byte-identical"
    assert au.replace_changes_bullets(out, new) == (out, True), "idempotent"
    assert au.replace_changes_bullets("## no block here\n", new) == ("## no block here\n", False)


def test_changes_lands_where_pruning_left_no_bullets():
    """After prune_changes_bullets removed every bullet, the block is the
    label, blank quote lines, and the sentence. New bullets go between."""
    bare = _BRIEF_23277.replace(
        "> - `layouts/docs/single.md`: `description` now uses `meta_desc`, falling back to `.Description`.\n"
        "> - `layouts/docs/list.md`: the same change for docs section pages.\n", "")
    out, swapped = au.replace_changes_bullets(bare, ["one change"])
    assert swapped
    lines = out.splitlines()
    head = lines.index("> **What this PR changes:**")
    assert lines[head + 1:head + 5] == [">", "> - one change", ">",
                                        "> The risk is malformed front matter. The Hugo build passes."]


def test_changes_is_applied_through_the_patch_and_omitted_means_untouched():
    brief = BRIEF.replace(
        "> - <TODO: one bullet per meaningful change", "> - `x.md`: the first commit's change <TODO", 1)
    up = _update([{"id": "F1", "action": "resolve", "annotation": "fixed in 9f9f9f9"}])
    _, kept, _, _ = au.apply(AUTHOR, brief, up, head_sha=SHA, actor="cam", auto=False)
    assert "the first commit's change" in kept, "an omitted `changes` leaves the bullets alone"
    up["changes"] = ["`x.md`: what the PR does now.", "A second change."]
    _, b_out, _, _ = au.apply(AUTHOR, brief, up, head_sha=SHA, actor="cam", auto=False)
    assert "the first commit's change" not in b_out
    assert "> - `x.md`: what the PR does now.\n> - A second change.\n>\n" in b_out
    assert "### ⚠️ Check these before approving" in b_out and "**Review confidence:**" in b_out


def test_changes_shape_is_normalized_then_validated():
    """Same split as `summary`: empties, placeholders, copied list markers,
    and overlong bullets are repaired; a wrong type is a contract violation."""
    for empty in (None, "", [], ["", "<one bullet per change>"]):
        up = _update([])
        up["changes"] = empty
        fixed, _ = au.normalize_update(up)
        assert "changes" not in fixed, repr(empty)
    up = _update([])
    up["changes"] = ["> - copied from the card", "- dashed", "two\nlines", "x" * 400]
    fixed, notes = au.normalize_update(up)
    assert fixed["changes"][:3] == ["copied from the card", "dashed", "two lines"]
    assert len(fixed["changes"][3]) <= au.CHANGE_BULLET_MAX
    assert any("changes[0]" in n and "list marker" in n for n in notes)
    assert not au.validate_update(fixed, set())
    for bad in ("one string, not a list", [1, 2], ["ok", ""]):
        up = _update([])
        up["changes"] = bad
        assert any("update.changes" in p for p in au.validate_update(up, set())), repr(bad)
    up = _update([])
    up["changes"] = "one string, not a list"
    try:
        au.apply(AUTHOR, BRIEF, up, head_sha=SHA, actor="cam", auto=False)
    except au.UpdateError as exc:
        assert "update.changes" in str(exc)
    else:
        raise AssertionError("a non-list `changes` must be rejected")


def test_changes_without_a_block_warns_and_still_publishes(capsys):
    brief = BRIEF.replace("> **What this PR changes:**", "> **Summary:**", 1)
    up = _update([])
    up["changes"] = ["a change"]
    _, b_out, _, _ = au.apply(AUTHOR, brief, up, head_sha=SHA, actor="cam", auto=False)
    assert "> - a change" not in b_out
    assert "`changes` was not applied" in capsys.readouterr().err
