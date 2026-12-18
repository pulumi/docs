"""Structural sanity for every workflow file GitHub will try to parse.

GitHub rejects a workflow whose job reuses a step `id`, and it does so at
trigger time, not at merge time: the file merges fine, then every run of
that workflow fails to start and every `gh workflow run` of it returns
HTTP 422. #21557 shipped a second `id: mention` into claude-update.yml and
took the update lane down until the rename landed. `yaml.safe_load` alone
would not have caught it -- duplicate ids are valid YAML.
"""

from __future__ import annotations

import collections
import pathlib
import re

import pytest
import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[4]
_WF_DIR = REPO_ROOT / ".github" / "workflows"
WORKFLOWS = sorted([*_WF_DIR.glob("*.yml"), *_WF_DIR.glob("*.yaml")])


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.name)
def test_workflow_parses_and_step_ids_are_unique_per_job(wf):
    data = yaml.safe_load(wf.read_text())
    assert isinstance(data, dict) and "jobs" in data, f"{wf.name}: no jobs block"
    for job_name, job in (data["jobs"] or {}).items():
        ids = [s.get("id") for s in (job.get("steps") or []) if isinstance(s, dict) and s.get("id")]
        dupes = [k for k, n in collections.Counter(ids).items() if n > 1]
        assert not dupes, (
            f"{wf.name} job {job_name!r} reuses step id(s) {dupes}; GitHub refuses to run "
            "the workflow (\"identifier may not be used more than once within the same scope\")"
        )


def _upload_steps(wf):
    data = yaml.safe_load(wf.read_text())
    for job_name, job in (data.get("jobs") or {}).items():
        for step in job.get("steps") or []:
            if isinstance(step, dict) and str(step.get("uses", "")).startswith("actions/upload-artifact@"):
                yield job_name, step


def _hidden_paths(step) -> list[str]:
    """Upload paths with a dot-prefixed segment (`.foo.json`, `.snap/`)."""
    paths = str((step.get("with") or {}).get("path", "")).split()
    return [p for p in paths
            if any(seg.startswith(".") and seg not in (".", "..") for seg in p.lstrip("!").split("/"))]


@pytest.mark.parametrize("wf", WORKFLOWS, ids=lambda p: p.name)
def test_dotfile_uploads_include_hidden_files(wf):
    """upload-artifact skips hidden files unless told otherwise, and says
    nothing when it does: with `if-no-files-found: ignore` the step goes green
    over an empty bundle. Every pre-step artifact in the review pipeline is a
    dotfile, so an upload that forgets the flag preserves nothing."""
    for job_name, step in _upload_steps(wf):
        hidden = _hidden_paths(step)
        if hidden:
            assert (step.get("with") or {}).get("include-hidden-files") is True, (
                f"{wf.name} job {job_name!r} step {step.get('name')!r} uploads {hidden} "
                "without `include-hidden-files: true`; upload-artifact will silently skip them"
            )


def test_review_uploads_raw_claim_artifacts():
    """The pre-model claim records are the only place a verdict's routing
    inputs (`type`, `source_hint`, `found_by`) survive the run."""
    wf = _WF_DIR / "claude-code-review.yml"
    steps = [s for _, s in _upload_steps(wf) if s.get("name") == "Upload claim artifacts"]
    assert len(steps) == 1
    step = steps[0]
    assert set(_hidden_paths(step)) == {
        ".candidate-claims.json", ".verified-claims.json", ".fetched-urls.json"}
    assert step["with"]["include-hidden-files"] is True
    assert step["with"]["if-no-files-found"] == "ignore"
    # Must survive a failed or timed-out model step, and must never be the
    # reason a review fails.
    assert str(step.get("if", "")).startswith("always()")
    assert step.get("continue-on-error") is True


def test_update_lane_trigger_leaves_new_review_to_the_command_gate():
    """A job-level `if:` is a substring match and can't see quoting. When the
    update lane's excluded `#new-review` there, a comment that only quoted
    that command ran neither lane: claude-new.yml's gate declined it as a
    quote, and this one never reached its own gate (#21909). The exclusion
    belongs to command-gate.py's `--exclude new-review`, which reads only
    live text."""
    wf = _WF_DIR / "claude-update.yml"
    gate = yaml.safe_load(wf.read_text())["jobs"]["gate"]
    assert "new-review" not in gate["if"], "the trigger must not screen /new-review by substring"
    runs = "\n".join(s.get("run") or "" for s in gate.get("steps") or [])
    assert "--command update-review --exclude new-review" in runs, "the command gate must still apply the exclusion"


_COMMAND_LANES = {
    "claude-update.yml": ("gate", "update-review"),
    "claude-new.yml": ("claude-new", "new-review"),
    "staging-deploy-command.yml": ("gate", "deploy-staging"),
}


def test_review_commands_are_slash_commands_not_mentions():
    """Review commands are `/command` at the start of a line; `@claude` is
    only ever the general assistant. A lane whose trigger still needs
    `@claude` would make every review request also ping the Claude GitHub
    App (the stray second 👀 on pulumi/docs#22200), and one that matched a
    hashtag would run the retired shape the redirect workflow answers."""
    for name, (job, command) in _COMMAND_LANES.items():
        data = yaml.safe_load((_WF_DIR / name).read_text())
        cond = data["jobs"][job]["if"]
        assert f"'/{command}'" in cond, f"{name}: trigger must match /{command}"
        assert "@claude" not in cond and f"#{command}" not in cond, f"{name}: trigger must not need a mention or hashtag"
        runs = "\n".join(s.get("run") or "" for s in data["jobs"][job].get("steps") or [])
        assert f"command-gate.py check" in runs and f"--command {command}" in runs, \
            f"{name}: the shared command gate must judge the body"


def test_retired_review_shapes_reach_only_the_redirect():
    """`@claude … #update-review` / `#new-review` run nothing. claude.yml
    screens them out so the chat lane doesn't reply to them, and
    review-command-redirect.yml answers them with the slash form."""
    chat = yaml.safe_load((_WF_DIR / "claude.yml").read_text())["jobs"]["claude"]
    for tag in ("#update-review", "#new-review"):
        assert f"!contains(github.event.comment.body, '{tag}')" in chat["if"]

    redirect = yaml.safe_load((_WF_DIR / "review-command-redirect.yml").read_text())
    job = next(iter(redirect["jobs"].values()))
    for tag in ("#update-review", "#new-review", "/update-review", "/new-review"):
        assert tag in job["if"]
    assert "claude[bot]" in job["if"], "the review's own cards must never be answered"
    runs = "\n".join(s.get("run") or "" for s in job["steps"])
    assert "command-gate.py legacy" in runs


_BOT_ALLOWLIST_RE = __import__("re").compile(r'"\$AUTHOR" == "([^"]+)"')
_ACCESS_CHECKERS = ("claude-new.yml", "claude-update.yml", "claude-code-review.yml", "claude-triage.yml")


def test_trusted_bot_allowlist_is_identical_in_every_access_check():
    """The collaborator-permission API says `none` for a GitHub App, so each
    lane that gates on write access carries a list of trusted bots. The four
    copies said "keep in sync" and claude-new.yml had none at all: every
    workprentice `#new-review` was silently dropped (#21936)."""
    lists = {}
    for name in _ACCESS_CHECKERS:
        text = (_WF_DIR / name).read_text()
        blocks = __import__("re").findall(
            r'if \[\[ "\$AUTHOR" == "github-copilot\[bot\]".*?\]\]; then', text, __import__("re").S)
        assert len(blocks) == 1, f"{name}: expected one trusted-bot block, found {len(blocks)}"
        lists[name] = frozenset(_BOT_ALLOWLIST_RE.findall(blocks[0]))
    reference = lists["claude-update.yml"]
    assert "workprentice[bot]" in reference and "app/workprentice" in reference
    for name, bots in lists.items():
        assert bots == reference, f"{name} trusts {sorted(bots)}, claude-update.yml trusts {sorted(reference)}"



def test_update_worker_runs_only_after_the_gate_clears_access_and_fork():
    """The update worker opens secrets and runs the PR's code, so the gate
    job decides who may reach it. Dropping either condition from the
    worker's `if:` would let a non-writer's comment, or a fork's code, run
    next to the repo's secrets."""
    jobs = yaml.safe_load((_WF_DIR / "claude-update.yml").read_text())["jobs"]
    condition = jobs["claude-update"]["if"]
    for output in ("fire", "has_write_access", "same_repo"):
        assert f"needs.gate.outputs.{output} == 'true'" in condition, f"worker must require gate output {output}"
    outputs = jobs["gate"]["outputs"]
    assert outputs["has_write_access"] == "${{ steps.check-access.outputs.has_write_access }}"
    assert outputs["author"] == "${{ steps.check-access.outputs.author }}"
    assert outputs["same_repo"] == "${{ steps.fork.outputs.allowed }}"
    worker_runs = "\n".join(str(s.get("run", "")) for s in jobs["claude-update"]["steps"])
    assert "/collaborators/" not in worker_runs, "the permission lookup belongs in the gate job"

def _step_index(steps, **match):
    for i, step in enumerate(steps):
        if all(str(step.get(k, "")).startswith(v) for k, v in match.items()):
            return i
    raise AssertionError(f"no step matching {match}")


def _uses(step, prefix):
    return str(step.get("uses", "")).startswith(prefix)


def _allowed_tools(step):
    args = step["with"]["claude_args"]
    return next(line for line in args.splitlines() if line.strip().startswith("--allowed-tools"))


_PUSH_SPLITS = [
    ("claude-update.yml", "claude-update", "push-fixes"),
]


@pytest.mark.parametrize("wf,model_job,push_job", _PUSH_SPLITS, ids=lambda v: v)
def test_the_model_runs_without_the_bot_token(wf, model_job, push_job):
    """The model runs on the job's token, with read-only contents, and can't
    push or call the API directly. The bot token is opened only in a job that
    runs no model, and only after the model's commits pass the path check."""
    text = (_WF_DIR / wf).read_text()
    jobs = yaml.safe_load(text)["jobs"]
    model, push = jobs[model_job], jobs[push_job]

    assert model["permissions"]["contents"] == "read"
    actions = [st for st in model["steps"] if _uses(st, "anthropics/claude-code-action@")]
    assert actions
    for st in actions:
        assert st["with"]["github_token"] == "${{ github.token }}"
        tools = _allowed_tools(st)
        assert "Bash(gh api" not in tools and "Bash(git push" not in tools
    last_model = max(i for i, st in enumerate(model["steps"]) if _uses(st, "anthropics/claude-code-action@"))
    for st in model["steps"][:last_model]:
        assert not _uses(st, "pulumi/esc-action@"), f"{wf}:{model_job} opens ESC before the model runs"
    for st in model["steps"]:
        assert "token" not in (st.get("with") or {}) or not _uses(st, "actions/checkout@"), \
            f"{wf}:{model_job} checkout {st.get('name')!r} must use the job token"
    assert "PULUMI_BOT_TOKEN" not in yaml.safe_dump(model)

    needs = push["needs"]
    assert model_job in ([needs] if isinstance(needs, str) else needs)
    assert "needs.%s.outputs.has_bundle == 'true'" % model_job in push["if"]
    assert not any(_uses(st, "anthropics/claude-code-action@") for st in push["steps"])
    assert model["outputs"]["has_bundle"] == "${{ steps.package.outputs.has_bundle }}"
    env = yaml.safe_load(text)["env"]
    assert (env["ALLOW"], env["DENY"]) == ("^(content|data|static)/", "^static/programs/")
    push_step = push["steps"][_step_index(push["steps"], id="push")]
    assert "tools/scripts/push-model-commits.sh" in push_step["run"]
    assert "PULUMI_BOT_TOKEN }}" in push_step["env"]["BOT_TOKEN"]
    holders = [(name, st.get("id")) for name, job in jobs.items() for st in job.get("steps", [])
               if "PULUMI_BOT_TOKEN" in yaml.safe_dump(st)]
    assert holders == [(push_job, "push")], f"only the push step may read the bot token: {holders}"
    assert text.count("PULUMI_BOT_TOKEN }}") == 1
    checkouts = [st["with"] for st in push["steps"] if _uses(st, "actions/checkout@")]
    assert all(w["persist-credentials"] is False for w in checkouts)
    tools = [w for w in checkouts if w["path"] == "tools"]
    assert len(tools) == 1 and tools[0]["ref"] == "${{ github.event.repository.default_branch }}", \
        f"{wf}:{push_job} must take the push scripts from the default branch"


def test_update_model_job_holds_no_oidc_and_publish_runs_no_model():
    """The update lane's model job can't ask for an OIDC token, so it opens
    neither ESC nor AWS. The publish job does that on its own runner, with
    no model, scripts from the default branch, and the PR head as files in
    `pr/`."""
    wf = yaml.safe_load((_WF_DIR / "claude-update.yml").read_text())
    jobs = wf["jobs"]
    model, publish, push = jobs["claude-update"], jobs["publish"], jobs["push-fixes"]

    assert "id-token" not in model["permissions"]
    assert "environment" not in model
    for st in model["steps"]:
        for action in ("pulumi/esc-action@", "aws-actions/configure-aws-credentials@", "pulumi/actions@"):
            assert not _uses(st, action), f"the model job must not run {action}"
    assert "aws s3" not in yaml.safe_dump(model)

    assert "claude-update" in publish["needs"]
    assert publish["if"].lstrip().startswith("always()")
    assert publish["permissions"]["id-token"] == "write"
    assert publish["permissions"]["contents"] == "read"
    assert not any(_uses(st, "anthropics/claude-code-action@") for st in publish["steps"])
    assert "ANTHROPIC_API_KEY" not in yaml.safe_dump(publish)
    assert "PULUMI_BOT_TOKEN" not in yaml.safe_dump(publish)

    checkouts = [st["with"] for st in publish["steps"] if _uses(st, "actions/checkout@")]
    assert all(w["persist-credentials"] is False for w in checkouts)
    by_path = {w["path"]: w for w in checkouts}
    assert set(by_path) == {"pr", ".review-tools"}
    assert by_path[".review-tools"]["ref"] == "${{ github.event.repository.default_branch }}"
    assert by_path["pr"]["ref"] == "${{ steps.pr.outputs.sha }}"
    names = [st.get("name", "") for st in publish["steps"]]
    drop = names.index("Drop links from the PR checkout")
    assert drop == names.index("Checkout the PR head (files to read)") + 1
    assert "-type l" in publish["steps"][drop]["run"]
    assert "-delete" in publish["steps"][drop]["run"]
    assert "continue-on-error" not in publish["steps"][drop]
    assert publish["steps"][drop]["if"] == publish["steps"][drop - 1]["if"]

    # Every script the publish job runs comes from .review-tools; none from
    # the PR head's tree or the workspace root.
    script = re.compile(r"(?:python3|bash)\s+(\S+\.(?:py|sh))")
    for st in publish["steps"]:
        for path in script.findall(st.get("run", "")):
            assert path.startswith(('"$T"/', '"$S/', '"$GITHUB_WORKSPACE/.review-tools')) or path == '"$ACK"', \
                f"publish step {st.get('name')!r} runs {path}"
    assert any("apply-update.py" in st.get("run", "") for st in publish["steps"])

    # Python keeps the current directory off its import path, so a
    # `python3 -c` in a script run from `pr/` can't import from the PR.
    assert wf["env"]["PYTHONSAFEPATH"] == "1"
    resolve = publish["steps"][_step_index(publish["steps"], id="pr")]
    assert "PYTHONSAFEPATH" in resolve["run"] and "sys.version_info < (3, 11)" in resolve["run"]

    # The model job's outputs are untrusted: no script has one pasted in,
    # and the PR number, head and card ids don't come from them at all.
    for st in publish["steps"]:
        assert "needs.claude-update.outputs." not in st.get("run", ""), \
            f"publish step {st.get('name')!r} pastes a model-job output into its script"
        # An action input may compare one to a literal, never take its value.
        inputs = yaml.safe_dump(st.get("with") or {})
        assert not re.search(r"needs\.claude-update\.outputs\.\w+\b(?! == ')", inputs), \
            f"publish step {st.get('name')!r} passes a model-job output to an action"
    for name in ("pr_number", "head_sha", "author_cid", "brief_cid", "surface", "is_pr"):
        assert name not in model["outputs"]
    assert "needs.claude-update" not in resolve["env"]["PR"]
    assert "isCrossRepository" in resolve["run"] or "head.repo.full_name" in resolve["run"]
    for gate_output in ("fire", "has_write_access", "same_repo"):
        assert f"needs.gate.outputs.{gate_output} == 'true'" in publish["if"]

    # The publish comes before the push, whose follow-up refresh would
    # otherwise race this run's cards.
    assert "publish" in push["needs"]


def test_update_lane_review_events_only_relay():
    """GitHub runs review events from the PR branch's copy of the workflow,
    so the only job that takes them holds no credentials and hands the
    request to a run on the default branch."""
    text = (_WF_DIR / "claude-update.yml").read_text()
    jobs = yaml.safe_load(text)["jobs"]
    review_events = ("pull_request_review", "pull_request_review_comment")

    for name, job in jobs.items():
        takes_review_events = any(f"github.event_name == '{ev}'" in job.get("if", "") for ev in review_events)
        assert takes_review_events == (name == "relay"), name
    assert "github.event.review." not in text.split("\n  gate:\n", 1)[1]

    relay = jobs["relay"]
    assert relay["permissions"] == {"contents": "read", "actions": "write"}
    assert "environment" not in relay and "needs" not in relay
    assert "secrets." not in yaml.safe_dump(relay)
    assert relay["if"].lstrip().startswith("github.event.pull_request.head.repo.full_name == github.repository")
    for st in relay["steps"]:
        if "uses" in st:
            assert _uses(st, "actions/checkout@")
            assert st["with"]["ref"] == "${{ github.event.repository.default_branch }}"
            assert st["with"]["persist-credentials"] is False
    (dispatch,) = [st for st in relay["steps"] if "gh workflow run" in st.get("run", "")]
    assert dispatch["if"] == "steps.command-gate.outputs.fire == 'true'"
    assert dispatch["env"]["REF"] == "${{ github.event.repository.default_branch }}"
    assert '--ref "$REF"' in dispatch["run"]
    assert "${{" not in dispatch["run"]

    gate = jobs["gate"]
    (request,) = [st for st in gate["steps"] if st.get("id") == "request"]
    assert gate["steps"][0] is request
    assert "continue-on-error" not in request
    assert "${{" not in request["run"]
    (access,) = [st for st in gate["steps"] if st.get("id") == "check-access"]
    assert access["env"]["REQUEST_AUTHOR"] == "${{ steps.request.outputs.author }}"
    assert '[ -z "$REQUEST_AUTHOR" ]' in access["run"]

    assert '"$PR" =~ ^[0-9]+$' in request["run"]
    assert '"$REQUEST" =~ ^pulls/comments/[0-9]+$' in request["run"]
    assert '"$REQUEST" =~ ^pulls/$PR/reviews/[0-9]+$' in request["run"]
    assert '[ "${URL##*/}" = "$PR" ]' in request["run"]
    by_id = {st["id"]: st for st in gate["steps"] if "id" in st}
    assert by_id["command-gate"]["env"]["BODY"].startswith("${{ steps.request.outputs.body || ")
    assert '[ "$RELAYED" != "true" ]' in by_id["command-gate"]["run"]
    for key, output in (("BODY", "body"), ("AUTHOR", "author"), ("PR_AUTHOR", "pr_author")):
        assert by_id["shape"]["env"][key].startswith("${{ steps.request.outputs.%s || " % output)
    assert gate["outputs"]["request_body"] == "${{ steps.request.outputs.body }}"
    assert gate["outputs"]["request_pr_author"] == "${{ steps.request.outputs.pr_author }}"
    assert gate["outputs"]["ack_target"] == "${{ steps.request.outputs.ack_target }}"

    worker = {st["id"]: st for st in jobs["claude-update"]["steps"] if "id" in st}
    assert worker["quick"]["env"]["BODY"].startswith("${{ needs.gate.outputs.request_body || ")
    assert worker["quick"]["env"]["PR_AUTHOR"].startswith("${{ needs.gate.outputs.request_pr_author || ")
    assert worker["mention"]["env"]["REQUEST_BODY"] == "${{ needs.gate.outputs.request_body }}"
    assert 'BODY="$REQUEST_BODY"' in worker["mention"]["run"]

    # command-gate.py's `pending` knows a relayed run by this title.
    gate_src = (_WF_DIR.parent.parent / ".claude/commands/docs-review/scripts/command-gate.py").read_text()
    assert 'RELAYED_TITLE = "Relayed /update-review "' in gate_src
    assert "format('Relayed /update-review on #{0}'" in yaml.safe_load(text)["run-name"]
    review_wf = (_WF_DIR / "claude-code-review.yml").read_text()
    assert "--json event,status,createdAt,displayTitle" in review_wf


def test_update_lane_reads_only_declared_job_outputs():
    """An undeclared `needs.<job>.outputs.<name>` is an empty string, which
    turns the condition that reads it off without an error."""
    text = (_WF_DIR / "claude-update.yml").read_text()
    jobs = yaml.safe_load(text)["jobs"]
    for job, name in set(re.findall(r"needs\.([\w-]+)\.outputs\.(\w+)", text)):
        assert name in jobs[job].get("outputs", {}), f"{job} declares no output {name}"


def test_update_lane_artifact_names_match():
    """Every artifact one job of the update lane downloads is uploaded by
    another under the same name. A mismatch only shows at run time."""
    jobs = yaml.safe_load((_WF_DIR / "claude-update.yml").read_text())["jobs"]
    steps = [st for job in jobs.values() for st in job.get("steps", [])]
    uploaded = {st["with"]["name"] for st in steps if _uses(st, "actions/upload-artifact@")}
    downloaded = {st["with"]["name"] for st in steps if _uses(st, "actions/download-artifact@")}
    assert downloaded == {"update-review-commits", "update-review-adjudication"}
    assert downloaded <= uploaded


def test_chat_lane_runs_no_model():
    """`@claude` gets one fixed reply and nothing else: no checkout, no
    action, no secrets, no model, and nothing from the comment in the script."""
    text = (_WF_DIR / "claude.yml").read_text()
    data = yaml.safe_load(text)
    assert data["permissions"] == {}
    assert list(data["jobs"]) == ["claude"]
    job = data["jobs"]["claude"]
    assert job["permissions"] == {"issues": "write", "pull-requests": "write"}
    assert "environment" not in job
    assert not any("uses" in st for st in job["steps"])
    code = "\n".join(ln for ln in text.splitlines() if not ln.lstrip().startswith("#"))
    for needle in ("secrets.", "esc-action", "claude-code-action", "id-token"):
        assert needle not in code, f"claude.yml must not contain {needle!r}"
    for st in job["steps"]:
        assert "github.event." not in st.get("run", "")
    assert job["if"].count("user.type != 'Bot'") == 4


def _chat_if_lines():
    job = yaml.safe_load((_WF_DIR / "claude.yml").read_text())["jobs"]["claude"]
    return job, [ln for ln in job["if"].splitlines() if "github.event_name ==" in ln]


def test_chat_lane_skips_the_pulumi_bot_and_never_cancels_a_reply():
    job, _ = _chat_if_lines()
    assert "github.actor != 'pulumi-bot'" in job["if"]
    assert job["concurrency"]["cancel-in-progress"] is False


def test_chat_lane_review_events_stay_on_same_repo_prs():
    _, lines = _chat_if_lines()
    for event in ("pull_request_review_comment", "pull_request_review"):
        (line,) = [ln for ln in lines if f"github.event_name == '{event}'" in ln]
        assert "github.event.pull_request.head.repo.full_name == github.repository" in line


def test_chat_lane_leaves_review_commands_to_their_own_lanes():
    _, lines = _chat_if_lines()
    assert len(lines) == 4
    for line in lines:
        assert "'@claude'" in line
        for command in ("#update-review", "#new-review", "/update-review", "/new-review"):
            assert f"'{command}')" in line and "!contains(github.event." in line
            assert any(f"!contains({field}, '{command}')" in line
                       for field in ("github.event.comment.body", "github.event.review.body", "github.event.issue.body")), \
                f"{command} not excluded: {line.strip()[:70]}"


def test_push_job_pushes_whatever_the_model_packaged_and_refreshes_once():
    push = yaml.safe_load((_WF_DIR / "claude-update.yml").read_text())["jobs"]["push-fixes"]
    assert "!cancelled()" in push["if"]
    assert "needs.claude-update.outputs.has_bundle == 'true'" in push["if"]
    (refresh,) = [st for st in push["steps"] if "gh workflow run claude-update.yml" in str(st.get("run", ""))]
    assert refresh["if"] == "github.event.inputs.auto != 'true'"
    assert "-f auto=true" in refresh["run"]


def test_new_review_dispatcher_opens_no_secrets_and_refuses_forks():
    """claude-new.yml only clears the card and dispatches the review, so it
    needs no ESC and no OIDC token. It refuses fork heads before it clears
    anything, because the dispatched review runs the PR's code."""
    job = yaml.safe_load((_WF_DIR / "claude-new.yml").read_text())["jobs"]["claude-new"]
    assert "id-token" not in job["permissions"]
    steps = job["steps"]
    assert not any(str(s.get("uses", "")).startswith("pulumi/esc-action@") for s in steps)
    check = _step_index(steps, id="check-access")
    fork = _step_index(steps, id="fork")
    checkout = _step_index(steps, name="Checkout repository")
    assert check < fork < checkout
    assert steps[checkout]["with"]["ref"] == "${{ github.event.repository.default_branch }}"
    for name in ("Clear existing pinned review comments", "Dispatch claude-code-review.yml"):
        assert "steps.fork.outputs.allowed == 'true'" in steps[_step_index(steps, name=name)]["if"]


def test_review_job_never_runs_a_fork_head():
    """The review job checks out the PR head and runs its scripts with the
    API key and a write-scoped GITHUB_TOKEN in reach. A dispatch must pass
    head-gate's fork check."""
    jobs = yaml.safe_load((_WF_DIR / "claude-code-review.yml").read_text())["jobs"]
    review = jobs["claude-review"]
    assert "head-gate" in review["needs"]
    cond = " ".join(review["if"].split())
    assert ("(github.event_name == 'workflow_dispatch' && "
            "needs.head-gate.outputs.same_repo == 'true'))") in cond, "a dispatch must also pass head-gate"
    assert ("github.event.workflow_run.conclusion == 'success' && "
            "github.event.workflow_run.head_repository.full_name == github.repository &&") in cond
    assert jobs["head-gate"]["outputs"]["same_repo"] == "${{ steps.fork.outputs.same_repo }}"


_MODEL_JOBS = [
    ("content-review-article.yml", "review"),
    ("blog-review-index.yml", "review"),
    ("content-review-glowup-autofix.yml", "fix"),
    ("claude-code-review.yml", "claude-review"),
]


@pytest.mark.parametrize("wf,job", _MODEL_JOBS, ids=lambda v: v)
def test_model_jobs_hold_no_oidc_and_pass_github_token(wf, job):
    """These jobs run a review model. With no `github_token`, claude-code-action
    mints its own app token over OIDC, which needs `id-token: write`; that
    permission also lets anything in the job open ESC. Keep both out."""
    data = yaml.safe_load((_WF_DIR / wf).read_text())
    spec = data["jobs"][job]
    perms = spec.get("permissions", data.get("permissions")) or {}
    assert isinstance(perms, dict), f"{wf}:{job} needs explicit scoped permissions"
    assert perms.get("id-token") in (None, "none"), f"{wf}:{job} holds id-token"
    actions = [st for st in spec["steps"]
               if str(st.get("uses", "")).startswith("anthropics/claude-code-action@")]
    assert actions, f"{wf}:{job} runs no claude-code-action step"
    for st in actions:
        assert (st.get("with") or {}).get("github_token"), (
            f"{wf}:{job} step {st.get('name')!r} must pass github_token")


def _job_run_text(wf_name: str, job: str) -> str:
    data = yaml.safe_load((_WF_DIR / wf_name).read_text())
    return "\n".join(str(s.get("run", "")) for s in data["jobs"][job].get("steps") or [])


def test_redispatch_forwards_every_new_review_input():
    """Adversarial review of #21948: the redispatch forwarded force /
    mention_author / ack_target but not prior_high_water, so a #new-review
    superseded after `clear` re-ran with no card and restarted at F1."""
    data = yaml.safe_load((_WF_DIR / "claude-code-review.yml").read_text())
    trigger = data.get("on") or data.get(True)
    inputs = set((trigger["workflow_dispatch"].get("inputs") or {}))
    run = _job_run_text("claude-code-review.yml", "redispatch")
    # dispatcher_comment_id is deliberately dropped (the guard deleted it);
    # the rest are the re-run's own bookkeeping or its resolved head.
    carried = inputs - {"dispatcher_comment_id", "supersede_depth", "head_sha", "pr_number"}
    missing = sorted(i for i in carried if f"-f {i}=" not in run)
    assert not missing, f"redispatch drops {missing}"


def test_failure_notices_carry_the_prior_high_water():
    """An errored forced run's card is already gone; its notice keeps the
    mark, and both readers look for it."""
    text = (_WF_DIR / "claude-code-review.yml").read_text()
    assert text.count("<!-- REVIEW_HIGH_WATER $PRIOR_HW_IN -->") == 2
    assert text.count("PRIOR_HW_IN: ${{ github.event.inputs.prior_high_water }}") == 2
    assert "review_state.py high-water-marker" in text
    assert "review_state.py high-water-marker" in (_WF_DIR / "claude-new.yml").read_text()
    # Only failure notices: a card or triage prose can quote PR text, and a
    # quoted marker would inflate the next review's ids.
    for wf in ("claude-code-review.yml", "claude-new.yml"):
        reader = next(l for l in (_WF_DIR / wf).read_text().splitlines()
                      if "select(.user.login == \"github-actions[bot]\")" in l and ".body' 2>/dev/null" in l)
        assert 'startswith("<!-- CLAUDE_PROGRESS -->")' in reader, wf


def test_reconcile_re_evaluates_the_sentinel_after_it_repairs_a_card():
    """Adversarial review of #21948: the cron restamped cards and un-staled
    labels, but GITHUB_TOKEN writes fire no event, so G1 stayed red."""
    wf = _WF_DIR / "review-label-reconcile.yml"
    data = yaml.safe_load(wf.read_text())
    assert data["permissions"].get("actions") == "write"
    run = _job_run_text("review-label-reconcile.yml", "reconcile")
    assert "gh workflow run review-sentinel.yml" in run
    # After the loop-1 restamp and after the loop-3 label write.
    restamp_branch = run.split("review carried across", 1)[1].split("continue", 1)[0]
    assert 'sentinel "$pr"' in restamp_branch
    unstale = run.split("review:stale → $label", 1)[1].split("done", 1)[0]
    assert 'sentinel "$pr"' in unstale


def test_triage_re_evaluates_the_sentinel_when_it_moves_a_label_the_gate_reads():
    """The Sentinel decides oversized/trivial from the label alone, and a
    GITHUB_TOKEN label write fires no `labeled` event (#21936's G5 race)."""
    data = yaml.safe_load((_WF_DIR / "claude-triage.yml").read_text())
    job = next(iter(data["jobs"].values()))
    assert job["permissions"].get("actions") == "write"
    text = (_WF_DIR / "claude-triage.yml").read_text()
    apply_at = text.index('gh pr edit "$PR" --repo "$REPO" "${ARGS[@]}"')
    dispatch_at = text.index("gh workflow run review-sentinel.yml")
    assert dispatch_at > apply_at, "dispatch after the labels land"


def test_the_sentinel_job_keeps_its_default_name():
    """Blast-radius review of #21948: renaming the job made /pr-review's
    `_is_sentinel` (act.py, analyze.py) count it as an ordinary pending
    check, stalling every stamp preflight after a push, label or review."""
    data = yaml.safe_load((_WF_DIR / "review-sentinel.yml").read_text())
    assert "name" not in data["jobs"]["sentinel"]


def test_a_push_never_newly_flags_a_pr_as_oversized_by_file_count():
    """The paginated count made the 150-file axis reachable; on a push that
    would flip open PRs reviewed and approved under the normal gates."""
    text = (_WF_DIR / "claude-triage.yml").read_text()
    gate = text.index('"$OVERSIZED" == "true" && "$EVENT_ACTION" == "synchronize"')
    assert ".oversized_by_lines // false" in text[gate:gate + 300]
    assert gate < text.index('TARGET["review:oversized"]=1')


def test_pr_file_listings_page_by_100_and_keep_renamed_paths():
    helper = (_WF_DIR.parent.parent / ".claude/commands/docs-review/scripts/with-pr-files.sh").read_text()
    assert "pulls/$PR/files?per_page=100" in helper
    update = (_WF_DIR / "claude-update.yml").read_text()
    assert "pulls/$PR/files?per_page=100" in update and "previous_filename" in update


def test_restamp_step_tolerates_a_base_without_the_script():
    run = _job_run_text("claude-code-review.yml", "mark-stale")
    assert "[ ! -f scripts/review-v3/restamp-base-merge.py ]" in run
    assert "|| RESULT=" in run
