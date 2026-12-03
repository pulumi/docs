#!/usr/bin/env python3
"""Tests for the `staging:hold` label: staging-hold.py and the workflows that
enforce it."""

from __future__ import annotations

import importlib.util
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent
WORKFLOWS = REPO_ROOT / ".github" / "workflows"

_spec = importlib.util.spec_from_file_location("staging_hold", HERE / "staging-hold.py")
sh = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
sys.modules[_spec.name] = sh
_spec.loader.exec_module(sh)

REPO = "pulumi/docs"


def fake_api(issues, prs, events):
    def api(path):
        if path.startswith(f"repos/{REPO}/issues?"):
            assert "labels=staging:hold" in path and "state=open" in path
            return issues
        if path.startswith(f"repos/{REPO}/pulls/"):
            return prs[int(path.rsplit("/", 1)[1])]
        if "/events" in path:
            return events[int(path.split("/")[4])]
        raise AssertionError(path)
    return api


def labeled(login, when, name="staging:hold"):
    return {"event": "labeled", "label": {"name": name}, "actor": {"login": login}, "created_at": when}


def test_self_test_passes():
    assert sh._self_test() == 0


def test_list_reads_head_ref_and_who_labeled_it_last():
    api = fake_api(
        issues=[{"number": 7, "title": "Cutover", "html_url": "https://github.com/pulumi/docs/pull/7",
                 "pull_request": {}},
                {"number": 8, "title": "An issue, not a PR", "html_url": "u"}],
        prs={7: {"head": {"ref": "chris/cutover"}}},
        events={7: [labeled("cam", "2026-12-01T01:00:00Z"),
                    {"event": "unlabeled", "label": {"name": "staging:hold"}},
                    labeled("chris", "2026-12-01T07:00:00Z"),
                    labeled("eve", "2026-12-01T08:00:00Z", name="other")]},
    )
    holds = sh.list_holds(REPO, api=api)
    assert [(h.number, h.head_ref, h.held_by, h.held_since) for h in holds] == [
        (7, "chris/cutover", "chris", "2026-12-01T07:00:00Z")]


def test_push_is_blocked_by_any_hold_and_a_branch_only_by_someone_elses():
    mine = sh.Hold(7, "t", "u", "chris/cutover", "chris", "")
    assert sh.blocking([mine], None) == [mine]
    assert sh.blocking([mine], "chris/cutover") == []
    assert sh.blocking([mine], "jeff/other") == [mine]
    assert sh.blocking([], None) == []


def test_refusal_names_the_holder_for_the_callers_grep():
    msg = sh.refusal([sh.Hold(7, "t", "https://github.com/pulumi/docs/pull/7", "b", "chris", "")])
    assert msg.startswith("staging is held by #7 by @chris (")


def test_reminder_lists_each_hold_and_is_empty_without_one():
    now = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)
    assert sh.reminder([], now) == ""
    text = sh.reminder([sh.Hold(7, "Cutover", "https://x/7", "b", "chris", "2026-12-01T07:00:00Z")], now)
    assert "<https://x/7|#7 Cutover> (held by @chris for 2d 8h)" in text


def test_check_fails_open_when_the_api_is_unreadable(monkeypatch):
    def boom(repo):
        raise RuntimeError("502")
    monkeypatch.setattr(sh, "list_holds", boom)
    assert sh.main(["check", "--repo", REPO, "--event", "push"]) == 0


def test_check_exit_codes(monkeypatch, capsys):
    hold = sh.Hold(7, "t", "u", "chris/cutover", "chris", "")
    monkeypatch.setattr(sh, "list_holds", lambda repo: [hold])
    assert sh.main(["check", "--repo", REPO, "--event", "push"]) == sh.HELD
    assert sh.main(["check", "--repo", REPO, "--head-ref", "jeff/x"]) == sh.HELD
    assert sh.main(["check", "--repo", REPO, "--head-ref", "chris/cutover"]) == 0
    assert "staging is held by #7" in capsys.readouterr().out


def test_master_pushes_check_the_hold_and_dispatches_do_not():
    wf = yaml.safe_load((WORKFLOWS / "testing-build-and-deploy.yml").read_text())
    hold = wf["jobs"]["hold"]
    assert hold["if"] == "github.event_name == 'push'"
    build = wf["jobs"]["buildSite"]
    assert build["needs"] == "hold"
    assert "!cancelled()" in build["if"] and "needs.hold.outputs.held != 'true'" in build["if"]


def test_staging_deploy_refuses_before_dispatching():
    script = (HERE / "staging-deploy.sh").read_text()
    assert script.index("staging-hold.py") < script.index("gh workflow run")


def test_hold_workflow_runs_the_default_branch_copy_and_no_pr_code():
    text = (WORKFLOWS / "staging-hold.yml").read_text()
    wf = yaml.safe_load(text)
    assert "pull_request_target" in wf[True]
    for job in wf["jobs"].values():
        for step in job.get("steps", []):
            ref = (step.get("with") or {}).get("ref", "")
            assert "head" not in ref
    assert "pull_request.head.ref" not in text and "pull_request.head.sha" not in text


def test_tip_is_posted_once_per_pr():
    wf = yaml.safe_load((WORKFLOWS / "staging-hold.yml").read_text())
    run = "\n".join(s.get("run", "") for s in wf["jobs"]["tip"]["steps"])
    assert "staging-hold-tip" in run and "grep -qF" in run
    assert "staging_evidence_required" in run
