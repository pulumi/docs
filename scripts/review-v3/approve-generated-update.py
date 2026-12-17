#!/usr/bin/env python3
"""Decide whether a pulumi-bot generated update gets its automatic approval.

Run by auto-approve-for-auto-merge.yml from the default branch, for the PR
and head commit its event names. Asks `sentinel.generated_update_check`
about the PR: the same answer the Sentinel uses to decide the PR needs no
review. Reads PR state through the GitHub API only; nothing from the PR's
branch is checked out or run.

Writes to $GITHUB_OUTPUT:
  approve=true      the PR is a generated update at that commit
  dismiss=true      it isn't, and an earlier automatic approval is still on it

It approves and dismisses nothing itself: the workflow's second job does
that, with the only token that can.
"""

from __future__ import annotations

import argparse
import json
import re
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import routing  # noqa: E402
import sentinel  # noqa: E402

APPROVER_LOGIN = "github-actions[bot]"


def standing_approvals(reviews: list[dict]) -> list[int]:
    """Ids of the automatic approvals still counting on the PR."""
    latest: dict[str, dict] = {}
    for r in reviews:
        login = (r.get("user") or {}).get("login") or ""
        if r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[login] = r
    mine = latest.get(APPROVER_LOGIN)
    return [mine["id"]] if mine and mine.get("state") == "APPROVED" else []


def decide(gh: sentinel.Gh, config: routing.Config, pr: dict, reviews: list[dict]) -> tuple[dict, str]:
    """The outputs for one PR, and a line for the job summary."""
    lane, holds = sentinel.generated_update_check(gh, config, pr)
    number = pr["number"]
    if lane and not holds:
        return {"approve": "true"}, (
            f"#{number} is a generated update on `{lane['branch']}`: approving "
            f"`{pr['head']['sha'][:12]}`."
        )
    why = "; ".join(holds) if lane else "it isn't on a generated-update branch with the label"
    if standing_approvals(reviews):
        return {"dismiss": "true"}, (
            f"#{number} is not a generated update ({why}): dismissing the earlier automatic approval."
        )
    return {}, f"#{number} is not a generated update ({why}): left for a reviewer."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", type=int, required=True)
    parser.add_argument("--head-sha", required=True)
    args = parser.parse_args()

    config = routing.load_config(str(routing.DEFAULT_CONFIG_PATH))
    gh = sentinel.Gh(args.repo, args.pr)
    pr = gh.get_pr()
    if (pr.get("head") or {}).get("sha") != args.head_sha or pr.get("state") != "open":
        outputs, line = {}, f"#{args.pr} is closed or has moved to another commit: its own event handles it."
    else:
        reviews = json.loads(gh._run(["api", "--paginate", f"repos/{args.repo}/pulls/{args.pr}/reviews"]))
        outputs, line = decide(gh, config, pr, reviews)

    # The holds already quote PR text through routing.plain. Keep the whole
    # line printable and single, so nothing in it can start a workflow
    # command in the job log.
    line = " ".join(re.sub(r"[^\x20-\x7e]", "?", line).split())
    print(line)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(line + "\n")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            for key, value in outputs.items():
                f.write(f"{key}={value}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
