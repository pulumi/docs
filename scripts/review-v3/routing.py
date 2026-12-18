#!/usr/bin/env python3
"""Lane-routing config loader and resolver for the v3 PR review workflow.

Reads `.github/review-routing.yml` (schema documented in that file's header
comment) and answers two questions the Sentinel merge gate, triage routing,
and the SLA sweep all need: is this config well-formed (`load_config`), and
given a PR's changed paths and change type, which roles must approve and is
staging evidence required (`resolve_lanes`).

`load_config` fails closed: any structural problem — an unknown key at any
level, a matrix cell naming a role outside `teams:` or the retired literal
`none`, a missing subject, a role the matrix can hand out with no `sla:`
entry, a malformed team slug, a non-positive `business_days`,
`warn_days >= close_days` — raises
`RoutingConfigError` carrying every error found, not just the first. A
`TODO-`-prefixed `sla.<role>.escalate_to` is the one deliberate exception:
those names are pending an org decision, so the parser records a warning and
keeps validating rather than treating the placeholder as invalid.

Importable (`load_config`, `resolve_lanes`) and runnable:

    routing.py validate [--config PATH]
    routing.py resolve --config PATH --mechanical {true,false} --claims {true,false} path [path ...]
    routing.py --self-test
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import datetime
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
DEFAULT_CONFIG_PATH = REPO_ROOT / ".github" / "review-routing.yml"

# classify_path is shared with triage — imported by path (hyphenated
# filename, main() guarded), the select-glowup.py / record-review.py
# pattern — so routing and triage labeling can never disagree about what a
# changed file is.
_TRIAGE_CLASSIFY_PATH = (
    REPO_ROOT / ".claude" / "commands" / "docs-review" / "scripts" / "triage-classify.py"
)
_spec = importlib.util.spec_from_file_location("triage_classify", _TRIAGE_CLASSIFY_PATH)
_triage_classify = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_triage_classify)
classify_path = _triage_classify.classify_path

# The closed set of subjects the matrix must cover. Matches the domains
# classify_path() can emit (docs, blog, website, programs, infra, frontend)
# plus `other`, the fallback for a path classify_path() can't place — NOTE:
# classify_path() itself returns None for an unmatched path (the
# "domain:other" fallback string lives one layer up, in triage-classify.py's
# PR-level classify_pr(), not in classify_path()); resolve_lanes() below
# does that None -> "other" mapping itself.
SUBJECTS = frozenset({"docs", "blog", "website", "programs", "infra", "frontend", "other"})

CHANGE_TYPES = ("mechanical", "substantive")
# `staging_evidence` was a matrix cell key until it moved to its own
# path-keyed top-level section; it is NOT accepted here any more, so a config
# that still carries it fails closed and loud rather than silently dropping
# the gate. See STAGING EVIDENCE in the yaml header.
MATRIX_CELL_KEYS = frozenset({"mechanical", "substantive"})

TOP_LEVEL_KEYS = frozenset({
    "schema", "teams", "bots", "matrix", "overrides", "staging_evidence",
    "claims_overlay", "external_contributors", "sla",
    "author_staleness", "waive", "not_governed", "stale_prs",
})
# Removed with the Sentinel's approver gate (G3): GitHub branch protection
# decides whose approval counts, so these no longer mean anything. Named
# here so a config that still carries one fails with a reason, not just
# "unknown key".
RETIRED_TOP_LEVEL_KEYS = {
    "approval": "the approver gate (G3) is gone; branch protection decides who can approve",
    "link_only": "link_only only widened the approver gate (G3), which is gone",
    "bot_approvers": "the approver gate (G3) is gone; branch protection decides whose approval counts",
}
STAGING_EVIDENCE_KEYS = frozenset({"paths"})
OVERRIDE_KEYS = frozenset({"paths", "role", "why"})
CLAIMS_OVERLAY_KEYS = frozenset({"add"})
EXTERNAL_CONTRIBUTORS_KEYS = frozenset({"skip_gates"})
SLA_ENTRY_KEYS = frozenset({"business_days", "escalate_to"})
AUTHOR_STALENESS_KEYS = frozenset({"warn_days", "close_days"})
STALE_PRS_KEYS = frozenset({"close_days", "notice_days", "extended_label", "extended_close_days"})
WAIVE_KEYS = frozenset({"label", "log_prefix"})
NOT_GOVERNED_KEYS = frozenset({"authors", "generated_updates"})
GENERATED_UPDATES_KEYS = frozenset({"author", "label", "pushers", "lanes"})
GENERATED_LANE_KEYS = frozenset({"branch", "paths", "workflow", "pushers"})
# In a lane's `branch`, the name a generator gives each run's branch:
# `<run_id>-<run_number>`.
RUN_TOKEN = "<run>"
# The branch activity API returns at most this many pushes per page. A full
# page that doesn't reach the branch's creation can't be checked, so it is held.
ACTIVITY_PAGE_SIZE = 100
# The events a generator workflow runs on. A run started by a pull request
# or a push runs that branch's copy of the workflow, not the default branch's.
GENERATOR_RUN_EVENTS = frozenset({"schedule", "workflow_dispatch", "repository_dispatch"})
# GitHub stamps a push and a run from different clocks.
RUN_WINDOW_SKEW_S = 120
# Closed vocabulary for external_contributors.skip_gates. Add a gate id here
# when the Sentinel grows a new gate that a fork PR can legitimately skip.
KNOWN_GATES = frozenset({"review-ran", "findings-answered"})

TEAM_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class RoutingConfigError(Exception):
    """Raised by load_config when the routing config fails validation.

    Carries every error found (not just the first), because a config author
    fixing one typo at a time against single-error feedback is the failure
    mode this exists to avoid.
    """

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


@dataclass
class Config:
    schema: int
    teams: dict[str, str]
    bots: list[str]
    matrix: dict[str, dict[str, str]]
    overrides: list
    staging_evidence: dict
    claims_overlay: dict
    external_contributors: dict
    sla: dict[str, dict]
    author_staleness: dict
    waive: dict
    # Optional in the file (absent == empty): the automated processes the
    # Sentinel does not govern at all. See the yaml header for the semantics.
    not_governed: dict = field(default_factory=dict)
    # Optional (absent == empty, and stale-pr-sweep.py refuses to run): the
    # no-movement close policy for every open PR. See STALE PRS in the yaml.
    stale_prs: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class Resolution:
    roles: set[str]
    staging_evidence_required: bool
    subjects: dict[str, str]  # changed path -> subject
    # changed path -> role, for paths an `overrides` entry claimed. Their
    # subject is still in `subjects`; only the approver changed.
    overridden: dict[str, str]
    reasons: list[str]
    def to_json(self) -> dict:
        return {
            "roles": sorted(self.roles),
            "staging_evidence_required": self.staging_evidence_required,
            "subjects": self.subjects,
            "overridden": self.overridden,
            "reasons": self.reasons,
        }


def _bad_double_star(pattern: str) -> bool:
    """Does `pattern` contain a `**` the matcher will not honor?

    `_pattern_to_regex` splits on the literal `"**/"`. Anything else with two
    adjacent stars falls through to the segment-local `*` rule and compiles
    to `[^/]*[^/]*` — one segment, not recursive. So `content/**` matches
    `content/a.md` and NOT `content/a/b.md`, the opposite of what anyone
    writing it intends, silently. Cheaper to reject than to support: the
    `**/` form already covers the real case.
    """
    return "**" in pattern.replace("**/", "")


def _check_path_patterns(paths, where: str, errors: list[str]) -> None:
    """Validate a list of match patterns for `where`.

    `overrides[].paths` and `staging_evidence.paths` are the same kind of
    thing and were validated by two copies of this cascade. The copies had
    already started to rot: the `**` rule landed in both in one commit, and
    the second copy's message was shortened to "see overrides[].paths"
    rather than shared. The next rule, or the next pattern-bearing section,
    would have paid the same tax."""
    if not isinstance(paths, list) or not paths:
        errors.append(f"{where} must be a non-empty list of patterns")
        return
    for i, pattern in enumerate(paths):
        if not _is_nonempty_str(pattern):
            errors.append(
                f"{where}[{i}] must be a non-empty string, got {pattern!r}")
        elif pattern.startswith("/"):
            errors.append(
                f"{where}[{i}] must be repo-root-relative with no leading "
                f"slash, got {pattern!r}")
        elif _bad_double_star(pattern):
            errors.append(
                f"{where}[{i}] uses `**` outside the `**/` form, got "
                f"{pattern!r} -- as written it collapses to a single path "
                "segment and would match less than you meant. Write `**/` "
                "for 'zero or more directories'.")


def _is_nonempty_str(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _check_unknown_keys(d: dict, allowed: frozenset, where: str, errors: list[str]) -> None:
    for key in d:
        if key not in allowed:
            retired = RETIRED_TOP_LEVEL_KEYS.get(key) if where == "top level" else None
            errors.append(f"{where}: unknown key {key!r}" + (f" (removed: {retired})" if retired else ""))


def validate_raw(raw: dict) -> tuple[Config | None, list[str], list[str]]:
    """Validate a parsed routing config. Returns (config_or_None, errors, warnings).

    config is None whenever errors is non-empty — a config with any error is
    never handed back for use, per the fail-closed contract.
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(raw, dict):
        return None, ["routing config must be a YAML mapping at the top level"], []

    _check_unknown_keys(raw, TOP_LEVEL_KEYS, "top level", errors)

    schema = raw.get("schema")
    # `isinstance(..., bool)` first: in Python `True == 1` and `1.0 == 1`, so
    # `schema: true` (a plausible YAML slip) and `schema: 1.0` both passed a
    # bare `!= 1`. The same guard already protects `business_days` and
    # `warn_days`/`close_days`.
    if isinstance(schema, bool) or not isinstance(schema, int) or schema != 1:
        errors.append(f"schema must be 1, got {schema!r}")

    # ---- teams --------------------------------------------------------
    teams = raw.get("teams")
    if not isinstance(teams, dict) or not teams:
        errors.append("teams must be a non-empty mapping of role -> 'org/slug'")
        teams = {}
    else:
        for role, slug in teams.items():
            if not _is_nonempty_str(slug) or not TEAM_SLUG_RE.match(slug):
                errors.append(
                    f"teams.{role} is not a valid 'org/slug' team reference: {slug!r}"
                )

    # ---- bots -----------------------------------------------------------
    bots = raw.get("bots", [])
    if not isinstance(bots, list) or not all(_is_nonempty_str(b) for b in bots):
        errors.append("bots must be a list of non-empty strings")
        bots = []

    # ---- matrix -----------------------------------------------------------
    matrix = raw.get("matrix")
    matrix_roles_used: set[str] = set()
    if not isinstance(matrix, dict):
        errors.append("matrix must be a mapping of subject -> cell")
        matrix = {}
    else:
        missing_subjects = SUBJECTS - matrix.keys()
        for subject in sorted(missing_subjects):
            errors.append(f"matrix is missing required subject {subject!r}")
        extra_subjects = matrix.keys() - SUBJECTS
        for subject in sorted(extra_subjects):
            errors.append(f"matrix names unknown subject {subject!r}")

        for subject, cell in matrix.items():
            if subject not in SUBJECTS:
                continue
            if not isinstance(cell, dict):
                errors.append(f"matrix.{subject} must be a mapping")
                continue
            _check_unknown_keys(cell, MATRIX_CELL_KEYS, f"matrix.{subject}", errors)
            for change_type in CHANGE_TYPES:
                if change_type not in cell:
                    errors.append(f"matrix.{subject} is missing {change_type!r}")
                    continue
                role = cell[change_type]
                if role == "none":
                    # Every governed PR must resolve to an approver team. A
                    # `none` cell used to mean "no human gate", which was only
                    # ever true inside the Sentinel — GitHub's required-review
                    # rule does not read this file. See MATRIX in the yaml.
                    errors.append(
                        f"matrix.{subject}.{change_type} is 'none', which is no longer "
                        "accepted: every governed PR must name an approver team. Use "
                        "`mechanical` to skip the model review, or `not_governed` for "
                        "an automated process that already self-approves and self-merges."
                    )
                    continue
                if not _is_nonempty_str(role) or role not in teams:
                    errors.append(
                        f"matrix.{subject}.{change_type} names unknown role "
                        f"{role!r} (not in teams)"
                    )
                    continue
                matrix_roles_used.add(role)

    # ---- overrides (optional, ordered) --------------------------------
    # Path -> role, consulted before the matrix. See OVERRIDES in the yaml.
    overrides = raw.get("overrides", [])
    if overrides is None:
        overrides = []
    if not isinstance(overrides, list):
        errors.append("overrides must be a list of {paths, role, why} entries")
        overrides = []
    else:
        for i, entry in enumerate(overrides):
            if not isinstance(entry, dict):
                errors.append(f"overrides[{i}] must be a mapping with paths, role, why")
                continue
            _check_unknown_keys(entry, OVERRIDE_KEYS, f"overrides[{i}]", errors)
            role = entry.get("role")
            if not _is_nonempty_str(role) or role not in teams:
                errors.append(
                    f"overrides[{i}].role names unknown role {role!r} (not in teams)"
                )
            else:
                # An overrides role is handed out exactly like a matrix role,
                # so it needs an `sla:` entry exactly like one. Without this
                # the config validated clean and `sla-sweep.py` then did
                # `config.sla[role]["business_days"]` and took the whole
                # sweep down with a KeyError for every PR in the batch.
                # `claims_overlay.add` was already registered here; overrides
                # were the gap.
                matrix_roles_used.add(role)
            _check_path_patterns(entry.get("paths"), f"overrides[{i}].paths", errors)
            # `why` is required on purpose: an override is a deliberate
            # exception to the matrix, and one that cannot say why it exists
            # is one nobody can safely delete later.
            if not _is_nonempty_str(entry.get("why")):
                errors.append(
                    f"overrides[{i}].why is required — say why this path does not "
                    "follow its subject's owner"
                )

    # ---- staging_evidence ---------------------------------------------
    # Required, not optional: an absent section would read as "nothing needs
    # a staging run", which is the one wrong answer a merge gate must never
    # give silently.
    staging_evidence = raw.get("staging_evidence")
    if not isinstance(staging_evidence, dict):
        errors.append("staging_evidence must be a mapping with a 'paths' key")
        staging_evidence = {"paths": []}
    else:
        _check_unknown_keys(staging_evidence, STAGING_EVIDENCE_KEYS, "staging_evidence", errors)
        paths = staging_evidence.get("paths")
        if not isinstance(paths, list) or not paths:
            errors.append("staging_evidence.paths must be a non-empty list of path patterns")
            staging_evidence = {"paths": []}
        else:
            _check_path_patterns(paths, "staging_evidence.paths", errors)

    # ---- claims_overlay -----------------------------------------------
    claims_overlay = raw.get("claims_overlay")
    if not isinstance(claims_overlay, dict):
        errors.append("claims_overlay must be a mapping with an 'add' key")
        claims_overlay = {}
    else:
        _check_unknown_keys(claims_overlay, CLAIMS_OVERLAY_KEYS, "claims_overlay", errors)
        add_role = claims_overlay.get("add")
        if not _is_nonempty_str(add_role) or add_role not in teams:
            errors.append(
                f"claims_overlay.add names unknown role {add_role!r} (not in teams)"
            )
        else:
            matrix_roles_used.add(add_role)

    # ---- external_contributors ------------------------------------------
    external_contributors = raw.get("external_contributors")
    if not isinstance(external_contributors, dict):
        errors.append("external_contributors must be a mapping with a 'skip_gates' key")
        external_contributors = {}
    else:
        _check_unknown_keys(
            external_contributors, EXTERNAL_CONTRIBUTORS_KEYS, "external_contributors", errors
        )
        skip_gates = external_contributors.get("skip_gates")
        if not isinstance(skip_gates, list):
            errors.append("external_contributors.skip_gates must be a list")
        else:
            for gate in skip_gates:
                if gate not in KNOWN_GATES:
                    errors.append(
                        f"external_contributors.skip_gates names unknown gate {gate!r} "
                        f"(known gates: {sorted(KNOWN_GATES)})"
                    )

    # ---- sla ----------------------------------------------------------
    sla = raw.get("sla")
    if not isinstance(sla, dict):
        errors.append("sla must be a mapping of role -> {business_days, escalate_to}")
        sla = {}
    else:
        for role, entry in sla.items():
            if not isinstance(entry, dict):
                errors.append(f"sla.{role} must be a mapping")
                continue
            _check_unknown_keys(entry, SLA_ENTRY_KEYS, f"sla.{role}", errors)
            business_days = entry.get("business_days")
            if not isinstance(business_days, int) or isinstance(business_days, bool) or business_days <= 0:
                errors.append(
                    f"sla.{role}.business_days must be a positive integer, got {business_days!r}"
                )
            escalate_to = entry.get("escalate_to")
            if not _is_nonempty_str(escalate_to):
                errors.append(f"sla.{role}.escalate_to must be a non-empty string")
            elif escalate_to.startswith("TODO"):
                warnings.append(
                    f"sla.{role}.escalate_to is a TODO placeholder: {escalate_to!r}"
                )
        for role in sorted(matrix_roles_used):
            if role not in sla:
                errors.append(f"sla is missing entry for role {role!r} (used in matrix)")

    # ---- author_staleness -----------------------------------------------
    author_staleness = raw.get("author_staleness")
    if not isinstance(author_staleness, dict):
        errors.append("author_staleness must be a mapping with 'warn_days' and 'close_days'")
        author_staleness = {}
    else:
        _check_unknown_keys(author_staleness, AUTHOR_STALENESS_KEYS, "author_staleness", errors)
        warn_days = author_staleness.get("warn_days")
        close_days = author_staleness.get("close_days")
        for key, value in (("warn_days", warn_days), ("close_days", close_days)):
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                errors.append(f"author_staleness.{key} must be a positive integer, got {value!r}")
        if (
            isinstance(warn_days, int) and not isinstance(warn_days, bool)
            and isinstance(close_days, int) and not isinstance(close_days, bool)
            and warn_days >= close_days
        ):
            errors.append(
                f"author_staleness.warn_days ({warn_days}) must be less than "
                f"close_days ({close_days})"
            )

    # ---- stale_prs (optional) ---------------------------------------------
    stale_prs = raw.get("stale_prs", {})
    if stale_prs is None:
        stale_prs = {}
    if not isinstance(stale_prs, dict):
        errors.append("stale_prs must be a mapping when present")
        stale_prs = {}
    elif stale_prs:
        _check_unknown_keys(stale_prs, STALE_PRS_KEYS, "stale_prs", errors)
        days = {}
        for key in ("close_days", "notice_days", "extended_close_days"):
            value = stale_prs.get(key)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                errors.append(f"stale_prs.{key} must be a positive integer, got {value!r}")
            else:
                days[key] = value
        if not _is_nonempty_str(stale_prs.get("extended_label")):
            errors.append("stale_prs.extended_label must be a non-empty string")
        if "close_days" in days and "notice_days" in days and days["notice_days"] >= days["close_days"]:
            errors.append(
                f"stale_prs.notice_days ({days['notice_days']}) must be less than "
                f"close_days ({days['close_days']})"
            )
        if (
            "close_days" in days and "extended_close_days" in days
            and days["extended_close_days"] <= days["close_days"]
        ):
            errors.append(
                f"stale_prs.extended_close_days ({days['extended_close_days']}) must be greater "
                f"than close_days ({days['close_days']}) -- the label only ever buys more time"
            )

    # ---- waive ----------------------------------------------------------
    waive = raw.get("waive")
    if not isinstance(waive, dict):
        errors.append("waive must be a mapping with 'label' and 'log_prefix'")
        waive = {}
    else:
        _check_unknown_keys(waive, WAIVE_KEYS, "waive", errors)
        for key in WAIVE_KEYS:
            if not _is_nonempty_str(waive.get(key)):
                errors.append(f"waive.{key} must be a non-empty string")

    # ---- not_governed (optional) ------------------------------------------
    not_governed = raw.get("not_governed", {})
    if not_governed is None:
        not_governed = {}
    if not isinstance(not_governed, dict):
        errors.append("not_governed must be a mapping with optional 'authors' and 'generated_updates'")
        not_governed = {}
    else:
        _check_unknown_keys(not_governed, NOT_GOVERNED_KEYS | {"author_label_pairs"}, "not_governed", errors)
        ng_authors = not_governed.get("authors", [])
        if not isinstance(ng_authors, list) or not all(_is_nonempty_str(a) for a in ng_authors):
            errors.append("not_governed.authors must be a list of non-empty strings")
        if "author_label_pairs" in not_governed:
            errors.append(
                "not_governed.author_label_pairs is retired: an author and a label don't say what a "
                "PR changes. List the generator under not_governed.generated_updates.lanes instead"
            )
        _validate_generated_updates(not_governed.get("generated_updates"), errors)

    if errors:
        return None, errors, warnings

    config = Config(
        schema=schema,
        teams=teams,
        bots=bots,
        matrix=matrix,
        overrides=overrides,
        staging_evidence=staging_evidence,
        claims_overlay=claims_overlay,
        external_contributors=external_contributors,
        sla=sla,
        author_staleness=author_staleness,
        waive=waive,
        not_governed=not_governed,
        stale_prs=stale_prs,
        warnings=warnings,
    )
    return config, errors, warnings


def load_config(path: Path | str) -> Config:
    """Load and validate the routing config at `path`.

    Raises RoutingConfigError (carrying every error found) on any invalid
    config. A TODO-prefixed sla.*.escalate_to does not raise — it lands in
    the returned Config's `warnings` list instead.
    """
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text())
    except OSError as e:
        raise RoutingConfigError([f"cannot read {path}: {e}"]) from e
    except yaml.YAMLError as e:
        raise RoutingConfigError([f"{path} is not valid YAML: {e}"]) from e

    config, errors, _warnings = validate_raw(raw)
    if errors:
        raise RoutingConfigError(errors)
    return config


def _pattern_to_regex(pattern: str) -> re.Pattern:
    """Compile one path pattern (`overrides[].paths`, `staging_evidence.paths`).

    Deliberately not `fnmatch`: fnmatch's `*` crosses `/`, so `scripts/*`
    would match `scripts/redirects/general-broken-links-redirects.txt` — the
    exact path `staging_evidence` exists to exclude. Here:

      - `**/` is zero or more directories, so `content/docs/**/get-started/`
        matches `content/docs/get-started/x.md` AND
        `content/docs/iac/get-started/x.md`;
      - `*` matches within ONE segment and never crosses `/`;
      - a trailing `/` means that whole subtree;
      - anything else is an exact path.
    """
    suffix = r".+" if pattern.endswith("/") else r"\Z"
    body = ""
    # Split on `**/` first so the segment-local `*` rule below never sees it.
    for i, chunk in enumerate(pattern.split("**/")):
        if i:
            body += r"(?:[^/]*/)*"
        body += "".join(r"[^/]*" if part == "*" else re.escape(part)
                        for part in re.split(r"(\*)", chunk))
    return re.compile(body + suffix)


_STAGING_REGEX_CACHE: dict[tuple[str, ...], list[re.Pattern]] = {}


def staging_evidence_patterns(config: Config) -> list[re.Pattern]:
    """Compiled `staging_evidence.paths`, memoized per pattern tuple."""
    key = tuple(config.staging_evidence.get("paths") or ())
    if key not in _STAGING_REGEX_CACHE:
        _STAGING_REGEX_CACHE[key] = [_pattern_to_regex(pat) for pat in key]
    return _STAGING_REGEX_CACHE[key]


_OVERRIDE_REGEX_CACHE: dict[tuple, list[tuple[list[re.Pattern], str, str]]] = {}


def _override_rules(config: Config) -> list[tuple[list[re.Pattern], str, str]]:
    """Compiled `overrides`, in file order, memoized per rule content.

    Keyed on the rules, NOT on `id(config)`. A `Config` is an ordinary
    object: once one is garbage-collected CPython reuses the address, so an
    id-keyed entry gets served to a *different* config that happens to land
    there — a merge gate routing a PR to a team named in a config that no
    longer exists. This reproduced as an INTERMITTENT failure of
    `test_first_matching_override_wins` under the full suite (enough Configs
    allocated and freed for an address to be reused) while passing when that
    file ran alone. `_STAGING_REGEX_CACHE` below was always keyed correctly;
    this one was the asymmetry.
    """
    key = tuple(
        (tuple(entry.get("paths") or ()), entry.get("role") or "")
        for entry in (config.overrides or [])
    )
    if key not in _OVERRIDE_REGEX_CACHE:
        _OVERRIDE_REGEX_CACHE[key] = [
            ([_pattern_to_regex(pat) for pat in entry.get("paths") or ()],
             entry.get("role") or "",
             entry.get("why") or "")
            for entry in (config.overrides or [])
        ]
    return _OVERRIDE_REGEX_CACHE[key]


def override_role(config: Config, path: str) -> tuple[str, str] | None:
    """The (role, why) an `overrides` entry assigns to `path`, or None.

    First match wins, in file order. This is consulted BEFORE the matrix and
    answers only "who owns this file" — the path's subject, and therefore the
    review criteria that apply to it, are untouched. See OVERRIDES in
    `.github/review-routing.yml` for why those are separate questions.
    """
    for regexes, role, why in _override_rules(config):
        if any(rx.match(path) for rx in regexes):
            return role, why
    return None


def requires_staging_evidence(config: Config, path: str) -> bool:
    """Does changing `path` require a demonstrated staging deploy (gate G4)?

    Keyed on the path alone, independent of which role reviews it — see
    STAGING EVIDENCE in `.github/review-routing.yml` for why those two
    questions are separate.
    """
    return any(rx.match(path) for rx in staging_evidence_patterns(config))


def resolve_lanes(
    changed_paths: list[str], mechanical: bool, claims: bool, config: Config
) -> Resolution:
    """Resolve the required roles and staging-evidence requirement for a PR.

    Subject is decided per file via classify_path() (shared with triage); an
    unclassifiable path (classify_path returns None) is subject "other".
    Mixed subjects union their roles. claims=True stacks
    config.claims_overlay's role on top of whatever the matrix resolved, and
    forces the change type to substantive regardless of `mechanical` — a
    claims-flagged change is never treated as mechanical.
    """
    reasons: list[str] = []
    subjects: dict[str, str] = {}

    for path in changed_paths:
        label = classify_path(path)
        subject = label.split(":", 1)[1] if label else "other"
        subjects[path] = subject
        reasons.append(f"{path} -> subject:{subject}")

    effective_mechanical = mechanical
    if claims and mechanical:
        effective_mechanical = False
        reasons.append("claims signal forces substantive (mechanical input overridden)")
    change_type = "mechanical" if effective_mechanical else "substantive"
    reasons.append(f"change type: {change_type}")

    roles: set[str] = set()

    # Staging evidence is decided per changed path against
    # `staging_evidence.paths`, NOT by the subject's matrix row: the approver
    # and the blast radius are different questions. See STAGING EVIDENCE in
    # the yaml header.
    staging_paths = [p for p in changed_paths if requires_staging_evidence(config, p)]
    staging_evidence_required = bool(staging_paths)
    if staging_paths:
        reasons.append(
            "staging evidence required: " + ", ".join(sorted(staging_paths))
        )
    else:
        reasons.append("no changed path requires staging evidence")

    # Ownership overrides run first, per path. A path an override claims is
    # settled — it does not also contribute its subject to the matrix pass
    # below — but its SUBJECT is untouched, so the domain label and the
    # review criteria that follow from it are exactly what classify_path
    # said. See OVERRIDES in the yaml header.
    overridden: dict[str, str] = {}
    for path in changed_paths:
        hit = override_role(config, path)
        if hit is not None:
            role, _why = hit
            overridden[path] = role
            roles.add(role)
            reasons.append(
                f"override: {path} (subject:{subjects[path]}) -> role:{role}"
            )

    for subject in sorted({s for p, s in subjects.items() if p not in overridden}):
        cell = config.matrix[subject]
        role = cell[change_type]
        roles.add(role)
        reasons.append(f"subject:{subject}/{change_type} -> role:{role}")

    if claims:
        overlay_role = config.claims_overlay["add"]
        roles.add(overlay_role)
        reasons.append(f"claims overlay adds role:{overlay_role}")

    return Resolution(
        roles=roles,
        staging_evidence_required=staging_evidence_required,
        subjects=subjects,
        overridden=overridden,
        reasons=reasons,
    )


def not_governed_reason(config: Config, author: str) -> str | None:
    """Why the Sentinel does not govern this author's PRs, or None if it does.

    `not_governed.authors` matches on the PR author alone (the dependency bots).
    pulumi-bot's generated updates are decided per PR by
    `generated_update_holds`, which needs the PR's branch, files, and pushes.
    """
    ng = config.not_governed or {}
    if author in (ng.get("authors") or []):
        return f"author `{author}` is listed in not_governed.authors"
    return None


def _validate_generated_updates(raw, errors: list[str]) -> None:
    where = "not_governed.generated_updates"
    if raw is None:
        return
    if not isinstance(raw, dict):
        errors.append(f"{where} must be a mapping with 'author', 'label', 'pushers' and 'lanes'")
        return
    _check_unknown_keys(raw, GENERATED_UPDATES_KEYS, where, errors)
    for key in ("author", "label"):
        if not _is_nonempty_str(raw.get(key)):
            errors.append(f"{where}.{key} must be a non-empty string")
    pushers = raw.get("pushers")
    if not isinstance(pushers, list) or not pushers or not all(_is_nonempty_str(p) for p in pushers):
        errors.append(f"{where}.pushers must be a non-empty list of the accounts the generators push as")
    lanes = raw.get("lanes")
    if not isinstance(lanes, list) or not lanes:
        errors.append(f"{where}.lanes must be a non-empty list of {{branch, workflow, paths}} mappings")
        return
    seen: set[str] = set()
    for i, lane in enumerate(lanes):
        at = f"{where}.lanes[{i}]"
        if not isinstance(lane, dict):
            errors.append(f"{at} must be a mapping")
            continue
        _check_unknown_keys(lane, GENERATED_LANE_KEYS, at, errors)
        branch = lane.get("branch")
        if not _is_nonempty_str(branch) or not re.fullmatch(r"[A-Za-z0-9._/-]+", branch.replace(RUN_TOKEN, "")):
            errors.append(f"{at}.branch must be a branch name, with {RUN_TOKEN} for a run's id and number")
        elif branch.count(RUN_TOKEN) > 1:
            errors.append(f"{at}.branch may hold {RUN_TOKEN} once")
        elif branch in seen:
            errors.append(f"{at}.branch '{branch}' is listed twice")
        else:
            seen.add(branch)
        workflow = lane.get("workflow")
        if not _is_nonempty_str(workflow) or not re.fullmatch(r"[A-Za-z0-9._-]+\.ya?ml", workflow):
            errors.append(f"{at}.workflow must be the file name of the workflow in .github/workflows/ "
                          "that makes the branch")
        own = lane.get("pushers")
        if own is not None and (not isinstance(own, list) or not own
                                or not all(_is_nonempty_str(p) for p in own)):
            errors.append(f"{at}.pushers must be a non-empty list of accounts when given")
        elif own is None and _is_nonempty_str(branch) and RUN_TOKEN not in branch:
            # A fixed branch outlives a run, so the workflow token, which
            # every workflow in the repository has, can't vouch for a push.
            errors.append(f"{at}.pushers is required for a branch without {RUN_TOKEN}")
        paths = lane.get("paths")
        if not isinstance(paths, list) or not paths or not all(_is_nonempty_str(p) for p in paths):
            errors.append(f"{at}.paths must be a non-empty list of file paths or directories ending in '/'")
            continue
        for path in paths:
            # A lane that could change a workflow, a script, or the whole
            # tree is a reviewed change, whatever opens it.
            if path.startswith(("/", ".")) or ".." in path.split("/") or path in ("", "/"):
                errors.append(f"{at}.paths: '{path}' must be a repository path outside dot-directories")


def plain(text) -> str:
    """Text from a PR (a file name, a login) made safe to put in a message:
    printable ASCII only, with no backtick to close a code span. Messages
    reach a job log, where a line break could start a workflow command."""
    return re.sub(r"[^\x20-\x7e]|`", "?", str(text))


def _branch_matches(pattern: str, branch: str) -> bool:
    regex = r"[0-9]+-[0-9]+".join(re.escape(part) for part in pattern.split(RUN_TOKEN))
    return re.fullmatch(regex, branch) is not None


def _path_allowed(path: str, allowed: list[str]) -> bool:
    return any(path.startswith(a) if a.endswith("/") else path == a for a in allowed)


def generated_update_lane(config: Config, author: str, labels: set[str] | frozenset[str],
                          branch: str) -> dict | None:
    """The generated-update lane this PR claims by author, label and branch.

    A claim only: the PR is a generated update when `generated_update_holds`
    also returns nothing for it.
    """
    gu = (config.not_governed or {}).get("generated_updates") or {}
    if not gu or author != gu.get("author") or gu.get("label") not in labels:
        return None
    for lane in gu.get("lanes") or []:
        if _branch_matches(lane["branch"], branch):
            return lane
    return None


def generated_update_file_holds(lane: dict, files: list[dict], changed_files: int | None) -> list[str]:
    """Why the PR's changed files don't fit the lane. Empty when they do.

    `files` is GitHub's pull-request files list; `changed_files` is the count
    on the pull request, which catches a truncated list.
    """
    holds = []
    if not files:
        holds.append("the PR changes no files")
    if changed_files is not None and changed_files != len(files):
        holds.append(f"the file list has {len(files)} of the PR's {changed_files} changed files")
    outside = []
    for f in files:
        for name in (f.get("filename"), f.get("previous_filename")):
            if name and not _path_allowed(name, lane["paths"]):
                outside.append(name)
    if outside:
        more = f" and {len(outside) - 3} more" if len(outside) > 3 else ""
        holds.append(f"`{'`, `'.join(plain(n) for n in outside[:3])}`{more} is outside what `{lane['branch']}` generates")
    return holds


def generated_update_run_id(lane: dict, branch: str) -> tuple[int, int] | None:
    """The workflow run id and run number a `<run>` branch is named after.
    None for a lane with a fixed branch name, whose run is found by time."""
    if RUN_TOKEN not in lane["branch"]:
        return None
    prefix, suffix = lane["branch"].split(RUN_TOKEN, 1)
    run_id, _, number = branch[len(prefix):len(branch) - len(suffix)].partition("-")
    return int(run_id), int(number)


def _when(stamp) -> datetime.datetime | None:
    try:
        return datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None


def _run_holds(lane: dict, branch: str, default_branch: str, pushes: list[dict],
               runs: list[dict]) -> list[str]:
    """Why `pushes` can't all have come from a run of the lane's workflow."""
    workflow = lane["workflow"]
    named = generated_update_run_id(lane, branch)
    skew = datetime.timedelta(seconds=RUN_WINDOW_SKEW_S)
    windows = []
    for run in runs:
        if (run.get("path") or "").split("@")[0] != f".github/workflows/{workflow}":
            continue
        if run.get("head_branch") != default_branch or run.get("event") not in GENERATOR_RUN_EVENTS:
            continue
        if named and (run.get("id"), run.get("run_number")) != named:
            continue
        start = _when(run.get("created_at"))
        end = _when(run.get("updated_at")) if run.get("status") == "completed" else None
        if start and (end or run.get("status") != "completed"):
            windows.append((start - skew, end + skew if end else None))
    if not windows:
        return [f"no run of `{workflow}` on `{plain(default_branch)}` matches the branch"]
    # A generator pushes a `<run>` branch once, when it creates it.
    if named and [p.get("activity_type") for p in pushes] != ["branch_creation"]:
        return ["the branch has pushes besides the one that created it"]
    for push in pushes:
        at = _when(push.get("timestamp"))
        if not at or not any(start <= at and (end is None or at <= end) for start, end in windows):
            return [f"the branch has a push from outside a run of `{workflow}`"]
    return []


def generated_update_holds(config: Config, lane: dict, *, head_sha: str, base_ref: str,
                           default_branch: str, same_repo: bool, files: list[dict],
                           changed_files: int | None, activity: list[dict],
                           label_events: list[dict], branch: str, runs: list[dict]) -> list[str]:
    """Why a PR that claims `lane` is not a generated update. Empty when it is.

    The claim (author, label, branch) can be made by hand, so this checks
    the rest: the files the PR changes, who pushed every commit on its
    branch, that each push landed while the lane's workflow was running from
    the default branch, and who applied the label. The
    approver and the Sentinel both call this, so a PR is approved without a
    person exactly when the Sentinel doesn't gate it.

    `activity` is the branch's entries from the repository activity API;
    `label_events` is the PR's `labeled` timeline events, oldest first;
    `runs` is the workflow runs that could have made the branch (see
    `generated_update_run_id`).
    """
    gu = config.not_governed["generated_updates"]
    bot, label = gu["author"], gu["label"]
    holds = []
    if not same_repo:
        holds.append("the branch is in another repository")
    if base_ref != default_branch:
        holds.append(f"the PR targets `{plain(base_ref)}`, not `{plain(default_branch)}`")
    holds.extend(generated_update_file_holds(lane, files, changed_files))

    # A branch name can be reused once its PR merges and the branch is
    # deleted, so only the pushes since it was last created belong to this PR.
    pushes = sorted(activity, key=lambda a: a.get("timestamp") or "", reverse=True)
    created = next((i for i, a in enumerate(pushes) if a.get("activity_type") == "branch_creation"), None)
    if not pushes:
        holds.append("the branch has no recorded pushes")
    elif created is None and len(pushes) >= ACTIVITY_PAGE_SIZE:
        holds.append("the branch has too many pushes to check")
    else:
        if created is not None:
            pushes = pushes[:created + 1]
        others = sorted({(a.get("actor") or {}).get("login") or "unknown" for a in pushes}
                        - set(lane.get("pushers") or gu["pushers"]))
        if others:
            holds.append(f"the branch has pushes from {', '.join(plain(o) for o in others)}")
        if head_sha not in {a.get("after") for a in pushes}:
            holds.append("the branch's recorded pushes don't include the PR's head commit yet")

        holds.extend(_run_holds(lane, branch, default_branch, pushes, runs))

    appliers = [(e.get("actor") or {}).get("login") or "unknown"
                for e in label_events if (e.get("label") or {}).get("name") == label]
    if not appliers:
        holds.append(f"no record of who applied `{label}`")
    elif appliers[-1] != bot:
        holds.append(f"`{label}` was applied by {plain(appliers[-1])}")
    return holds


# ---- self-test --------------------------------------------------------

_CANNED_CONFIG = {
    "schema": 1,
    "teams": {
        "docs-guild": "pulumi/docs-guild",
        "marketing": "pulumi/docs-marketing-review",
        "tools": "pulumi/docs-tools",
    },
    "bots": ["pulumi-bot"],
    "matrix": {
        "docs": {"mechanical": "docs-guild", "substantive": "docs-guild"},
        "blog": {"mechanical": "marketing", "substantive": "marketing"},
        "website": {"mechanical": "marketing", "substantive": "marketing"},
        "programs": {"mechanical": "docs-guild", "substantive": "docs-guild"},
        "infra": {"mechanical": "tools", "substantive": "tools"},
        "frontend": {"mechanical": "marketing", "substantive": "marketing"},
        "other": {"mechanical": "tools", "substantive": "tools"},
    },
    "staging_evidence": {"paths": ["infrastructure/", "Makefile", "scripts/run-pulumi.sh"]},
    "claims_overlay": {"add": "marketing"},
    "external_contributors": {"skip_gates": ["review-ran", "findings-answered"]},
    "sla": {
        "tools": {"business_days": 1, "escalate_to": "TODO-tools-lead"},
        "docs-guild": {"business_days": 3, "escalate_to": "TODO-owning-manager"},
        "marketing": {"business_days": 3, "escalate_to": "TODO-named-fallback"},
    },
    "author_staleness": {"warn_days": 14, "close_days": 21},
    "waive": {"label": "review:waived", "log_prefix": "pr-review/waives/"},
    "not_governed": {
        "authors": ["dependabot[bot]"],
        "generated_updates": {
            "author": "pulumi-bot",
            "label": "automation/merge",
            "pushers": ["pulumi-bot", "github-actions[bot]"],
            "lanes": [{"branch": "rbac-scopes/<run>", "workflow": "update-rbac-scopes.yml",
                       "paths": ["data/rbac_scopes.json"]}],
        },
    },
}


def self_test() -> int:
    import copy

    failures = []

    def check(name, cond):
        if not cond:
            failures.append(name)
            print(f"FAIL: {name}", file=sys.stderr)
        else:
            print(f"ok: {name}")

    config, errors, warnings = validate_raw(copy.deepcopy(_CANNED_CONFIG))
    check("canned config is valid", errors == [])
    check("canned config flags TODO escalate_to as warnings", len(warnings) == 3)

    # ---- real config on disk ------------------------------------------
    try:
        real = load_config(DEFAULT_CONFIG_PATH)
        check("real .github/review-routing.yml loads", True)
        check("real config names every escalation contact (no TODO warnings)", real.warnings == [])
        check("real config governs pulumi-bot content-review PRs",
              not_governed_reason(real, "pulumi-bot") is None
              and generated_update_lane(real, "pulumi-bot", {"automation/merge"}, "content-review/x") is None)
        check("real config has a lane for the CLI dev version bump",
              generated_update_lane(real, "pulumi-bot", {"automation/merge"}, "pulumi/50134216372-4474") is not None)
        check("real config does not govern Dependabot",
              not_governed_reason(real, "dependabot[bot]") is not None)
        check("real config does not govern Renovate",
              not_governed_reason(real, "pulumi-renovate[bot]") is not None)
        check("real config routes every subject to a team (no 'none' cells)",
              all(cell[ct] != "none" for cell in real.matrix.values() for ct in CHANGE_TYPES))
        check("real config lists every PR-opening bot",
              {"pulumi-bot", "workprentice[bot]"} <= set(real.bots))
        check("real config carries a stale_prs policy",
              real.stale_prs.get("close_days", 0) > 0 and bool(real.stale_prs.get("extended_label")))
    except RoutingConfigError as e:
        check(f"real .github/review-routing.yml loads ({e.errors})", False)

    # ---- resolve_lanes cases -------------------------------------------
    r = resolve_lanes(["content/docs/foo.md"], mechanical=True, claims=False, config=config)
    check("pure docs mechanical still routes to docs-guild", r.roles == {"docs-guild"})

    r = resolve_lanes(["content/docs/foo.md"], mechanical=False, claims=False, config=config)
    check("pure docs substantive -> docs-guild", r.roles == {"docs-guild"})

    r = resolve_lanes(
        ["content/docs/foo.md", "content/blog/bar/index.md"],
        mechanical=False, claims=False, config=config,
    )
    check("mixed docs+blog substantive -> both roles", r.roles == {"docs-guild", "marketing"})

    r = resolve_lanes(
        ["content/docs/foo.md", "scripts/build.py"],
        mechanical=False, claims=False, config=config,
    )
    check("mixed docs+infra -> tools + docs-guild", r.roles == {"docs-guild", "tools"})
    check("subject:infra alone does NOT imply staging evidence",
          r.staging_evidence_required is False)

    r = resolve_lanes(
        ["content/docs/foo.md", "scripts/run-pulumi.sh"],
        mechanical=False, claims=False, config=config,
    )
    check("a listed deploy script -> staging evidence required",
          r.staging_evidence_required is True)
    r = resolve_lanes(["infrastructure/index.ts"], mechanical=False, claims=False, config=config)
    check("a subtree pattern matches below itself", r.staging_evidence_required is True)

    r = resolve_lanes(["content/docs/foo.md"], mechanical=True, claims=True, config=config)
    check("claims overlay adds marketing", "marketing" in r.roles)
    check("claims overlay forces substantive", r.roles == {"docs-guild", "marketing"})

    r = resolve_lanes(["some/unknown/path.txt"], mechanical=False, claims=False, config=config)
    check("unclassifiable path routed as subject:other", r.subjects["some/unknown/path.txt"] == "other")
    check("subject:other substantive -> tools, no staging evidence",
          r.roles == {"tools"} and r.staging_evidence_required is False)
    r_mech = resolve_lanes(["some/unknown/path.txt"], mechanical=True, claims=False, config=config)
    check("subject:other mechanical -> tools too (mechanical never means nobody)",
          r_mech.roles == {"tools"})

    r = resolve_lanes(["layouts/partials/foo.html"], mechanical=False, claims=False, config=config)
    check("template -> subject:frontend -> marketing", r.roles == {"marketing"})
    check("frontend never requires staging evidence", r.staging_evidence_required is False)

    r = resolve_lanes([".github/workflows/ci.yml", ".claude/commands/x/SKILL.md"],
                      mechanical=False, claims=False, config=config)
    check("infra + other dedupes to tools alone", r.roles == {"tools"})

    # ---- staging evidence keys on path, not subject --------------------
    # The matcher's whole contract in three cases: `*` must not cross `/`,
    # a trailing `/` must reach the whole subtree, and an unlisted path in a
    # listed directory must stay off the gate.
    check("`scripts/*` style pattern does not cross a path segment",
          not requires_staging_evidence(config, "scripts/redirects/general.txt"))
    check("exact-path pattern matches exactly",
          requires_staging_evidence(config, "scripts/run-pulumi.sh")
          and not requires_staging_evidence(config, "scripts/run-pulumi.sh.bak"))
    check("subtree pattern does not match the bare directory name",
          not requires_staging_evidence(config, "infrastructure"))

    real_paths = {
        # PR #21698: domain:infra, but a redirect line cannot change the deploy.
        "scripts/redirects/general-broken-links-redirects.txt": False,
        "scripts/review-v3/sentinel.py": False,
        "scripts/lint/lint-markdown.js": False,
        ".github/workflows/blog-review-index.yml": False,
        "content/blog/foo/index.md": False,
        # A build script the deploy DOES run — and so does every PR's own
        # preview build, which is why it came off the gate on 2026-09-18.
        "scripts/search/main.js": False,
        "scripts/build-site.sh": False,
        "package.json": False,
        # What a preview cannot prove: the apply, and the chain into it.
        "infrastructure/index.ts": True,
        "scripts/run-pulumi.sh": True,
        "Makefile": True,
        "scripts/ci-push.sh": True,
        "scripts/await-in-progress.js": True,
        ".github/workflows/testing-build-and-deploy.yml": True,
    }
    try:
        for path, want in real_paths.items():
            check(f"real config: staging {'required' if want else 'not required'} for {path}",
                  requires_staging_evidence(real, path) is want)
    except NameError:  # real config failed to load; already reported above
        pass

    bad = copy.deepcopy(_CANNED_CONFIG)
    del bad["staging_evidence"]
    _, errs, _ = validate_raw(bad)
    check("staging_evidence is required, not optional",
          any("staging_evidence must be a mapping" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["staging_evidence"] = {"paths": []}
    _, errs, _ = validate_raw(bad)
    check("staging_evidence.paths must be non-empty",
          any("staging_evidence.paths must be a non-empty list" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["staging_evidence"] = {"paths": ["/infrastructure/"]}
    _, errs, _ = validate_raw(bad)
    check("staging_evidence.paths rejects a leading slash",
          any("repo-root-relative" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["matrix"]["infra"]["staging_evidence"] = "required"
    _, errs, _ = validate_raw(bad)
    check("the retired matrix cell key now fails closed",
          any("unknown key 'staging_evidence'" in e for e in errs))

    check("not_governed: dependabot by author",
          not_governed_reason(config, "dependabot[bot]") is not None)
    check("not_governed: pulumi-bot is never exempt by author alone",
          not_governed_reason(config, "pulumi-bot") is None)
    check("generated update: a lane needs the author, the label and the branch",
          generated_update_lane(config, "pulumi-bot", {"automation/merge"}, "rbac-scopes/1-2") is not None
          and generated_update_lane(config, "pulumi-bot", set(), "rbac-scopes/1-2") is None
          and generated_update_lane(config, "someone", {"automation/merge"}, "rbac-scopes/1-2") is None
          and generated_update_lane(config, "pulumi-bot", {"automation/merge"}, "rbac-scopes/mine") is None)
    check("every subject/change-type pair resolves to at least one role",
          all(resolve_lanes([path], mechanical=m, claims=False, config=config).roles
              for m in (True, False)
              for path in ("content/docs/a.md", "content/blog/b/index.md",
                           "content/nav/c.md", "static/programs/d/index.ts",
                           "scripts/e.sh", "layouts/f.html", "zzz-unknown.txt")))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["not_governed"] = {"authors": "dependabot[bot]"}
    _, errs, _ = validate_raw(bad)
    check("not_governed.authors must be a list", any("not_governed.authors" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["surprise_section"] = {"authors": ["pulumi-bot"]}
    _, errs, _ = validate_raw(bad)
    check("a retired/unknown top-level section is rejected",
          any("unknown key 'surprise_section'" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["auto_approve"] = {"authors": ["pulumi-bot"]}
    _, errs, _ = validate_raw(bad)
    check("the retired auto_approve section now fails closed",
          any("unknown key 'auto_approve'" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["matrix"]["docs"]["mechanical"] = "none"
    _, errs, _ = validate_raw(bad)
    check("a 'none' matrix cell is rejected",
          any("matrix.docs.mechanical is 'none'" in e for e in errs))

    ok_cfg = copy.deepcopy(_CANNED_CONFIG)
    del ok_cfg["not_governed"]
    cfg2, errs, _ = validate_raw(ok_cfg)
    check("not_governed is optional", errs == [] and cfg2.not_governed == {})

    # ---- retired approver-gate keys -------------------------------------
    for key in RETIRED_TOP_LEVEL_KEYS:
        bad = copy.deepcopy(_CANNED_CONFIG)
        bad[key] = {}
        _, errs, _ = validate_raw(bad)
        check(f"the retired {key} section fails closed with a reason",
              any(f"unknown key {key!r} (removed:" in e for e in errs))

    # ---- validation failure modes ---------------------------------------
    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["nope"] = True
    _, errs, _ = validate_raw(bad)
    check("unknown top-level key rejected", any("unknown key" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["schema"] = 2
    _, errs, _ = validate_raw(bad)
    check("schema != 1 rejected", any("schema must be 1" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["matrix"]["docs"]["substantive"] = "ghostwriters"
    _, errs, _ = validate_raw(bad)
    check("matrix role absent from teams rejected", any("unknown role" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    del bad["matrix"]["infra"]
    _, errs, _ = validate_raw(bad)
    check("missing subject rejected", any("missing required subject 'infra'" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    del bad["sla"]["tools"]
    _, errs, _ = validate_raw(bad)
    check("missing sla entry for matrix role rejected", any("sla is missing entry" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["teams"]["tools"] = "not-a-slug"
    _, errs, _ = validate_raw(bad)
    check("malformed team slug rejected", any("not a valid 'org/slug'" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["sla"]["tools"]["business_days"] = 0
    _, errs, _ = validate_raw(bad)
    check("non-positive business_days rejected", any("business_days must be a positive" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["author_staleness"] = {"warn_days": 21, "close_days": 14}
    _, errs, _ = validate_raw(bad)
    check("warn_days >= close_days rejected", any("must be less than" in e for e in errs))

    ok_stale = {"close_days": 30, "notice_days": 7, "extended_label": "review:long-running",
                "extended_close_days": 90}
    good = copy.deepcopy(_CANNED_CONFIG)
    good["stale_prs"] = dict(ok_stale)
    cfg, errs, _ = validate_raw(good)
    check("valid stale_prs accepted", errs == [] and cfg.stale_prs["close_days"] == 30)
    check("absent stale_prs is empty", config.stale_prs == {})

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["stale_prs"] = {**ok_stale, "extended_close_days": 30}
    _, errs, _ = validate_raw(bad)
    check("stale_prs extended window <= base window rejected",
          any("extended_close_days" in e and "greater" in e for e in errs))

    bad = copy.deepcopy(_CANNED_CONFIG)
    bad["stale_prs"] = {**ok_stale, "notice_days": 30}
    _, errs, _ = validate_raw(bad)
    check("stale_prs notice_days >= close_days rejected",
          any("stale_prs.notice_days" in e for e in errs))

    if failures:
        print(f"\n{len(failures)} failure(s)", file=sys.stderr)
        return 1
    print("\nall routing self-tests passed")
    return 0


# ---- CLI ----------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Lane-routing config loader and resolver.")
    parser.add_argument("--self-test", action="store_true", help="run built-in smoke checks")
    sub = parser.add_subparsers(dest="command")

    p_validate = sub.add_parser("validate", help="validate a routing config")
    p_validate.add_argument("--config", default=str(DEFAULT_CONFIG_PATH))

    p_resolve = sub.add_parser("resolve", help="resolve required roles for changed paths")
    p_resolve.add_argument("--config", required=True)
    p_resolve.add_argument("--mechanical", choices=("true", "false"), required=True)
    p_resolve.add_argument("--claims", choices=("true", "false"), required=True)
    p_resolve.add_argument("paths", nargs="*")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.self_test:
        return self_test()

    if args.command == "validate":
        try:
            config = load_config(args.config)
        except RoutingConfigError as e:
            for msg in e.errors:
                print(f"routing: {msg}", file=sys.stderr)
            return 1
        for msg in config.warnings:
            print(f"routing: warning: {msg}", file=sys.stderr)
        print(f"routing: {args.config} is valid")
        return 0

    if args.command == "resolve":
        try:
            config = load_config(args.config)
        except RoutingConfigError as e:
            for msg in e.errors:
                print(f"routing: {msg}", file=sys.stderr)
            return 1
        resolution = resolve_lanes(
            args.paths,
            mechanical=args.mechanical == "true",
            claims=args.claims == "true",
            config=config,
        )
        json.dump(resolution.to_json(), sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0

    parser.error("pass a command (validate, resolve) or --self-test")
    return 2


if __name__ == "__main__":
    sys.exit(main())
