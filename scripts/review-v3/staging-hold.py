#!/usr/bin/env python3
"""The `staging:hold` label: keep pulumi-test.io on one PR's branch.

Someone testing a deploy change on staging adds `staging:hold` to their PR.
While any open PR carries the label:

- master pushes skip the testing deploy (testing-build-and-deploy.yml's
  `hold` job runs `check --event push`),
- staging deploys of any other PR are refused (staging-deploy.sh runs
  `check --head-ref`), so `/deploy-staging` and the auto lane can't overwrite
  the held deploy,
- #docs-ops gets a reminder once a day (staging-hold.yml runs `remind`).

Removing the label, or merging or closing the PR, releases the hold, and
staging-hold.yml redeploys master so testing catches up.

This replaces disabling testing-build-and-deploy.yml. Dispatching a run right
after re-enabling the workflow creates a run with no jobs that nobody can
cancel (GitHub Support ticket 5086521).

Subcommands:
  list [--exclude N] [--numbers]
                           JSON list of holds, or "#N #M" with --numbers.
                           Exits 1 when the holds can't be read.
  check --head-ref REF     Exit 3 and print why when a hold belongs to a
                           different branch; exit 0 when deploying REF is fine.
  check --event push       Exit 3 when any hold exists (a master push).
  remind                   Print the Slack reminder, or nothing when no hold.

Every read fails open: if the API can't be read, the deploy goes ahead with a
warning, because blocking every deploy on an API error is worse than one
deploy landing on a held stack.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

LABEL = "staging:hold"
HELD = 3


@dataclass
class Hold:
    number: int
    title: str
    url: str
    head_ref: str
    held_by: str
    held_since: str


def _gh_api(path: str, paginate: bool = False) -> object:
    cmd = ["gh", "api", path] + (["--paginate", "--slurp"] if paginate else [])
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"gh api {path}: {(p.stderr or p.stdout).strip()[:300]}")
    data = json.loads(p.stdout or "null")
    if paginate:
        return [item for page in data or [] for item in page]
    return data


def held_by(events: list[dict]) -> tuple[str, str]:
    """Who added the label last, and when."""
    for event in reversed(events):
        if event.get("event") == "labeled" and (event.get("label") or {}).get("name") == LABEL:
            return (event.get("actor") or {}).get("login", ""), event.get("created_at", "")
    return "", ""


def list_holds(repo: str, api=_gh_api) -> list[Hold]:
    issues = api(f"repos/{repo}/issues?state=open&labels={LABEL}&per_page=100")
    holds = []
    for issue in issues or []:
        if "pull_request" not in issue:
            continue
        number = issue["number"]
        pr = api(f"repos/{repo}/pulls/{number}")
        events = api(f"repos/{repo}/issues/{number}/events?per_page=100", paginate=True)
        who, since = held_by(events or [])
        holds.append(Hold(
            number=number,
            title=issue.get("title", ""),
            url=issue.get("html_url", ""),
            head_ref=(pr.get("head") or {}).get("ref", ""),
            held_by=who,
            held_since=since,
        ))
    return sorted(holds, key=lambda h: h.number)


def blocking(holds: list[Hold], head_ref: str | None) -> list[Hold]:
    """The holds that stop a deploy of head_ref (None means a master push)."""
    if head_ref is None:
        return holds
    return [h for h in holds if h.head_ref != head_ref]


def _who(hold: Hold) -> str:
    return f" by @{hold.held_by}" if hold.held_by else ""


def refusal(holds: list[Hold]) -> str:
    named = ", ".join(f"#{h.number}{_who(h)}" for h in holds)
    return (f"staging is held by {named} ({holds[0].url}). Deploy again after the "
            f"`{LABEL}` label comes off or the PR merges or closes.")


def age(since: str, now: datetime) -> str:
    if not since:
        return "for an unknown time"
    started = datetime.fromisoformat(since.replace("Z", "+00:00"))
    hours = int((now - started).total_seconds() // 3600)
    if hours < 24:
        return f"for {hours}h"
    days, rest = divmod(hours, 24)
    return f"for {days}d {rest}h"


def slack_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "¦")


def reminder(holds: list[Hold], now: datetime) -> str:
    if not holds:
        return ""
    lines = [f":construction: pulumi-test.io is held with `{LABEL}`, so master pushes "
             "aren't deploying to testing and other PRs can't deploy to staging."]
    for h in holds:
        held = f"held{_who(h)} {age(h.held_since, now)}"
        lines.append(f"• <{h.url}|#{h.number} {slack_escape(h.title)}> ({held})")
    lines.append(f"When you're done testing, remove the `{LABEL}` label. "
                 "That redeploys master to testing.")
    return "\n".join(lines)


def _self_test() -> int:
    failures = 0

    def check(name: str, cond: bool) -> None:
        nonlocal failures
        if not cond:
            failures += 1
            print(f"FAIL {name}")

    a = Hold(1, "A", "https://x/1", "me/a", "chris", "2026-12-01T07:00:00Z")
    check("push blocked", blocking([a], None) == [a])
    check("own branch allowed", blocking([a], "me/a") == [])
    check("other branch blocked", blocking([a], "you/b") == [a])
    check("no holds, no reminder", reminder([], datetime.now(timezone.utc)) == "")
    now = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
    check("age in days", age(a.held_since, now) == "for 1d 2h")
    print("self-test:", "ok" if not failures else f"{failures} failed")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("command", choices=["list", "check", "remind", "self-test"])
    ap.add_argument("--repo")
    ap.add_argument("--head-ref")
    ap.add_argument("--event")
    ap.add_argument("--exclude", type=int, help="list: leave out this PR number")
    ap.add_argument("--numbers", action="store_true", help="list: print '#N #M' instead of JSON")
    args = ap.parse_args(argv)

    if args.command == "self-test":
        return _self_test()
    if not args.repo:
        ap.error("--repo is required")

    try:
        holds = list_holds(args.repo)
    except (RuntimeError, json.JSONDecodeError) as exc:
        print(f"::warning::could not read staging holds, so not honoring any: {exc}", file=sys.stderr)
        return 1 if args.command == "list" else 0

    if args.command == "list":
        holds = [h for h in holds if h.number != args.exclude]
        if args.numbers:
            print(" ".join(f"#{h.number}" for h in holds))
        else:
            print(json.dumps([asdict(h) for h in holds], indent=2))
        return 0
    if args.command == "remind":
        text = reminder(holds, datetime.now(timezone.utc))
        if text:
            print(text)
        return 0

    if args.event == "push":
        stopping = blocking(holds, None)
    elif args.head_ref:
        stopping = blocking(holds, args.head_ref)
    else:
        ap.error("check needs --head-ref or --event push")
    if stopping:
        print(refusal(stopping))
        return HELD
    return 0


if __name__ == "__main__":
    sys.exit(main())
