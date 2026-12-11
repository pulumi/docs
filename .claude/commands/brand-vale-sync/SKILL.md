---
name: brand-vale-sync
description: Weekly drift check of the offline Vale mirror (styles/Pulumi/) against the Pulumi brand guide served by the brand MCP server, with deprecated/retired terms as the priority. Opens a PR (ready for review when validation passes) only when the mirror has fallen behind; a clean run changes nothing and opens no PR. Invoked by the brand-style-sync workflow; also user-invocable for an on-demand check.
---

# Brand → Vale sync review

The Vale rules under `styles/Pulumi/` are an **offline mirror** of the
mechanically enforceable subset of the Pulumi brand guide. The brand guide —
served by the **`pulumi-brand` MCP server** (`https://brand.pulumi.com/mcp`) —
is the source of truth; the mirror only follows. Your job: detect where the
mirror has drifted behind the guide, and open a PR that catches it up.

**If the brand MCP server is unreachable, stop and fail loudly.** Do not
guess at the guide's contents from memory or from cached prose in this repo —
a sync against a hallucinated source is worse than no sync.

## Scope

`styles/Pulumi/BRAND-SYNC.yaml` is the manifest: it maps each mirrored Vale
rule to the brand section and subsection it tracks, and records `last_synced`
(the date of the last sync that changed the mirror).
Rules **not** listed there (AI-drafting tells, Hugo mechanics, repo
conventions) are repo-owned — never "sync" them against the guide, and never
edit the brand guide side of anything (that's `pulumi/marketing-web`).

## Process

1. **Load the manifest** (`styles/Pulumi/BRAND-SYNC.yaml`).
1. **Pull each brand section it references** via the MCP server:
   `get_guidelines({section: "terminology"})`, `writing-style`, and `voice`.
1. **Compare, rule by rule.** For each manifest entry, read the Vale rule file
   and check the guide content it mirrors. You are looking for:
   - **Retired terms the mirror doesn't know** — a row in the terminology
     section's "Retired and disallowed names" table with no corresponding
     entry in `Substitutions.yml` (replacement right in every context),
     `RetiredNames.yml` (replacement usually right, message hedges), or
     `DeprecatedProductNames.yml` (no single fixed replacement) — nor an entry
     in the "Intentionally unmirrored" block at the top of `BRAND-SYNC.yaml`,
     which records the rows that deliberately have no rule and why. Check all
     four before reporting a gap. This is the highest-value check: renamed
     products rot fastest.
   - **Renamed or re-cased canonical names** — a "Product names" row that
     `Nomenclature.yml` mis-canonicalizes or misses.
   - **Mirror entries the guide no longer supports** — a swap or token whose
     brand rule was changed or dropped. Flag these for removal.
   - **Stale rule `message:`/`link:` text** that misquotes the guide.
1. **Judge before you write.** The mirror is deliberately narrower than the
   guide: only near-zero-false-positive, mechanically checkable rules belong
   in it (see the admission criteria in
   `.claude/commands/docs-review/scripts/vale-deterministic-fixes.yaml`).
   A guide rule with no safe regex (e.g. "runtime code" → "function
   serialization", where *runtime* has too many live meanings) is **correctly
   absent** — note it in the PR body as intentionally unmirrored rather than
   forcing a noisy rule. When adding a retired name, decide the tier:
   - single fixed replacement, right in every context → `Substitutions.yml`
     (auto-fixable, blocker)
   - replacement usually right, but the guide's carve-outs apply (historical
     prose, or a name mapping to more than one current term) →
     `RetiredNames.yml` (auto-fixable, blocker; the message asks the reader to
     confirm the swap fits the sentence)
   - no single fixed replacement → `DeprecatedProductNames.yml` (flag-only,
     blocker)
   - no safe regex at all → leave unmirrored and note it in the PR body

   All four tiers block. The tier decides how much the message hedges, not
   whether the finding may ship — `BRAND-SYNC.yaml` carries the same rule.
1. **Validate.** Run Vale (`make lint-prose ARGS=<a couple of touched content
   files>` or `vale` on a scratch fixture under `/tmp`, never in the repo, exercising each new/changed token,
   positive and negative cases) to prove the rules compile and match as
   intended. Run `make lint`.
1. **Report.**
   - **Drift found:** update the rule files and `BRAND-SYNC.yaml`
     (`last_synced` + any mapping changes), and open a PR titled
     `vale: sync brand-guide mirror (<date>)`. The body must list every
     change as *guide says X → mirror said Y → now Z*, plus the
     intentionally-unmirrored notes.
   - **No drift:** change nothing. Don't bump `last_synced`, don't create a
     branch, don't commit, and don't open or update a PR -- a weekly
     date-bump PR is pure review noise. Report "in sync" (in CI, that's the
     run log; interactively, tell the user) with a one-line note per checked
     section, and stop. If a sync PR is already open, leave it alone.
   - **Ready vs. draft:** open the PR ready for review when validation
     passes, and as a draft only when it fails (say what failed in the
     body). A draft requests no review team and gets no pre-merge review,
     so it sits unnoticed. Tier placement (blocker vs. advisory) is still a
     human call, and the required approval from a review team is where it
     gets made.
   - Never push to `master` directly.
   - **In CI** (the brand-style-sync workflow) you have no write access.
     Commit to the branch the workflow prompt names, write the PR body to
     `.brand-sync-pr.md` and `pass` or `fail` to `.brand-sync-validation`;
     the workflow pushes, then opens the PR (ready on `pass`, draft
     otherwise) or updates the open sync PR's body.
