"""pytest suite for routing.py — the lane-routing config loader/resolver.

Discovered by `make test-review-pipeline` via
`scripts/content-review/test_*.py` / `scripts/blog-review/test_*.py`-style
standalone collection is NOT how this one runs — it's plain pytest, picked
up the same way `.claude/commands/docs-review/scripts/` is: run directly
with `python3 -m pytest scripts/review-v3/`. See
`scripts/test-review-pipeline.sh`.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

import routing

HERE = Path(__file__).resolve().parent


@pytest.fixture
def base_config() -> dict:
    return copy.deepcopy(routing._CANNED_CONFIG)


@pytest.fixture
def config(base_config) -> routing.Config:
    cfg, errors, _warnings = routing.validate_raw(base_config)
    assert errors == []
    return cfg


# ---- validation failure modes, one per rule --------------------------------


def test_unknown_top_level_key_is_error(base_config):
    base_config["surprise"] = True
    _, errors, _ = routing.validate_raw(base_config)
    assert any("unknown key" in e and "top level" in e for e in errors)


def test_schema_not_one_is_error(base_config):
    base_config["schema"] = 2
    _, errors, _ = routing.validate_raw(base_config)
    assert any("schema must be 1" in e for e in errors)


def test_schema_missing_is_error(base_config):
    del base_config["schema"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("schema must be 1" in e for e in errors)


def test_matrix_role_absent_from_teams_is_error(base_config):
    base_config["matrix"]["docs"]["substantive"] = "no-such-team"
    _, errors, _ = routing.validate_raw(base_config)
    assert any(
        "matrix.docs.substantive names unknown role" in e for e in errors
    )


@pytest.mark.parametrize("change_type", ["mechanical", "substantive"])
def test_matrix_role_none_is_now_an_error(base_config, change_type):
    """Every governed PR must resolve to an approver team.

    `none` used to mean "no human gate", which was only ever true inside the
    Sentinel — GitHub's required-review rule doesn't read this config. So a
    `none` cell removed the reviewer request and told the author nobody was
    needed, while a human stamped it by hand anyway. The parser rejects it
    now so the assumption can't be reintroduced quietly.
    """
    base_config["matrix"]["docs"][change_type] = "none"
    _, errors, _ = routing.validate_raw(base_config)
    assert any(f"matrix.docs.{change_type} is 'none'" in e for e in errors)
    # The message has to name the alternatives, or the next person just
    # picks a team at random to get past it.
    assert any("mechanical" in e and "not_governed" in e for e in errors)


def test_matrix_missing_subject_is_error(base_config):
    del base_config["matrix"]["website"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("missing required subject 'website'" in e for e in errors)


def test_matrix_unknown_subject_is_error(base_config):
    base_config["matrix"]["gadgets"] = {"mechanical": "tools", "substantive": "tools"}
    _, errors, _ = routing.validate_raw(base_config)
    assert any("unknown subject 'gadgets'" in e for e in errors)


def test_matrix_cell_unknown_key_is_error(base_config):
    base_config["matrix"]["docs"]["surprise"] = "tools"
    _, errors, _ = routing.validate_raw(base_config)
    assert any("matrix.docs: unknown key 'surprise'" in e for e in errors)


def test_retired_matrix_staging_evidence_key_is_error(base_config):
    """`staging_evidence` moved out of the matrix and onto its own
    path-keyed section. A config that still carries the cell must fail
    closed — silently ignoring it would drop gate G4 for every path."""
    base_config["matrix"]["infra"]["staging_evidence"] = "required"
    _, errors, _ = routing.validate_raw(base_config)
    assert any("matrix.infra: unknown key 'staging_evidence'" in e for e in errors)


def test_staging_evidence_section_is_required(base_config):
    del base_config["staging_evidence"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("staging_evidence must be a mapping" in e for e in errors)


def test_staging_evidence_unknown_key_is_error(base_config):
    base_config["staging_evidence"]["surprise"] = True
    _, errors, _ = routing.validate_raw(base_config)
    assert any("staging_evidence: unknown key 'surprise'" in e for e in errors)


@pytest.mark.parametrize("paths", [[], "infrastructure/", None, {}])
def test_staging_evidence_paths_must_be_a_nonempty_list(base_config, paths):
    base_config["staging_evidence"]["paths"] = paths
    _, errors, _ = routing.validate_raw(base_config)
    assert any("staging_evidence.paths must be a non-empty list" in e for e in errors)


def test_staging_evidence_paths_rejects_blank_and_absolute(base_config):
    base_config["staging_evidence"]["paths"] = ["infrastructure/", "  ", "/Makefile"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("staging_evidence.paths[1] must be a non-empty string" in e for e in errors)
    assert any("staging_evidence.paths[2] must be repo-root-relative" in e for e in errors)


def test_missing_sla_entry_for_matrix_role_is_error(base_config):
    del base_config["sla"]["tools"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("sla is missing entry for role 'tools'" in e for e in errors)


def test_missing_sla_entry_for_claims_overlay_role_is_error(base_config):
    # marketing is used by both the matrix (blog/website) and the overlay;
    # dropping it must still be caught via the matrix-usage path.
    del base_config["sla"]["marketing"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("sla is missing entry for role 'marketing'" in e for e in errors)


def test_malformed_team_slug_is_error(base_config):
    base_config["teams"]["tools"] = "docs-tools"  # missing 'org/'
    _, errors, _ = routing.validate_raw(base_config)
    assert any("not a valid 'org/slug' team reference" in e for e in errors)


def test_non_positive_business_days_is_error(base_config):
    base_config["sla"]["tools"]["business_days"] = 0
    _, errors, _ = routing.validate_raw(base_config)
    assert any("business_days must be a positive integer" in e for e in errors)


def test_negative_business_days_is_error(base_config):
    base_config["sla"]["tools"]["business_days"] = -1
    _, errors, _ = routing.validate_raw(base_config)
    assert any("business_days must be a positive integer" in e for e in errors)


def test_warn_days_gte_close_days_is_error(base_config):
    base_config["author_staleness"] = {"warn_days": 21, "close_days": 21}
    _, errors, _ = routing.validate_raw(base_config)
    assert any("must be less than" in e for e in errors)


def test_warn_days_less_than_close_days_is_valid(base_config):
    _, errors, _ = routing.validate_raw(base_config)
    assert errors == []


def test_claims_overlay_unknown_role_is_error(base_config):
    base_config["claims_overlay"]["add"] = "ghostwriters"
    _, errors, _ = routing.validate_raw(base_config)
    assert any("claims_overlay.add names unknown role" in e for e in errors)


def test_external_contributors_unknown_gate_is_error(base_config):
    base_config["external_contributors"]["skip_gates"] = ["made-up-gate"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("unknown gate" in e for e in errors)


def test_waive_missing_key_is_error(base_config):
    del base_config["waive"]["log_prefix"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("waive.log_prefix must be a non-empty string" in e for e in errors)


# ---- TODO escalate_to: valid but flagged -----------------------------------


def test_todo_escalate_to_is_warning_not_error(base_config):
    base_config["sla"]["tools"]["escalate_to"] = "TODO-tools-lead"
    cfg, errors, warnings = routing.validate_raw(base_config)
    assert errors == []
    assert cfg is not None
    assert any("TODO placeholder" in w for w in warnings)


def test_non_todo_escalate_to_produces_no_warning(base_config):
    base_config["sla"]["tools"]["escalate_to"] = "@real-human"
    base_config["sla"]["docs-guild"]["escalate_to"] = "@real-human-2"
    base_config["sla"]["marketing"]["escalate_to"] = "@real-human-3"
    _, errors, warnings = routing.validate_raw(base_config)
    assert errors == []
    assert warnings == []


# ---- load_config / real file on disk ---------------------------------------


def test_load_config_raises_on_invalid(tmp_path):
    bad = tmp_path / "bad.yml"
    bad.write_text("schema: 2\n")
    with pytest.raises(routing.RoutingConfigError):
        routing.load_config(bad)


def test_load_config_real_file_is_valid():
    cfg = routing.load_config(routing.DEFAULT_CONFIG_PATH)
    assert cfg.schema == 1
    assert "tools" in cfg.teams
    # Every escalation contact is a real handle now (2026-09-11); a TODO
    # creeping back in should be a visible test change, not a silent warning.
    assert cfg.warnings == []
    assert cfg.matrix["frontend"]["substantive"] == "marketing"
    assert cfg.matrix["other"]["substantive"] == "tools"
    assert routing.not_governed_reason(cfg, "dependabot[bot]")
    assert routing.not_governed_reason(cfg, "pulumi-bot") is None
    # Every cell routes somewhere — no unrouted lanes in the live config.
    for subject, cell in cfg.matrix.items():
        for change_type in routing.CHANGE_TYPES:
            assert cell[change_type] in cfg.teams, (subject, change_type)
    # Every bot that opens PRs on this repo is on the denylist.
    assert {"pulumi-bot", "workprentice[bot]", "github-copilot[bot]",
            "eon-pulumi-agent[bot]", "eon-pulumi[bot]",
            "dependabot[bot]", "pulumi-renovate[bot]"} <= set(cfg.bots)
    assert not hasattr(cfg, "auto_approve")


# ---- not_governed ---------------------------------------------------------


def test_not_governed_is_optional(base_config):
    del base_config["not_governed"]
    cfg, errors, _ = routing.validate_raw(base_config)
    assert errors == []
    assert cfg.not_governed == {}
    assert routing.not_governed_reason(cfg, "dependabot[bot]") is None
    assert routing.generated_update_lane(cfg, "pulumi-bot", {"automation/merge"}, "rbac-scopes/1-2") is None


def test_retired_auto_approve_section_is_error(base_config):
    """`auto_approve` let a bot author pass G3 with no approval at all.

    Nothing consumed the flag it set, and GitHub's required review doesn't
    read this file, so it only made G3 report a pass the merge box
    disagreed with. Deleted — and a config still carrying it fails closed
    rather than having the key silently ignored.
    """
    base_config["auto_approve"] = {"authors": ["pulumi-bot"]}
    _, errors, _ = routing.validate_raw(base_config)
    assert any("unknown key 'auto_approve'" in e for e in errors)


def test_auto_approve_helper_is_gone():
    assert not hasattr(routing, "auto_approve_author")


def test_not_governed_unknown_key_is_error(base_config):
    base_config["not_governed"]["labels"] = ["x"]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("not_governed: unknown key 'labels'" in e for e in errors)


def test_retired_author_label_pairs_is_error(base_config):
    """An author and a label say who opened a PR and what someone called it,
    not what it changes. A config still carrying the pair fails closed."""
    base_config["not_governed"]["author_label_pairs"] = [{"author": "pulumi-bot", "label": "automation/merge"}]
    _, errors, _ = routing.validate_raw(base_config)
    assert any("author_label_pairs is retired" in e for e in errors)
    assert not any("unknown key 'author_label_pairs'" in e for e in errors)


@pytest.mark.parametrize("mutate, expected", [
    (lambda gu: gu.pop("label"), "generated_updates.label"),
    (lambda gu: gu.update(lanes=[]), "generated_updates.lanes must be a non-empty list"),
    (lambda gu: gu.pop("pushers"), "generated_updates.pushers"),
    (lambda gu: gu.update(pushers=[]), "generated_updates.pushers"),
    (lambda gu: gu["lanes"][0].pop("paths"), "lanes[0].paths"),
    (lambda gu: gu["lanes"][0].update(paths=[".github/workflows/"]), "outside dot-directories"),
    (lambda gu: gu["lanes"][0].update(paths=["../x"]), "outside dot-directories"),
    (lambda gu: gu["lanes"][0].update(paths=["/"]), "outside dot-directories"),
    (lambda gu: gu["lanes"][0].update(branch="rbac scopes"), "lanes[0].branch"),
    (lambda gu: gu["lanes"][0].update(branch="rbac-*"), "lanes[0].branch"),
    (lambda gu: gu["lanes"].append(dict(gu["lanes"][0])), "listed twice"),
    (lambda gu: gu["lanes"][0].update(label="x"), "unknown key 'label'"),
])
def test_generated_updates_validation(base_config, mutate, expected):
    mutate(base_config["not_governed"]["generated_updates"])
    _, errors, _ = routing.validate_raw(base_config)
    assert any(expected in e for e in errors), errors


def test_not_governed_authors_must_be_list(base_config):
    base_config["not_governed"]["authors"] = "dependabot[bot]"
    _, errors, _ = routing.validate_raw(base_config)
    assert any("not_governed.authors must be a list" in e for e in errors)


BOT = "pulumi-bot"
LABEL = "automation/merge"
SHA = "a" * 40
PUSHED_AT = "2026-12-16T07:04:34Z"


def _run(**over):
    run = dict(id=48744869707, run_number=31, path=".github/workflows/update-rbac-scopes.yml",
               head_branch="master", event="schedule", status="completed",
               created_at="2026-12-16T07:03:19Z", updated_at="2026-12-16T07:06:59Z")
    run.update(over)
    return run


def _created(**over):
    entry = {"activity_type": "branch_creation", "actor": {"login": BOT}, "after": SHA, "timestamp": PUSHED_AT}
    entry.update(over)
    return entry


def _holds(config, **over):
    lane = routing.generated_update_lane(config, BOT, {LABEL}, "rbac-scopes/48744869707-31")
    assert lane is not None
    facts = dict(
        head_sha=SHA, base_ref="master", default_branch="master", same_repo=True,
        files=[{"filename": "data/rbac_scopes.json"}], changed_files=1,
        activity=[{"activity_type": "branch_creation", "actor": {"login": BOT}, "after": SHA,
                   "timestamp": PUSHED_AT}],
        label_events=[{"label": {"name": LABEL}, "actor": {"login": BOT}}],
        branch="rbac-scopes/48744869707-31", runs=[_run()],
    )
    facts.update(over)
    return routing.generated_update_holds(config, lane, **facts)


def test_generated_update_lane_needs_author_label_and_branch(config):
    lane = routing.generated_update_lane(config, BOT, {LABEL, "domain:docs"}, "rbac-scopes/1-2")
    assert lane and lane["branch"] == "rbac-scopes/<run>"
    assert routing.generated_update_lane(config, BOT, set(), "rbac-scopes/1-2") is None
    assert routing.generated_update_lane(config, "someone", {LABEL}, "rbac-scopes/1-2") is None
    # The label on any other pulumi-bot branch claims nothing.
    for branch in ("content-review/docs-x", "fix/broken-links-2026-12-16", "rbac-scopes/1-2/x",
                   "rbac-scopes/update", "x/rbac-scopes/1-2", "rbac-scopes/1-2\nmaster", "rbac-scopes/"):
        assert routing.generated_update_lane(config, BOT, {LABEL}, branch) is None, branch


def test_generated_update_with_nothing_wrong_has_no_holds(config):
    assert _holds(config) == []
    # Some generators push with the workflow's own token.
    assert _holds(config, activity=[{"activity_type": "branch_creation", "actor": {"login": "github-actions[bot]"},
                                     "after": SHA, "timestamp": PUSHED_AT}]) == []


@pytest.mark.parametrize("over, expected", [
    (dict(same_repo=False), "another repository"),
    (dict(base_ref="release"), "targets `release`"),
    (dict(files=[], changed_files=0), "changes no files"),
    (dict(files=[{"filename": "data/rbac_scopes.json"}, {"filename": "data/rbac_scope_notes.yaml"}],
          changed_files=2), "`data/rbac_scope_notes.yaml` is outside"),
    (dict(files=[{"filename": "data/rbac_scopes.json", "previous_filename": "scripts/x.sh"}]),
     "`scripts/x.sh` is outside"),
    (dict(files=[{"filename": "data/rbac_scopes.json.sh"}]), "is outside"),
    # GitHub's file list stops at 3,000; a short list proves nothing.
    (dict(changed_files=2), "1 of the PR's 2 changed files"),
    (dict(activity=[]), "no recorded pushes"),
    (dict(activity=[{"actor": {"login": BOT}, "after": "b" * 40},
                    {"actor": {"login": "someone"}, "after": SHA}]), "pushes from someone"),
    (dict(activity=[{"actor": {"login": BOT}, "after": "b" * 40}]), "don't include the PR's head commit"),
    (dict(activity=[{"actor": {"login": BOT}, "after": SHA}] * routing.ACTIVITY_PAGE_SIZE), "too many pushes"),
    (dict(activity=[{"after": SHA}]), "pushes from unknown"),
    (dict(runs=[]), "no run of `update-rbac-scopes.yml` on `master`"),
    (dict(runs=[_run(path=".github/workflows/claude.yml")]), "no run of"),
    (dict(runs=[_run(head_branch="someone/branch")]), "no run of"),
    (dict(runs=[_run(event="pull_request")]), "no run of"),
    (dict(runs=[_run(event="issue_comment")]), "no run of"),
    # The run the branch is named after, not another run of the workflow.
    (dict(runs=[_run(id=1)]), "no run of"),
    (dict(runs=[_run(run_number=32)]), "no run of"),
    (dict(runs=[_run(created_at=None)]), "no run of"),
    (dict(runs=[_run(updated_at=None)]), "no run of"),
    # A push once the run has finished is somebody else's.
    # A run-named branch is pushed once, by the run, when it is created.
    (dict(activity=[_created(after="b" * 40), dict(_created(timestamp="2026-12-16T07:04:40Z"), activity_type="push")]),
     "pushes besides the one that created it"),
    (dict(activity=[dict(_created(), activity_type="force_push")]), "pushes besides the one that created it"),
    (dict(activity=[_created(timestamp="2026-12-16T09:00:00Z")]), "a push from outside a run"),
    (dict(activity=[_created(timestamp=None)]), "a push from outside a run"),
    # The window is the run plus the clock skew, at both ends.
    (dict(activity=[_created(timestamp="2026-12-16T07:01:18Z")]), "a push from outside a run"),
    (dict(activity=[_created(timestamp="2026-12-16T07:09:00Z")]), "a push from outside a run"),
    # A file name is the PR's to choose, and the message goes to a job log.
    (dict(files=[{"filename": "x\n::set-output name=approve::true`"}]), "`x?::set-output name=approve::true?` is outside"),
    (dict(label_events=[]), "no record of who applied"),
    (dict(label_events=[{"label": {"name": LABEL}, "actor": {"login": BOT}},
                        {"label": {"name": LABEL}, "actor": {"login": "someone"}}]), "applied by someone"),
    (dict(label_events=[{"label": {"name": "domain:docs"}, "actor": {"login": BOT}}]), "no record of who applied"),
])
def test_generated_update_holds(config, over, expected):
    holds = _holds(config, **over)
    assert any(expected in h for h in holds), holds


@pytest.mark.parametrize("stamp", ["2026-12-16T07:01:20Z", "2026-12-16T07:08:58Z"])
def test_a_push_within_the_clock_skew_of_the_run_counts(config, stamp):
    assert routing.RUN_WINDOW_SKEW_S == 120
    assert _holds(config, activity=[_created(timestamp=stamp)]) == []


def test_only_pushes_since_the_branch_was_last_created_count(base_config):
    """`self-hosted-feature-parity/update` is reused for every PR, so its
    history holds earlier PRs' pushes, including fixes people pushed to them."""
    def entry(ts, kind, who, after):
        return {"timestamp": ts, "activity_type": kind, "actor": {"login": who}, "after": after}
    earlier = [entry("2026-12-01T00:00:00Z", "branch_creation", BOT, "1" * 40),
               entry("2026-12-02T00:00:00Z", "push", "someone", "2" * 40),
               entry("2026-12-03T00:00:00Z", "branch_deletion", BOT, "0" * 40)]
    current = [entry("2026-12-10T00:00:00Z", "branch_creation", BOT, "3" * 40),
               entry("2026-12-11T00:00:00Z", "force_push", BOT, SHA)]
    lane = base_config["not_governed"]["generated_updates"]["lanes"][0]
    lane.update(branch="parity/update", workflow="parity.yml", pushers=[BOT])
    config, errors, _ = routing.validate_raw(base_config)
    assert not errors
    lane = routing.generated_update_lane(config, BOT, {LABEL}, "parity/update")
    running = [_run(path=".github/workflows/parity.yml", created_at="2026-12-09T00:00:00Z", status="in_progress")]

    def _holds(config, activity):
        return routing.generated_update_holds(
            config, lane, head_sha=SHA, base_ref="master", default_branch="master", same_repo=True,
            files=[{"filename": "data/rbac_scopes.json"}], changed_files=1, activity=activity,
            label_events=[{"label": {"name": LABEL}, "actor": {"login": BOT}}],
            branch="parity/update", runs=running)

    # Whatever order the API returns them in.
    assert _holds(config, activity=earlier + current) == []
    assert _holds(config, activity=list(reversed(earlier + current))) == []
    # A person's push to the current branch still holds it.
    mine = current + [entry("2026-12-10T12:00:00Z", "push", "someone", "4" * 40)]
    assert any("pushes from someone" in h for h in _holds(config, activity=earlier + mine))
    # A long history is fine once it reaches the creation.
    many = [entry(f"2026-12-12T00:{i // 60:02d}:{i % 60:02d}Z", "force_push", BOT, SHA)
            for i in range(routing.ACTIVITY_PAGE_SIZE)]
    assert _holds(config, activity=current + many) == []
    assert any("too many pushes" in h for h in _holds(config, activity=many))


def test_a_fixed_branch_is_matched_to_a_run_by_time(base_config):
    lane = base_config["not_governed"]["generated_updates"]["lanes"][0]
    lane.update(branch="parity/update", workflow="parity.yml", pushers=[BOT])
    config, errors, _ = routing.validate_raw(base_config)
    assert not errors
    lane = routing.generated_update_lane(config, BOT, {LABEL}, "parity/update")
    assert routing.generated_update_run_id(lane, "parity/update") is None

    def holds(runs):
        return routing.generated_update_holds(
            config, lane, head_sha=SHA, base_ref="master", default_branch="master", same_repo=True,
            files=[{"filename": "data/rbac_scopes.json"}], changed_files=1,
            activity=[{"activity_type": "branch_creation", "actor": {"login": BOT}, "after": SHA,
                       "timestamp": PUSHED_AT}],
            label_events=[{"label": {"name": LABEL}, "actor": {"login": BOT}}],
            branch="parity/update", runs=runs)

    night = _run(id=7, run_number=3, path=".github/workflows/parity.yml")
    earlier = dict(night, id=6, created_at="2026-12-15T07:03:19Z", updated_at="2026-12-15T07:06:59Z")
    assert holds([earlier, night]) == []
    assert any("outside a run" in h for h in holds([earlier]))


def test_directory_paths_match_by_prefix_and_files_exactly(base_config):
    base_config["not_governed"]["generated_updates"]["lanes"][0]["paths"] = ["data/policy/", "static/latest-version"]
    config, errors, _ = routing.validate_raw(base_config)
    assert errors == []
    ok = [{"filename": "data/policy/a/b.json"}, {"filename": "static/latest-version"}]
    assert _holds(config, files=ok, changed_files=2) == []
    for name in ("data/policy", "data/policy.json", "static/latest-version/x", "static/latest-version2"):
        assert _holds(config, files=[{"filename": name}]), name


def test_real_config_lanes_cover_every_generator_that_applies_the_label():
    """A generator that labels its PR `automation/merge` but has no lane
    opens PRs nothing approves, so derive the list from the workflows."""
    import re
    cfg = routing.load_config(str(routing.DEFAULT_CONFIG_PATH))
    workflows = HERE.parent.parent / ".github" / "workflows"
    checked = 0
    for wf in sorted(workflows.glob("*.yml")):
        text = "\n".join(l for l in wf.read_text().splitlines() if not l.lstrip().startswith("#"))
        if "automation/merge" not in text or wf.name in ("auto-approve-for-auto-merge.yml", "review-sentinel.yml"):
            continue
        branches = set(re.findall(r'source_branch: "([^"$]+)/\$\{\{ github\.run_id \}\}-\$\{\{ github\.run_number \}\}"', text))
        branches = {b + "/1-2" for b in branches} | set(re.findall(r"branch=(self-hosted-feature-parity/update)", text))
        assert branches, f"{wf.name}: can't tell which branch it opens its PR from"
        for branch in branches:
            lane = routing.generated_update_lane(cfg, BOT, {LABEL}, branch)
            assert lane, f"{wf.name}: no lane for {branch}"
            assert lane["workflow"] == wf.name, f"{branch}: made by {wf.name}, lane says {lane['workflow']}"
            checked += 1
    assert checked >= 25


# ---- frontend / other subjects -----------------------------------------------


def test_frontend_routes_to_marketing_without_staging_evidence(config):
    for path in ("layouts/partials/foo.html", "theme/src/scss/_x.scss",
                 "assets/fingerprinted/images/x.svg", "static/images/logo.png"):
        r = routing.resolve_lanes([path], mechanical=False, claims=False, config=config)
        assert r.roles == {"marketing"}, path
        assert r.staging_evidence_required is False, path
        assert r.subjects[path] == "frontend"


def test_other_routes_to_tools_and_dedupes_with_infra(config):
    r = routing.resolve_lanes([".claude/commands/x/SKILL.md"], mechanical=False, claims=False, config=config)
    assert r.roles == {"tools"}
    assert r.staging_evidence_required is False
    r2 = routing.resolve_lanes(
        [".github/workflows/ci.yml", ".claude/commands/x/SKILL.md", "data/versions.json"],
        mechanical=False, claims=False, config=config,
    )
    assert r2.roles == {"tools"}
    # subject:infra, but an arbitrary workflow is not on staging_evidence.paths.
    assert r2.staging_evidence_required is False


def test_content_data_files_route_with_their_content(config):
    r = routing.resolve_lanes(
        ["content/docs/foo.md", "data/docs_menu_sections.yml"],
        mechanical=False, claims=False, config=config,
    )
    assert r.roles == {"docs-guild"}
    assert r.subjects["data/docs_menu_sections.yml"] == "docs"


# ---- resolve_lanes cases ----------------------------------------------------


def test_pure_docs_mechanical_still_routes_to_the_lane_team(config):
    """`mechanical` skips the model review, not the approver.

    It used to resolve to no roles, which meant no reviewer was requested
    and G3 reported "no human approval required" — on a repo whose own
    rules require an approving review regardless.
    """
    r = routing.resolve_lanes(["content/docs/foo.md"], mechanical=True, claims=False, config=config)
    assert r.roles == {"docs-guild"}
    assert r.staging_evidence_required is False


def test_no_governed_path_resolves_to_zero_roles(config):
    """The invariant behind "every PR is routed": for every subject and
    both change types, some team is always on the hook."""
    for path in ("content/docs/a.md", "content/blog/b/index.md",
                 "content/pricing.md", "static/programs/p/index.ts",
                 "scripts/x.sh", "layouts/y.html", "unplaceable.xyz"):
        for mechanical in (True, False):
            r = routing.resolve_lanes([path], mechanical=mechanical,
                                      claims=False, config=config)
            assert r.roles, (path, mechanical)


def test_docs_substantive_docs_guild(config):
    r = routing.resolve_lanes(["content/docs/foo.md"], mechanical=False, claims=False, config=config)
    assert r.roles == {"docs-guild"}


def test_mixed_docs_blog_substantive_both_roles(config):
    r = routing.resolve_lanes(
        ["content/docs/foo.md", "content/blog/bar/index.md"],
        mechanical=False,
        claims=False,
        config=config,
    )
    assert r.roles == {"docs-guild", "marketing"}
    assert r.subjects == {
        "content/docs/foo.md": "docs",
        "content/blog/bar/index.md": "blog",
    }


def test_any_infra_file_requires_tools(config):
    r = routing.resolve_lanes(["scripts/build.py"], mechanical=False, claims=False, config=config)
    assert r.roles == {"tools"}
    # subject:infra decides the approver. It does not decide staging.
    assert r.staging_evidence_required is False


def test_one_staging_path_mixed_with_docs_still_requires_staging_evidence(config):
    r = routing.resolve_lanes(
        ["scripts/run-pulumi.sh", "content/docs/foo.md"],
        mechanical=False,
        claims=False,
        config=config,
    )
    assert r.roles == {"tools", "docs-guild"}
    assert r.staging_evidence_required is True
    assert any("staging evidence required: scripts/run-pulumi.sh" in x for x in r.reasons)


def test_infra_mechanical_still_requires_tools(config):
    # Unlike docs/blog/website/programs/other, infra requires tools even
    # for a mechanical change — the matrix says so explicitly.
    r = routing.resolve_lanes([".github/workflows/ci.yml"], mechanical=True, claims=False, config=config)
    assert r.roles == {"tools"}


def test_staging_evidence_is_independent_of_change_type(config):
    """G4 asks "could this alter the deploy", which a one-character diff
    answers the same way a rewrite does. Mechanical must not buy a pass."""
    for mechanical in (True, False):
        r = routing.resolve_lanes(
            ["infrastructure/index.ts"], mechanical=mechanical, claims=False, config=config
        )
        assert r.staging_evidence_required is True, mechanical


def test_staging_evidence_reason_is_recorded_either_way(config):
    hit = routing.resolve_lanes(["Makefile"], mechanical=False, claims=False, config=config)
    assert any("staging evidence required: Makefile" in x for x in hit.reasons)
    miss = routing.resolve_lanes(
        ["content/docs/foo.md"], mechanical=False, claims=False, config=config
    )
    assert any("no changed path requires staging evidence" in x for x in miss.reasons)


# ---- the path matcher ------------------------------------------------------


@pytest.mark.parametrize("pattern,path,want", [
    # A trailing slash is the whole subtree, however deep.
    ("infrastructure/", "infrastructure/index.ts", True),
    ("infrastructure/", "infrastructure/a/b/c.ts", True),
    # ...but not the bare directory name, and not a sibling with a prefix.
    ("infrastructure/", "infrastructure", False),
    ("infrastructure/", "infrastructure-old/index.ts", False),
    # An exact path is exact.
    ("Makefile", "Makefile", True),
    ("Makefile", "Makefile.local", False),
    ("Makefile", "theme/Makefile", False),
    # `*` stays inside one segment — the property fnmatch does NOT have, and
    # the reason this matcher is hand-rolled.
    ("scripts/*.sh", "scripts/ci-push.sh", True),
    ("scripts/*.sh", "scripts/redirects/thing.sh", False),
    ("webpack.*.js", "webpack.config.js", True),
    ("webpack.*.js", "webpack.config.prod.js", True),
    ("webpack.*.js", "theme/webpack.config.js", False),
])
def test_pattern_matcher_segment_semantics(pattern, path, want):
    assert bool(routing._pattern_to_regex(pattern).match(path)) is want


def test_patterns_are_compiled_once_per_config(config):
    first = routing.staging_evidence_patterns(config)
    assert routing.staging_evidence_patterns(config) is first


def test_claims_overlay_stacks_and_forces_substantive(config):
    r = routing.resolve_lanes(["content/docs/foo.md"], mechanical=True, claims=True, config=config)
    assert r.roles == {"docs-guild", "marketing"}
    assert any("forces substantive" in reason for reason in r.reasons)


def test_claims_overlay_on_already_substantive_change(config):
    r = routing.resolve_lanes(
        ["content/blog/bar/index.md"], mechanical=False, claims=True, config=config
    )
    # marketing is both the blog-substantive role and the overlay role;
    # the set collapses to one entry either way.
    assert r.roles == {"marketing"}


def test_unclassifiable_path_is_subject_other(config):
    r = routing.resolve_lanes(["random-file-at-root.txt"], mechanical=False, claims=False, config=config)
    assert r.subjects["random-file-at-root.txt"] == "other"
    # Repo plumbing is the tools team's, and never needs a staging run.
    assert r.roles == {"tools"}
    assert r.staging_evidence_required is False


def test_no_changed_paths_resolves_to_no_roles(config):
    r = routing.resolve_lanes([], mechanical=False, claims=False, config=config)
    assert r.roles == set()
    assert r.subjects == {}


def test_resolution_to_json_shape(config):
    r = routing.resolve_lanes(["content/docs/foo.md"], mechanical=False, claims=False, config=config)
    payload = r.to_json()
    assert set(payload) == {"roles", "staging_evidence_required", "subjects",
                            "overridden", "reasons"}
    assert payload["roles"] == ["docs-guild"]


# ---- classify_path passthrough sanity --------------------------------------


def test_classify_path_is_the_real_triage_function():
    # routing.classify_path must be triage-classify.py's actual function,
    # not a reimplementation that can drift from it.
    assert routing.classify_path("content/docs/foo.md") == "domain:docs"
    assert routing.classify_path("content/blog/bar/index.md") == "domain:blog"
    assert routing.classify_path("scripts/build.py") == "domain:infra"
    assert routing.classify_path("some/unknown/path.txt") is None


def _real_lanes(paths):
    cfg = routing.load_config(str(routing.DEFAULT_CONFIG_PATH))
    return routing.resolve_lanes(paths, False, [], cfg)


def test_the_review_pipelines_need_no_staging_run():
    """A staging deploy demonstrates that the site still builds. Nothing in
    `scripts/review-v3/` and its sibling pipelines is read by the build, so
    the deploy demonstrated nothing about them.

    They are `subject:other` (which buys them a free `mechanical` cell) and
    they are absent from `staging_evidence.paths` (which is what actually
    keeps them off gate G4 now)."""
    for d in ("review-v3", "review-admin", "content-review", "blog-review"):
        r = _real_lanes([f"scripts/{d}/thing.py"])
        assert set(r.subjects.values()) == {"other"}, (d, r.subjects)
        assert r.staging_evidence_required is False, d
        assert "tools" in r.roles, (d, r.roles)


def test_real_config_staging_gate_covers_the_deploy_and_nothing_else():
    """The live `staging_evidence.paths` list, asserted against the paths it
    is meant to catch and the ones it is meant to let through.

    The let-through half is the point of the section, and it grew a lot on
    2026-09-18. The gate exists for one thing: proving `pulumi up` lands.
    Every PR already runs the same pipeline in preview mode via
    `make ci_pull_request_build` and `make ci_pull_request`, so a build script is exercised for real on the
    PR that changes it — the second deploy proved nothing the first had not.
    What a preview cannot do is APPLY, and that gap is the whole gate.

    `scripts/redirects/` is the case that forced the section (PR #21698):
    `domain:infra`, so it used to demand a ~9-minute deploy of a shared,
    lock-contended stack to prove that a two-line data file parsed."""
    requires = (
        # The program `pulumi up` applies.
        "infrastructure/index.ts",
        "infrastructure/Pulumi.www-testing.yaml",
        # The `update` branch a PR never runs, and the call chain into it.
        "scripts/run-pulumi.sh",
        "Makefile",
        "scripts/ci-push.sh",
        # The serializer that keeps two `pulumi up`s off the stack.
        "scripts/await-in-progress.js",
        # ci_push-only: PR builds upload the search index themselves.
        "scripts/generate-search-index.sh",
        # The two workflows that run it.
        ".github/workflows/build-and-deploy.yml",
        ".github/workflows/testing-build-and-deploy.yml",
    )
    for path in requires:
        assert _real_lanes([path]).staging_evidence_required is True, path

    exempt = (
        # Data the deploy reads but cannot be broken by. The #21698 case.
        "scripts/redirects/general-broken-links-redirects.txt",
        # Build scripts. These DO run during a deploy — and during every
        # PR's preview build, which is the point: the PR that changes one
        # has already run it. A second deploy re-proves nothing.
        "package.json",
        "yarn.lock",
        "theme/webpack.config.js",
        "scripts/build-site.sh",
        "scripts/ensure.sh",
        "scripts/minify-css.js",
        "scripts/generate-meta-images.mjs",
        "scripts/sync-and-test-bucket.sh",
        "scripts/make-s3-redirects.js",
        "scripts/search/main.js",
        "scripts/content/generate-docs-content.js",
        # Tooling that never runs during a deploy at all.
        "scripts/review-v3/sentinel.py",
        "scripts/lint/lint-markdown.js",
        "scripts/link-checker/check.js",
        "scripts/social/post.js",
        "scripts/serve.sh",
        "scripts/fetch-github-stars.js",
        # Workflows that are not the deploy.
        ".github/workflows/blog-review-index.yml",
        ".github/workflows/review-sentinel.yml",
        ".github/workflows/check-links.yml",
        # Content, templates, styles.
        "content/blog/foo/index.md",
        "layouts/partials/foo.html",
        "theme/src/scss/main.scss",
    )
    for path in exempt:
        assert _real_lanes([path]).staging_evidence_required is False, path


def test_staging_gate_is_per_path_not_per_pr():
    """One deploy-touching path in the diff arms the gate for the whole PR,
    and the approver is unchanged either way — this section narrows what
    must be demonstrated, not who signs off."""
    mixed = _real_lanes(["scripts/review-v3/act.py", "scripts/run-pulumi.sh"])
    assert mixed.staging_evidence_required is True

    assert (set(_real_lanes(["scripts/review-v3/act.py"]).roles)
            == set(_real_lanes(["Makefile"]).roles)
            == {"tools"})


def test_pr_21698_needs_no_staging_run():
    """The regression this section exists for, verbatim: two blog posts and
    one redirect data file went red on G4 for a staging deploy that raced
    another run for the shared stack and 409'd."""
    r = _real_lanes([
        "content/blog/azure-v6-release/index.md",
        "content/blog/why-azure-resource-manager-templates-suck-for-deployments/index.md",
        "scripts/redirects/general-broken-links-redirects.txt",
    ])
    assert r.staging_evidence_required is False
    # Still reviewed by both lanes; only the deploy requirement is gone.
    assert r.roles == {"blog", "tools"}


# ---- the routing workflow step -------------------------------------------

_TRIAGE_WF = HERE.parents[1] / ".github" / "workflows" / "claude-triage.yml"


@pytest.fixture(scope="module")
def live_config():
    """The real .github/review-routing.yml. Parsed once per module.

    Seven tests were each calling load_config on the live path, and three
    of them ALSO took the canned `config` fixture in their signature and
    then shadowed it with a local load -- so the signature said canned
    while the body used live."""
    return routing.load_config(str(routing.DEFAULT_CONFIG_PATH))


def test_routing_step_runs_on_synchronize_and_only_asks_new_teams():
    """A push that widens the path set must be able to ask the new team.

    The Sentinel resolves required roles from LIVE paths on every
    evaluation, synchronize included. This step used to run only at open /
    ready, so a push that added a `layouts/` file to a docs PR introduced a
    required approver nobody was ever told about — under enforcement, an
    author blocked by a team that was never pinged.

    The fix is NOT "re-request on every push" (that is the notification
    noise the sticky rule exists to prevent). It is: ask a team that has
    never been asked on this PR. The two tests below pin both halves.
    """
    wf = _TRIAGE_WF.read_text()

    def _step(name: str) -> str:
        return wf.split(f"- name: {name}", 1)[1].split("\n      - name:", 1)[0]

    # The decision lives in the resolve step; the request step only spends
    # the token on whatever that step put in `pending`.
    step = _step("Resolve lane reviewers to request")

    # Half one: every step in the lane is reachable on a push. All three
    # carried the `synchronize` exclusion; pinning only one would let the
    # guard come back on another, where the failure is quiet — routing then
    # runs tokenless, or not at all, and only logs a ::warning::.
    for name in ("Resolve lane reviewers to request",
                 "Fetch ESC secrets (org-scoped routing token)",
                 "Request lane reviewers (v3 routing)"):
        assert "github.event.action != 'synchronize'" not in _step(name), (
            f"{name!r} must not exclude synchronize — that is the gap"
        )
        assert "vars.REVIEW_V3_ROUTING == '1'" in _step(name)

    # The token is minted only when there is something to request. It is an
    # OIDC exchange plus a CLI download, and `pending` is empty on nearly
    # every push once the teams have been asked once.
    assert "steps.route.outputs.pending != ''" in _step(
        "Fetch ESC secrets (org-scoped routing token)"), (
        "the ESC fetch must be gated on there being a team to request"
    )

    # Half two: stickiness is preserved by an ever-requested test, and it
    # reads the TIMELINE rather than the PR's current requested_teams.
    # GitHub drops a team from requested_teams the moment a member reviews,
    # so current state would re-ping a team that already answered.
    assert 'select(.event == "review_requested")' in step
    assert "issues/$PR/timeline" in step
    assert "requested_team.slug" in step
    # ...and it must not READ current state. Checked against the step's
    # executable lines only — the comment above it names `requested_teams`
    # precisely to explain why it is the wrong source.
    code = "\n".join(l for l in step.splitlines() if not l.lstrip().startswith("#"))
    assert "requested_teams" not in code, (
        "current requested_teams is not the right source — see the docstring"
    )
    # Exact-slug matching, so `docs-tool` can never satisfy `docs-tools`.
    assert "grep -qxF" in step

    # Half three: a FAILED timeline read must request nobody. An empty
    # `ASKED` makes every required team look never-asked, so discarding the
    # error re-pings all of them — on every push, now that this runs on
    # synchronize. The original spelling was `2>/dev/null | ... || true`:
    # `|| true` threw the status away and `2>/dev/null` threw the reason
    # away. (`pipefail` is set for this step, so the pipe was never the
    # problem — worth stating because the pipeline-exit-status rule is the
    # tempting diagnosis and it is the wrong one.)
    #
    # Asserted on the timeline read's own statement rather than on a
    # variable name, so renaming it or swapping `grep` for a `case` does not
    # fail this test while a reimplementation that drops the status check
    # does.
    read_stmt = next(
        (chunk for chunk in code.split("\n\n")
         if "issues/$PR/timeline" in chunk),
        "",
    )
    assert read_stmt, "could not find the timeline read"
    assert "2>/dev/null" not in read_stmt, (
        "the timeline read must not swallow gh's stderr — a failed read has "
        "to be distinguishable from an empty one"
    )
    assert "|| true" not in read_stmt, (
        "`|| true` discards gh's exit status, which is what made a failed "
        "read look like 'nobody has ever been asked'"
    )
    assert read_stmt.lstrip().startswith("if !"), (
        "the timeline read's exit status must be tested, not discarded"
    )
    assert "exit 0" in read_stmt.split("then", 1)[-1].split("fi", 1)[0], (
        "on a failed timeline read the step must request nobody and return"
    )


def test_no_two_teams_share_a_bare_slug():
    """The ever-asked check compares BARE slugs, so they must be unique.

    The step does `slug="${team##*/}"` and greps that against the timeline's
    `.requested_team.slug`, which is also bare. Two configured teams with
    the same name under different orgs (`pulumi/docs-tools` and
    `pulumi-oss/docs-tools`) would therefore be indistinguishable: asking
    one would permanently mark the other as already asked, and it would
    never be requested on any PR.

    This replaces a test that asserted each slug is `org/name` — which
    `load_config` already rejects (routing.py's `'org/slug' team reference`
    error, covered by its own self-test), on the very call this test makes.
    It could not fail, while its name promised coverage of the workflow step
    it never read.
    """
    cfg = routing.load_config(str(routing.DEFAULT_CONFIG_PATH))
    bare: dict[str, str] = {}
    for role, slug in cfg.teams.items():
        name = slug.rpartition("/")[2]
        assert name not in bare, (
            f"teams.{role} ({slug}) and teams.{bare[name]} ({cfg.teams[bare[name]]}) "
            f"share the bare slug {name!r}; the routing step's ever-asked "
            "check cannot tell them apart"
        )
        bare[name] = role


# ---- ownership overrides --------------------------------------------------


@pytest.mark.parametrize("pattern,path,want", [
    # `**/` is zero or more directories, INCLUDING none.
    ("content/docs/**/get-started/", "content/docs/get-started/x.md", True),
    ("content/docs/**/get-started/", "content/docs/iac/get-started/k8s/x.md", True),
    ("content/docs/**/get-started/", "content/docs/ai/neo/get-started/x.md", True),
    # ...but it does not leak sideways.
    ("content/docs/**/get-started/", "content/docs/iac/concepts/stacks.md", False),
    ("content/docs/**/get-started/", "content/blog/get-started/x.md", False),
    # a get-started-ish sibling directory is not get-started
    ("content/docs/**/get-started/", "content/docs/iac/get-started-old/x.md", False),
    # subtree and single-segment rules still hold alongside it
    ("layouts/partials/openapi/", "layouts/partials/openapi/a/b.html", True),
    ("layouts/partials/openapi/", "layouts/partials/openapix/b.html", False),
    ("scripts/*.sh", "scripts/a/b.sh", False),
])
def test_pattern_matcher_double_star(pattern, path, want):
    assert bool(routing._pattern_to_regex(pattern).match(path)) is want


def test_override_changes_the_owner_and_not_the_subject(live_config):
    """The whole point of putting ownership in its own layer.

    pulumi/docs#21723 was a Hugo bug blanking the Responses section of the
    Cloud REST API reference. Its domain was RIGHT — it is a template and
    wants the Hugo/dark-mode review criteria — and only the approver was
    wrong. Reclassifying it would have fixed routing by breaking the review.
    """
    path = "layouts/partials/openapi/response-schema.html"
    r = routing.resolve_lanes([path], mechanical=False, claims=False, config=live_config)
    assert r.roles == {"tools"}            # was marketing
    assert r.subjects[path] == "frontend"  # unchanged, so criteria are unchanged
    assert r.overridden == {path: "tools"}
    assert any("override:" in x and path in x for x in r.reasons)


def test_the_whole_21723_diff_routes_to_tools_alone(live_config):
    """The single-path test above passed while the real PR still asked
    marketing: #21723 also touched the renderer's stylesheet, which read as
    `frontend` and put marketing back on the request list. Pin the PR's
    actual file list, plus the two REST API index shortcodes, so a partial
    fix can't pass for a complete one again."""
    paths = [
        "assets/fingerprinted/css/openapi.css",
        "layouts/partials/openapi/resolve-schema.html",
        "layouts/partials/openapi/response-schema.html",
        "layouts/shortcodes/openapi-tag-list.html",
        "layouts/shortcodes/schema-components.html",
    ]
    r = routing.resolve_lanes(paths, mechanical=False, claims=False, config=live_config)
    assert r.roles == {"tools"}
    assert set(r.overridden) == set(paths)
    assert set(r.subjects.values()) == {"frontend"}


def test_every_generated_reference_renderer_routes_to_tools(live_config):
    """The package-schema and ESC schema renderers are the same shape as the
    openapi one -- templates over a fetched schema -- and share its
    stylesheet. One path from each, checked on its own, so dropping any of
    them from the override fails here by name."""
    for path in (
        "layouts/partials/package-schema/property-rows.html",
        "layouts/shortcodes/package-schema.html",
        "layouts/partials/esc/property-rows.html",
        "layouts/shortcodes/esc-schema.html",
        "layouts/shortcodes/esc-context-schema.html",
    ):
        r = routing.resolve_lanes([path], mechanical=False, claims=False, config=live_config)
        assert r.roles == {"tools"}, path
        assert r.subjects[path] == "frontend", path


def test_get_started_routes_to_marketing_everywhere_it_lives():
    """pulumi/docs#21718. Get Started is the marketing funnel, not general
    docs, in all seven trees — and in an eighth the day someone adds it."""
    cfg = routing.load_config(str(routing.DEFAULT_CONFIG_PATH))
    for prefix in ("content/docs", "content/docs/iac", "content/docs/esc",
                   "content/docs/administration", "content/docs/deployments",
                   "content/docs/ai/neo", "content/docs/discovery-governance",
                   "content/docs/some-future-product"):
        path = f"{prefix}/get-started/index.md"
        r = routing.resolve_lanes([path], mechanical=False, claims=False, config=cfg)
        assert r.roles == {"marketing"}, path
        assert r.subjects[path] == "docs", path


def test_ordinary_paths_are_untouched_by_the_overrides():
    """An override list that quietly re-owns the ordinary case is worse than
    no override list."""
    cfg = routing.load_config(str(routing.DEFAULT_CONFIG_PATH))
    for path, role in (("content/docs/iac/concepts/stacks.md", "docs-guild"),
                       ("content/blog/p/index.md", "blog"),
                       ("layouts/partials/blog/card/wide.html", "marketing"),
                       ("theme/src/scss/main.scss", "marketing"),
                       ("scripts/review-v3/sentinel.py", "tools")):
        r = routing.resolve_lanes([path], mechanical=False, claims=False, config=cfg)
        assert r.roles == {role}, path
        assert r.overridden == {}, path


def test_override_and_matrix_paths_union_in_a_mixed_diff(live_config):
    r = routing.resolve_lanes(
        ["layouts/partials/openapi/x.html", "content/docs/iac/concepts/stacks.md"],
        mechanical=False, claims=False, config=live_config,
    )
    assert r.roles == {"tools", "docs-guild"}
    assert set(r.overridden) == {"layouts/partials/openapi/x.html"}


def test_override_wins_for_its_path_only(live_config):
    """An overridden path must not also drag its subject into the matrix
    pass — otherwise `layouts/partials/openapi/` would stack marketing on
    top of tools and the override would add an approver instead of moving
    one."""
    r = routing.resolve_lanes(["layouts/partials/openapi/x.html"],
                              mechanical=False, claims=False, config=live_config)
    assert r.roles == {"tools"}
    assert "marketing" not in r.roles


def test_first_matching_override_wins(base_config):
    base_config["overrides"] = [
        {"paths": ["a/"], "role": "tools", "why": "first"},
        {"paths": ["a/"], "role": "marketing", "why": "second, shadowed"},
    ]
    cfg, errors, _ = routing.validate_raw(base_config)
    assert errors == []
    assert routing.override_role(cfg, "a/x.md") == ("tools", "first")


@pytest.mark.parametrize("entry,fragment", [
    ({"paths": ["a/"], "role": "nope", "why": "x"}, "names unknown role"),
    ({"paths": [], "role": "tools", "why": "x"}, "must be a non-empty list"),
    ({"paths": ["/a/"], "role": "tools", "why": "x"}, "repo-root-relative"),
    ({"paths": ["a/"], "role": "tools"}, "why is required"),
    ({"paths": ["a/"], "role": "tools", "why": "x", "huh": 1}, "unknown key 'huh'"),
])
def test_override_validation(base_config, entry, fragment):
    base_config["overrides"] = [entry]
    _, errors, _ = routing.validate_raw(base_config)
    assert any(fragment in e for e in errors), errors


def test_overrides_are_optional(base_config):
    base_config.pop("overrides", None)
    cfg, errors, _ = routing.validate_raw(base_config)
    assert errors == [] and cfg.overrides == []
    assert routing.override_role(cfg, "anything.md") is None


@pytest.fixture(scope="module")
def tracked():
    """Every tracked path, once per module rather than once per test."""
    import subprocess
    return subprocess.run(["git", "ls-files"], cwd=routing.REPO_ROOT,
                          capture_output=True, text=True, check=True).stdout.split()


def test_every_configured_path_pattern_matches_a_tracked_file(live_config, tracked):
    """A pattern matching nothing is a typo or a moved directory, and silent.

    Both pattern-bearing sections at once, and per PATTERN rather than per
    entry. These were two tests in two modules: this one checked each
    override entry with `any()` over its paths, so an entry with one live and
    one dead pattern passed; the `staging_evidence` copy lived in
    test_sentinel.py although every other staging test is here, and had the
    stronger per-pattern assertion. A third section now gets the check for
    free, which is the whole reason the check exists.
    """
    sections: list[tuple[str, str]] = [
        ("staging_evidence.paths", pat)
        for pat in live_config.staging_evidence.get("paths") or []
    ]
    for i, entry in enumerate(live_config.overrides):
        sections += [(f"overrides[{i}].paths", pat) for pat in entry["paths"]]

    # Compile once per pattern, not once per (pattern, tracked file): this
    # comprehension used to rebuild a regex for each of ~12,700 paths.
    dead = [f"{where}: {pat}" for where, pat in sections
            if not any(routing._pattern_to_regex(pat).match(p) for p in tracked)]
    assert not dead, (
        "configured path patterns that match no tracked file:\n  "
        + "\n  ".join(dead)
    )


def test_plain_keeps_pr_text_to_one_printable_line():
    assert routing.plain("data/a b.json") == "data/a b.json"
    assert routing.plain("x\r\n::set-output name=approve::true") == "x??::set-output name=approve::true"
    assert routing.plain("a`b\x1b[0m\u2028") == "a?b?[0m?"
    # The approver's status line goes to the job log through it.
    script = (HERE / "approve-generated-update.py").read_text()
    assert 'line = " ".join(re.sub(r"[^\\x20-\\x7e]", "?", line).split())\n    print(line)' in script
    assert script.count("print(") == 1


def test_a_lane_can_narrow_who_pushes_and_a_fixed_branch_must(base_config):
    gu = base_config["not_governed"]["generated_updates"]
    gu["lanes"][0]["pushers"] = [BOT]
    config, errors, _ = routing.validate_raw(base_config)
    assert not errors
    assert _holds(config) == []
    held = _holds(config, activity=[_created(actor={"login": "github-actions[bot]"})])
    assert any("pushes from github-actions[bot]" in h for h in held)

    gu["lanes"][0].pop("pushers")
    gu["lanes"][0]["branch"] = "parity/update"
    _, errors, _ = routing.validate_raw(base_config)
    assert any("pushers is required for a branch without <run>" in e for e in errors)
    gu["lanes"][0]["pushers"] = []
    _, errors, _ = routing.validate_raw(base_config)
    assert any("pushers must be a non-empty list" in e for e in errors)


def test_real_config_fixed_branches_take_only_the_bots_pushes():
    cfg = routing.load_config(str(routing.DEFAULT_CONFIG_PATH))
    fixed = [l for l in cfg.not_governed["generated_updates"]["lanes"] if routing.RUN_TOKEN not in l["branch"]]
    assert fixed and all(l["pushers"] == [BOT] for l in fixed)
