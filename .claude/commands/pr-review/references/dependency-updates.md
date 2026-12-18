---
user-invocable: false
description: Renovate dependency PRs - labels, groups and handling
---

# Dependency update PRs

Renovate (`pulumi-renovate[bot]`) opens every dependency PR here, configured by `renovate.json5`. Minor, patch and digest updates, security fixes and lock file maintenance automerge once the required checks pass; `pulumi-renovate-approve` approves them. A person merges majors, the GitHub Actions group, Hugo bumps and the Lambda@Edge group, except when the change is a security fix: the "security fixes" PR always automerges. A Renovate PR left open with automerge on means its checks failed.

## Labels

- `dependencies` - every Renovate PR
- `deps-security-patch` - a vulnerability fix from GitHub's alerts; prioritize it
- `deps-lambda-edge-risk` - the "Lambda@Edge bundle dependencies" group (`@pulumi/aws`, `@pulumi/pulumi`, `@aws-sdk/*` and bundlers in `infrastructure/package.json` only), which can push the Lambda@Edge bundle (an origin-request function) past its 50 MB package limit

## What CI does and doesn't run

`pull-request.yml` skips the preview deploy and its tests for Renovate PRs, so the PR's dependency code never runs with AWS credentials. The required "Install deps and build site" check passes on a green build alone. `staging-deploy-auto.yml` skips them too. When a PR needs a deployed check (a Hugo bump, a `deps-lambda-edge-risk` group), a maintainer comments `/deploy-staging` after reading the diff.

## Handling

1. **Evaluate** - build and spot-check (the testing checklist lives in `pr-review:references:action-menus`).
1. **Approve and merge** once CI is green, for the groups that don't automerge. For a failed automerge PR, fix the breakage on the branch or close it.

Adjustments:

- `deps-lambda-edge-risk` - before merging, verify the Lambda@Edge function size against the 50 MB origin-request package limit and confirm a staging deploy succeeds. See the Infrastructure Change Review section of `BUILD-AND-DEPLOY.md`.
- **Hugo** - Hugo is 0.x and can change rendered output with only build warnings. Run `/deploy-staging` and compare a few pages before merging.

Never push to a Renovate branch: Renovate rebases it and drops the edit. To change what it proposes, edit `renovate.json5`.
