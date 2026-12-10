#!/usr/bin/env python3
"""Tests for the `staging:hold` label: staging-hold.py and the workflows that
enforce it."""

from __future__ import annotations

import importlib.util
import os
import subprocess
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
    def api(path, paginate=False):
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


def _run_deploy(tmp_path, hold_exit, jobs=("2",)):
    """Run staging-deploy.sh with stub python3 and gh; return (exit, output, gh calls).

    `jobs` is what each successive job-count lookup answers, the last one repeating;
    "fail" makes that lookup exit 1 with nothing on stdout.
    """
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    calls = tmp_path / "gh-calls"
    (bin_dir / "python3").write_text(
        "#!/bin/bash\n"
        f'echo "staging is held by #7 by @chris (https://github.com/pulumi/docs/pull/7)."\n'
        f"exit {hold_exit}\n")
    (bin_dir / "gh").write_text(
        "#!/bin/bash\n"
        f'echo "$*" >> "{calls}"\n'
        'case "$1 $2" in "run list") echo 12345 ;; esac\n'
        f'if [ "$1" = api ]; then\n'
        f'  n=$(grep -c "^api " "{calls}")\n'
        f'  answers=({" ".join(jobs)})\n'
        f'  i=$(( n > ${{#answers[@]}} ? ${{#answers[@]}} - 1 : n - 1 ))\n'
        f'  [ "${{answers[$i]}}" = fail ] && exit 1\n'
        f'  echo "${{answers[$i]}}"\n'
        f'fi\n')
    for stub in bin_dir.iterdir():
        stub.chmod(0o755)
    (bin_dir / "sleep").write_text("#!/bin/bash\n")
    (bin_dir / "sleep").chmod(0o755)
    env = dict(os.environ, PATH=f"{bin_dir}:{os.environ['PATH']}")
    p = subprocess.run(
        ["bash", str(HERE / "staging-deploy.sh"), "--repo", REPO,
         "--head-sha", "c0ffee", "--head-ref", "-weird/branch"],
        capture_output=True, text=True, env=env)
    ran = calls.read_text() if calls.exists() else ""
    return p.returncode, p.stdout + p.stderr, ran


def test_staging_deploy_refuses_a_held_stack_without_dispatching(tmp_path):
    code, out, gh_calls = _run_deploy(tmp_path, hold_exit=3)
    assert code == 3
    assert "::error::staging is held by #7" in out
    assert "workflow run" not in gh_calls


def test_staging_deploy_dispatches_when_not_held(tmp_path):
    code, out, gh_calls = _run_deploy(tmp_path, hold_exit=0)
    assert code == 0, out
    assert "workflow run testing-build-and-deploy.yml" in gh_calls


def test_staging_deploy_warns_and_dispatches_when_the_check_breaks(tmp_path):
    code, out, gh_calls = _run_deploy(tmp_path, hold_exit=2)
    assert code == 0, out
    assert "hold check failed" in out
    assert "workflow run testing-build-and-deploy.yml" in gh_calls


def test_staging_deploy_fails_on_a_dispatched_run_with_no_jobs(tmp_path):
    code, out, gh_calls = _run_deploy(tmp_path, hold_exit=0, jobs=("0",))
    assert code == 4
    assert gh_calls.count("actions/runs/12345/jobs") == 12
    assert "has no jobs, so it will never start" in out
    assert "actions/runs/12345/jobs" in gh_calls


def test_staging_deploy_passes_when_the_job_lookup_fails(tmp_path):
    code, out, _ = _run_deploy(tmp_path, hold_exit=0, jobs=("fail",))
    assert code == 0, out


def test_staging_deploy_waits_for_jobs_to_appear(tmp_path):
    code, out, gh_calls = _run_deploy(tmp_path, hold_exit=0, jobs=("0", "0", "3"))
    assert code == 0, out
    assert gh_calls.count("actions/runs/12345/jobs") == 3


def test_callers_report_a_run_with_no_jobs():
    marker = "has no jobs, so it will never start"
    assert marker in (HERE / "staging-deploy.sh").read_text()
    for name in ("staging-deploy-auto.yml", "staging-deploy-command.yml"):
        assert marker in (WORKFLOWS / name).read_text(), name


def test_head_ref_is_passed_as_one_word():
    assert '--head-ref="$HEAD_REF"' in (HERE / "staging-deploy.sh").read_text()


def test_reminder_escapes_slack_markup_in_titles():
    now = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)
    text = sh.reminder([sh.Hold(7, "a <b> | c & d", "https://x/7", "b", "", "")], now)
    assert "<https://x/7|#7 a &lt;b&gt; ¦ c &amp; d>" in text


def test_list_excludes_and_prints_numbers(monkeypatch, capsys):
    holds = [sh.Hold(n, "t", "u", f"b{n}", "", "") for n in (7, 9)]
    monkeypatch.setattr(sh, "list_holds", lambda repo: holds)
    assert sh.main(["list", "--repo", REPO, "--exclude", "7", "--numbers"]) == 0
    assert capsys.readouterr().out.strip() == "#9"


def test_list_fails_when_holds_are_unreadable(monkeypatch):
    def boom(repo):
        raise RuntimeError("502")
    monkeypatch.setattr(sh, "list_holds", boom)
    assert sh.main(["list", "--repo", REPO]) == 1


def test_health_check_skips_runs_that_built_nothing():
    wf = yaml.safe_load((WORKFLOWS / "post-deployment-health-check.yml").read_text())
    check = wf["jobs"]["health-check"]
    assert check["needs"] == "deployed"
    assert "needs.deployed.outputs.deployed == 'true'" in check["if"]
    run = wf["jobs"]["deployed"]["steps"][0]["run"]
    assert "Install deps and build site" in run
    build = yaml.safe_load((WORKFLOWS / "testing-build-and-deploy.yml").read_text())["jobs"]["buildSite"]
    assert build["name"] == "Install deps and build site"


def test_release_leaves_a_merged_pr_to_its_own_push():
    wf = yaml.safe_load((WORKFLOWS / "staging-hold.yml").read_text())
    run = wf["jobs"]["release"]["steps"][-1]["run"]
    assert run.index('"$MERGED" = "true"') < run.index("gh workflow run")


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


def test_a_branch_starting_with_a_dash_still_gets_checked(monkeypatch):
    monkeypatch.setattr(sh, "list_holds", lambda repo: [sh.Hold(7, "t", "u", "chris/x", "", "")])
    assert sh.main(["check", "--repo", REPO, "--head-ref=-weird/branch"]) == sh.HELD
