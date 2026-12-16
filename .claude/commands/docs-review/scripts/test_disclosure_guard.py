#!/usr/bin/env python3
"""Tests for disclosure-guard.py and for the wiring that makes it and
references/public-disclosure.md reach every review lane.

The fake credentials below are assembled at runtime so that no token-shaped
literal sits in this file for a secret scanner to trip on.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
GUARD = HERE / "disclosure-guard.py"
SKILL = HERE.parent

_spec = importlib.util.spec_from_file_location("disclosure_guard", GUARD)
guard = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guard)

A36 = "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"

CREDENTIALS = [
    "ghp_" + A36,
    "ghs_" + A36,
    "github_pat_" + A36,
    "sk-ant-" + A36,
    "AKIA" + "ABCDEFGHIJKLMNOP",
    "ASIA" + "ABCDEFGHIJKLMNOP",
    "pul-" + "0123456789abcdef" * 2 + "01234567",
    "xoxb-" + "1234567890-abcdefghij",
    "eyJ" + "hbGciOiJIUzI1NiJ9" + "." + "eyJzdWIiOiIxMjM0NTY3ODkwIn0" + "." + "SflKxwRJSMeKKF2QT4fw",
    "https://hooks.slack.com/services/" + "T000/B000/abcdefgh",
    "https://deploy:" + "hunter2" + "@build.example.com/repo.git",
    "postgres://app:" + "hunter2" + "@db.example.com:5432/prod",
    "sk_" + "live_" + A36,
    "rk_" + "test_" + A36,
    "AIza" + "SyA1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q",
    "glpat-" + A36[:20],
    "npm_" + A36,
    "Bearer " + A36,
]

INTERNAL_LINKS = [
    "https://linear.app/acme/issue/SEC-123/some-title",
    "linear.app/acme/issue/SEC-123",
    "https://www.notion.so/acme/Launch-plan-0123456789abcdef",
    "https://acme.slack.com/archives/C0123456/p1700000000000100",
    "https://files.slack.com/files-pri/T000-F000/capture.png",
    "https://docs.google.com/document/d/1AbCdEf/edit",
    "https://docs.google.com/open?id=1AbCdEf",
    "https://sites.google.com/pulumi.com/handbook/home",
    "HTTPS://LINEAR.APP/acme/issue/SEC-123",
    "https://Acme.Slack.com/archives/C0123456",
    "https://drive.google.com/file/d/1AbCdEf/view",
    "https://metabase.corp.pulumi.com/question/42",
    "wiki.corp.pulumi.com",
]

PRIVATE_SOURCE = [
    "cmd/service/services/environments/oidc.go",
    "cmd/service/model/webhooks.go:40-52",
    "pulumi-service/cmd/service/services/queue/webhooks/handling.go",
    "cmd/service/services/environments/providers/aws-login/",
    "https://github.com/pulumi/pulumi-service/blob/master/cmd/service/model/webhooks.go#L12",
    "github.com/pulumi/pulumi-service/tree/master/cmd/service",
    "https://github.com/pulumi/pulumi-service/commit/e45d07f8a1b2c3d4",
    "https://github.com/pulumi/pulumi-service/raw/master/cmd/service/model/webhooks.go",
    "https://github.com/pulumi/pulumi-service/blame/master/cmd/service/model/webhooks.go",
    "https://www.github.com/pulumi/pulumi-service/blob/master/README.md",
    "https://raw.githubusercontent.com/pulumi/pulumi-service/master/README.md",
    "https://api.github.com/repos/pulumi/pulumi-service/contents/README.md",
    "cmd/service/model/webhooks.go:40",
    "pulumi/pulumi-service/cmd/service/model/webhooks.go",
]

PREFIXED_PRIVATE_SOURCE = [
    ("a/", "cmd/service/model/webhooks.go"),
    ("./", "cmd/service/model/webhooks.go"),
    ("/repo/", "cmd/service/model/webhooks.go"),
    ("~/src/", "pulumi-service/cmd/service/model/webhooks.go"),
]

SAFE = [
    "https://github.com/pulumi/docs/pull/23389",
    "https://www.pulumi.com/docs/iac/concepts/stacks/",
    "https://api.slack.com/messaging/webhooks",
    "https://slack.com/help/articles/115005265063",
    "https://support.google.com/docs/answer/183965",
    "https://www.notion.com/product",
    "https://acme.notion.site/Roadmap-0123",
    "https://docs.google.com/forms/d/e/1AbCdEf/viewform",
    "Authorization: Bearer $PULUMI_ACCESS_TOKEN",
    "the Bearer token",
    "https://linear.app",
    "git@github.com:pulumi/docs.git",
    "http://localhost:8080/path@v2",
    "e45d07f8a1b2c3d4e5f60718293a4b5c6d7e8f90",
    "123e4567-e89b-12d3-a456-426614174000",
    "arn:aws:iam::123456789012:role/ContinuousDelivery",
    "ip-10-0-0-12.ec2.internal",
    "the disk-encryption-at-rest-configuration setting",
    "<!-- CLAUDE_REVIEW_HEAD e45d07f8a1b2c3d4e5f60718293a4b5c6d7e8f90 -->",
    "pulumi/pulumi-service#52151",
    "https://github.com/pulumi/pulumi-service/pull/52151",
    "pkg/cmd/esc/cli/setup_aws.go",
    "sdk/go/my-cmd/service/main.go",
    "https://github.com/pulumi/pulumi/blob/master/pkg/cmd/pulumi/main.go",
    "the pulumi-service repository",
]


@pytest.mark.parametrize("value", CREDENTIALS)
def test_credentials_are_removed(value):
    out, hits = guard.scan(f"Evidence: the step echoes {value} to the log.")
    assert value not in out
    assert hits[guard.CREDENTIAL] == 1
    assert out == "Evidence: the step echoes [REDACTED] to the log."


def test_private_key_block_is_removed_whole():
    block = ("-----BEGIN " + "RSA PRIVATE KEY-----\nMIIEow\nIBAAKC\n-----END "
             + "RSA PRIVATE KEY-----")
    out, hits = guard.scan(f"before\n{block}\nafter")
    assert out == "before\n[REDACTED]\nafter"
    assert hits[guard.CREDENTIAL] == 1


def test_a_quoted_key_header_costs_only_the_header():
    """A finding that names a PEM header has no key under it. Everything after
    it, the machine-read markers included, has to survive."""
    header = "-----BEGIN " + "OPENSSH PRIVATE KEY-----"
    tail = ('\n\n<!-- REVIEW_STATE {"findings":{},"high_water":1,"schema":1} -->\n'
            "<!-- CLAUDE_REVIEW_FOOTER -->\n")
    out, hits = guard.scan(f"- **F1** `key.pem` L1 starts with `{header}`.{tail}")
    assert out == f"- **F1** `key.pem` L1 starts with `[REDACTED]`.{tail}"
    assert hits[guard.CREDENTIAL] == 1


def test_an_unterminated_key_loses_its_base64_lines_and_nothing_else():
    header = "-----BEGIN " + "PRIVATE KEY-----"
    body = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASC\nBKcwggSjAgEAAoIBAQC7VJTUt9Us8cKj"
    out, _ = guard.scan(f"{header}\n{body}\n\nNext paragraph.\n<!-- CLAUDE_REVIEW_FOOTER -->")
    assert out == "[REDACTED]\n\nNext paragraph.\n<!-- CLAUDE_REVIEW_FOOTER -->"


def test_a_pgp_key_block_is_removed_whole():
    block = ("-----BEGIN " + "PGP PRIVATE KEY BLOCK-----\n\nlQOYBGabcdefghijklmnop\n=AbCd\n-----END "
             + "PGP PRIVATE KEY BLOCK-----")
    out, _ = guard.scan(f"before\n{block}\nafter")
    assert out == "before\n[REDACTED]\nafter"


def test_two_key_headers_keep_the_text_between_them():
    begin = "-----BEGIN " + "PRIVATE KEY-----"
    end = "-----END " + "PRIVATE KEY-----"
    out, _ = guard.scan(f"`{begin}` opens the file.\n\nKeep this.\n\n`{end}` closes it.")
    assert "Keep this." in out


def test_a_key_in_a_json_string_is_removed():
    key = ("-----BEGIN " + "PRIVATE KEY-----\\nMIIEvQIBADANBgkqhkiG9w0BAQEFAASC\\n-----END "
           + "PRIVATE KEY-----")
    out, _ = guard.scan('{"private_key": "' + key + '\\n", "x": 1}')
    assert out == '{"private_key": "[REDACTED]\\n", "x": 1}'


def test_a_credential_after_an_underscore_is_still_removed():
    out, hits = guard.scan("TOKEN_" + CREDENTIALS[0] + "_suffix")
    assert out == "TOKEN_[REDACTED]_suffix" and hits[guard.CREDENTIAL] == 1


@pytest.mark.parametrize("run", ["a" * 60000, "a." * 30000, "a-" * 30000, "a1.b2-" * 10000])
def test_a_long_unbroken_run_scans_quickly(run):
    import time
    start = time.monotonic()
    out, hits = guard.scan(run)
    assert out == run and not hits
    assert time.monotonic() - start < 2


def test_bytes_that_are_not_utf8_pass_through(tmp_path):
    f = tmp_path / "card.md"
    f.write_bytes(b"caf\xe9 " + INTERNAL_LINKS[0].encode() + b"\n")
    r = subprocess.run([sys.executable, str(GUARD), "--in-place", str(f)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert f.read_bytes() == b"caf\xe9 [internal link removed]\n"


@pytest.mark.parametrize("value", INTERNAL_LINKS)
def test_internal_links_are_removed(value):
    out, hits = guard.scan(f"See {value} for the plan.")
    assert out == "See [internal link removed] for the plan."
    assert hits[guard.INTERNAL_LINK] == 1


@pytest.mark.parametrize("value", PRIVATE_SOURCE)
def test_private_source_paths_are_removed(value):
    out, hits = guard.scan(f"Checked against {value}, which holds.")
    assert out == "Checked against [private source path removed], which holds."
    assert hits[guard.PRIVATE_SOURCE] == 1


@pytest.mark.parametrize("prefix,path", PREFIXED_PRIVATE_SOURCE)
def test_a_private_path_after_a_directory_prefix_is_removed(prefix, path):
    out, hits = guard.scan(f"See {prefix}{path} here.")
    assert out == f"See {prefix}[private source path removed] here."
    assert hits[guard.PRIVATE_SOURCE] == 1


def test_an_accept_note_keeps_its_reasoning_and_json():
    note = ("Verified in pulumi-service master: cmd/service/services/queue/webhooks/handling.go "
            "matches update_succeeded for a state push.")
    state = json.dumps({"findings": {"F1": {"note": note}}, "schema": 1})
    out, hits = guard.scan(f"<!-- REVIEW_STATE {state} -->")
    parsed = json.loads(out[len("<!-- REVIEW_STATE "):-len(" -->")])
    assert parsed["findings"]["F1"]["note"] == (
        "Verified in pulumi-service master: [private source path removed] "
        "matches update_succeeded for a state push.")
    assert hits[guard.PRIVATE_SOURCE] == 1


@pytest.mark.parametrize("value", SAFE)
def test_public_text_is_left_alone(value):
    text = f"- **F1** `{value}` and ({value}) stay."
    out, hits = guard.scan(text)
    assert out == text
    assert not hits


def test_markdown_html_and_json_keep_their_structure():
    link = INTERNAL_LINKS[0]
    md, _ = guard.scan(f"[the ticket]({link}) and `{link}`.")
    assert md == "[the ticket]([internal link removed]) and `[internal link removed]`."
    html, _ = guard.scan(f'<a href="{link}">ticket</a>')
    assert html == '<a href="[internal link removed]">ticket</a>'
    state = json.dumps({"findings": {"F1": {"note": f"see {link}"}}, "schema": 1})
    out, _ = guard.scan(f"<!-- REVIEW_STATE {state} -->")
    parsed = json.loads(out[len("<!-- REVIEW_STATE "):-len(" -->")])
    assert parsed["findings"]["F1"]["note"] == "see [internal link removed]"


def test_scan_is_idempotent():
    text = "\n".join(CREDENTIALS + INTERNAL_LINKS + PRIVATE_SOURCE)
    once, _ = guard.scan(text)
    twice, hits = guard.scan(once)
    assert twice == once
    assert not hits


def _cli(*argv, stdin=None):
    return subprocess.run([sys.executable, str(GUARD), *argv], input=stdin,
                          capture_output=True, text=True)


def test_in_place_rewrites_and_warns_without_the_value(tmp_path):
    secret = CREDENTIALS[0]
    f = tmp_path / "card.md"
    f.write_text(f"token {secret}\nlink {INTERNAL_LINKS[0]}\n")
    r = _cli("--in-place", str(f))
    assert r.returncode == 0
    assert f.read_text() == "token [REDACTED]\nlink [internal link removed]\n"
    assert "::warning::" in r.stderr
    assert "1 credential" in r.stderr and "1 internal-link" in r.stderr
    assert secret not in r.stderr and "linear.app" not in r.stderr
    assert r.stdout == ""


def test_clean_file_is_untouched_and_silent(tmp_path):
    f = tmp_path / "card.md"
    f.write_text("nothing to see\n")
    before = f.stat().st_mtime_ns
    r = _cli("--in-place", str(f))
    assert r.returncode == 0 and r.stderr == ""
    assert f.stat().st_mtime_ns == before


def test_check_mode_reports_without_writing(tmp_path):
    f = tmp_path / "card.md"
    original = f"link {INTERNAL_LINKS[0]}\n"
    f.write_text(original)
    r = _cli("--check", str(f))
    assert r.returncode == 3
    assert f.read_text() == original


def test_files_need_a_mode(tmp_path):
    f = tmp_path / "card.md"
    f.write_text("x\n")
    assert _cli(str(f)).returncode == 2


def test_stdin_filter():
    r = _cli(stdin=f"a {INTERNAL_LINKS[0]} b")
    assert r.returncode == 0
    assert r.stdout == "a [internal link removed] b"


# ---- wiring -------------------------------------------------------------------

RULE = "docs-review:references:public-disclosure"


@pytest.mark.parametrize("rel", [
    "ci.md",
    "references/update.md",
    "references/infra.md",
    "references/output-format.md",
    "references/fact-check.md",
])
def test_every_lane_prompt_points_at_the_disclosure_rules(rel):
    assert RULE in (SKILL / rel).read_text(), (
        f"{rel} no longer cites {RULE}; a lane that loads it would publish "
        "without the public-disclosure rules"
    )


def test_agents_and_review_md_carry_the_public_repo_rule():
    for name in ("AGENTS.md", "REVIEW.md"):
        text = (REPO / name).read_text()
        assert "references/public-disclosure.md" in text, name


def test_pinned_comment_guards_both_upsert_paths():
    src = (HERE / "pinned-comment.sh").read_text()
    for fn in ("cmd_upsert_role() {", "cmd_upsert() {"):
        body = src.split("\n" + fn, 1)[1].split("\n}\n", 1)[0]
        assert 'guard_disclosure "$body_file"\n    body_file=$GUARDED_BODY' in body, fn


def _run_steps(workflow: str):
    data = yaml.safe_load((REPO / ".github/workflows" / workflow).read_text())
    for job in data["jobs"].values():
        for step in job.get("steps") or []:
            if isinstance(step.get("run"), str):
                yield step["run"]


@pytest.mark.parametrize("workflow", ["claude-code-review.yml", "claude-update.yml"])
def test_evidence_page_is_guarded_before_upload(workflow):
    """The evidence page is public HTML on S3 and never passes through
    pinned-comment.sh, so each workflow has to guard it before `aws s3 cp`."""
    uploads = [r for r in _run_steps(workflow)
               if "aws s3 cp .review-evidence.html" in r]
    assert uploads, f"{workflow}: no evidence-page upload step found"
    for run in uploads:
        g = run.find("disclosure-guard.py --in-place .review-evidence.html")
        assert g != -1, f"{workflow}: evidence page uploaded unguarded"
        assert g < run.find("aws s3 cp .review-evidence.html")


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
