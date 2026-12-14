---
user-invocable: false
description: Renovate dependency PRs - labels, groups and handling
---

# Dependency update PRs

Renovate (`pulumi-renovate[bot]`) opens every dependency PR here, configured by `renovate.json5`. Nothing automerges: a person approves and merges each one once CI is green. Majors don't open at all until someone ticks them on the Dependency Dashboard issue.

## Labels

- `dependencies` - every Renovate PR
- `deps-security-patch` - a vulnerability fix from GitHub's alerts; prioritize it
- `deps-lambda-edge-risk` - the "Lambda@Edge bundle dependencies" group (bundlers, `-loader` and `-webpack-plugin` packages, `@pulumi/aws`, `@pulumi/pulumi`, `@aws-sdk/*`), which can push the Lambda@Edge bundle (an origin-request function) past its 50 MB package limit

## What CI does and doesn't run

`pull-request.yml` skips the preview deploy and its tests for Renovate PRs, so the PR's dependency code never runs with AWS credentials. The required "Install deps and build site" check passes on a green build alone. `staging-deploy-auto.yml` skips them too. When a PR needs a deployed check (a Hugo bump, a `deps-lambda-edge-risk` group), a maintainer comments `/deploy-staging` after reading the diff.

## Handling

1. **Evaluate** - build and spot-check (the testing checklist lives in `pr-review:references:action-menus`).
1. **Approve and merge** once CI is green.

Adjustments:

- `deps-security-patch` - evaluate and merge promptly, ahead of the monthly batch.
- `deps-lambda-edge-risk` - before merging, verify the Lambda@Edge function size against the 50 MB origin-request package limit and confirm a staging deploy succeeds. See the Infrastructure Change Review section of `BUILD-AND-DEPLOY.md`. `@pulumi/aws` and `@pulumi/pulumi` also live in `infrastructure/versioned-docs`, which is never bundled, so a group that only touches that project needs no bundle check.
- **Hugo** - Hugo is 0.x and can change rendered output with only build warnings. Run `/deploy-staging` and compare a few pages before merging.

Never push to a Renovate branch: Renovate rebases it and drops the edit. To change what it proposes, edit `renovate.json5`.
