---
title_tag: "GitLab Integration | Version Control"
meta_desc: Connect GitLab groups to Pulumi Cloud for merge request previews, push-to-deploy, review stacks, commit statuses, and automated deployments.
title: GitLab
h1: GitLab
menu:
    integrations:
        name: GitLab
        parent: integrations-version-control
        weight: 2
aliases:
- /docs/version-control/gitlab/
- /docs/integrations/gitlab/
- /docs/iac/integrations/gitlab-app/
- /docs/iac/guides/continuous-delivery/gitlab-app/
- /docs/iac/using-pulumi/continuous-delivery/gitlab-app/
- /docs/guides/continuous-delivery/gitlab-app/
- /docs/using-pulumi/continuous-delivery/gitlab-app/
- /docs/iac/packages-and-automation/continuous-delivery/gitlab-app/
---

Pulumi Cloud integrates with GitLab to post merge request previews, deploy infrastructure on push, create ephemeral review stacks, and report commit statuses. Once configured, the integration automatically registers webhooks on your GitLab group and manages authentication for you.

{{% notes type="info" %}}
This page covers the GitLab deployments integration. Backing a Pulumi organization's *membership* with a GitLab group is a separate feature. See [Identity providers](/docs/administration/concepts/identity-providers/#gitlab).
{{% /notes %}}

## Installation and configuration

{{% notes type="info" %}}
To set up the GitLab integration, you must be an org admin in Pulumi Cloud and have Owner access (for Group Access Token auth) or Reporter+ access (for User OAuth Token auth) in the target GitLab group.
{{% /notes %}}

1. [Sign in to your Pulumi account.](https://app.pulumi.com/signin)
1. Navigate to **Settings** > **Version control**.
1. Select **Add account** and choose **GitLab**, then follow the prompts to authorize with GitLab.
1. Select the GitLab group you want to integrate with and configure your [integration settings](#integration-settings).

Pulumi automatically registers a group-level webhook on your GitLab group. No manual webhook or pipeline configuration is required.

### Authentication methods

Pulumi supports two authentication methods depending on your GitLab plan:

- **Group Access Token** (recommended, Premium/Ultimate): Pulumi auto-provisions a token named "Pulumi App Integration for org: {orgName}" with `api` scope and Owner access level. Tokens expire after 1 year and auto-rotate 6 months before expiration.
- **User OAuth Token** (all plans including Free): Uses the logged-in user's GitLab OAuth token with `api` and `read_user` scopes. Refresh tokens handle expiry automatically.

If the selected group does not support Group Access Tokens, Pulumi Cloud prompts you to use your personal GitLab account for organization authentication instead.

### Individual user setup

Separately from the org-level integration, individual users can complete a 3-step OAuth flow under **Settings** > **Version control** to grant Pulumi access to their GitLab account. The integration card shows your status: "Individual access is authorized for this account" once you've connected, or "Individual access is recommended for this account" with an **Add Individual Account** button if you haven't.

Individual access lets Pulumi create repositories on your behalf — for example, cloning project templates into a new repository or letting [Neo](/docs/ai/) create a repository for you. It does not create webhooks. The org-level integration continues to handle merge request comments and deployments regardless of whether you grant individual access.

{{% notes type="info" %}}
To remove your individual identity, select your identity on the integration card and choose **Remove Identity**.
{{% /notes %}}

## Integration settings

After creating an integration, you can configure merge request behavior. Toggle these settings per integration:

| Setting | Default | Description |
|---|---|---|
| Merge request comments | Enabled | Post deployment status and resource changes as comments on GitLab merge requests |
| Detailed diff for merge request comments | Enabled | Show property-level before/after diffs for changed resources in merge request comments |

To delete an integration, select **Delete Integration** on the integration card. This removes the webhook from your GitLab group and disconnects all stacks using that integration.

## Capabilities

### Merge request comments

Pulumi automatically posts comments on merge requests with the results of any stack changes. This includes a summary of how many resources were created, updated, or deleted, with a link to the full details in [Pulumi Cloud](https://app.pulumi.com/signin). When enabled, comments also include a collapsible detailed diff.

Comments are idempotent: updates to the same stack edit the existing comment rather than creating a new one. Draft and WIP merge requests are treated identically to regular merge requests.

For [review stacks](#review-stacks), comments show the review stack status and outputs instead of a standard preview summary.

These comments come from Pulumi Deployments. [Neo code reviews](/docs/ai/concepts/neo/code-reviews/), which analyze a pull request and leave inline feedback, are available on GitHub only — Neo does not comment on GitLab merge requests.

### Commit status checks

Pulumi posts commit status checks to GitLab for merge request deployments. Statuses map to GitLab's `pending`, `running`, `success`, and `failed` states and include a link back to the deployment in Pulumi Cloud. Push-to-deploy runs do not post a commit status.

### Push-to-deploy

Push-to-deploy automatically runs `pulumi up` when a commit is pushed to a configured branch, most commonly the default branch. Enable this under **Stack** > **Settings** > **Deploy** by toggling **Deploy on push**. See the [push-to-deploy documentation](/docs/deployments/concepts/triggers/#push-to-deploy) for setup instructions.

You can use path filters to limit deployments to commits that change files matching specific glob patterns (e.g., `infrastructure/**`).

You can also deploy on git tag pushes — for example, on every `v*` release tag — using [tag triggers](/docs/deployments/concepts/settings/tag-filtering/).

{{% notes type="warning" %}}
GitLab integrations created before tag triggers were introduced did not subscribe to GitLab's **Tag push events** webhook, so they will not receive tag pushes until that event is enabled. You don't need to re-create the integration — instead, edit the existing group webhook in GitLab under **Settings** > **Webhooks**, open the Pulumi webhook (the `https://api.pulumi.com/workflow/gitlab` endpoint), and enable **Tag push events**. Re-creating the integration also works, since new integrations subscribe to tag push events automatically.
{{% /notes %}}

### Review stacks

[Review stacks](/docs/deployments/concepts/review-stacks/) are ephemeral cloud environments created automatically every time a merge request is opened, powered by Pulumi Deployments. Open a merge request, and Pulumi Deployments stands up a stack with your changes and posts a merge request comment with the outputs. Merge or close the merge request, and Pulumi Deployments destroys the stack and frees the associated resources.

Review stacks follow the naming convention `pr-{group}-{project}-{mr-iid}` (for example, group `acme/infra` with merge request #42 produces stack `pr-acme-infra-42`). Configuration is copied from the template stack via `pulumi config cp`, and stacks are automatically deleted after the destroy completes.

To enable review stacks, toggle **Pull request template** under **Stack** > **Settings** > **Deploy** on the stack you want to use as a template.

### Environment variables

Pulumi injects the following environment variables during GitLab-triggered deployments:

| Variable | Set when | Value |
|---|---|---|
| `PULUMI_CI_BRANCH_NAME` | Push, merge request, and tag push events | Branch name, or `refs/tags/<tag>` for a tag push |
| `PULUMI_PR_NUMBER` | Merge request events | Merge request IID (number) |
| `PULUMI_CI_PULL_REQUEST_SHA` | Merge request events | Full commit SHA |
| `PULUMI_CI_TAG_NAME` | Tag push events | The pushed tag |

On a tag push, `PULUMI_CI_BRANCH_NAME` carries `refs/tags/<tag>` rather than a branch name, because the deployment runner clones by commit SHA and the resulting detached `HEAD` gives the Pulumi engine no branch to read. Use `PULUMI_CI_TAG_NAME` when you need the tag on its own.

## New project wizard

The [New Project Wizard](/docs/idp/concepts/new-project-wizard/) supports GitLab as a VCS provider. When the GitLab integration is configured and you have a GitLab OAuth token, you can:

- Create new GitLab projects in your integrated group (created as private with a README)
- Select an existing GitLab repository and branch
- Choose any deployment method: CLI, Pulumi Deployments (no-code), or Pulumi Deployments (VCS-backed)

When using the VCS-backed deployment method, the wizard configures deploy-on-push, merge request previews, and review stacks automatically. If a template URL contains `gitlab.com`, GitLab is auto-selected as the VCS provider.

Organizations can register GitLab repositories as template sources. Pulumi scans registered repositories for subdirectories containing a `Pulumi.yaml` file, and each subdirectory becomes a selectable template. Private repositories are authenticated automatically via the integration's token.

## CI integration

The Pulumi GitLab integration posts results back to GitLab regardless of which CI/CD system triggers the run. You can also run Pulumi commands directly in GitLab CI/CD pipelines. See the [GitLab CI guide](/docs/iac/operations/continuous-delivery/gitlab-ci/) for setup instructions and example pipeline configurations.

## OIDC authentication

Use GitLab CI's built-in OIDC tokens to authenticate with Pulumi Cloud without storing long-lived credentials as CI variables. See [Configuring OpenID Connect for GitLab](/docs/administration/guides/oidc-issuers/gitlab/) for configuration details.

## Template sources

Use GitLab repositories as template sources for [Pulumi IDP](/docs/idp/concepts/organization-templates/). Your teams can reference GitLab-hosted Pulumi templates when creating new projects through the developer portal. For details on registering template repositories, see [New project wizard](#new-project-wizard).

## Troubleshooting

### Merge request comments not appearing

If comments aren't appearing on your merge requests, verify that:

1. In the [Pulumi Cloud console](https://app.pulumi.com), the GitLab integration is connected and shows a valid status under **Settings** > **Version control**.
1. In the GitLab console, the webhook exists on your GitLab group. Navigate to your group's **Settings** > **Webhooks** and look for the `https://api.pulumi.com/workflow/gitlab` endpoint.
1. In the Pulumi Cloud console, the stack is associated with the correct GitLab repository and branch.

### Integration shows as disconnected

If the integration card shows an invalid or disconnected status, [delete the integration](#integration-settings) and re-create it by following the [installation steps](#installation-and-configuration).

### Deployments not triggering

If deployments aren't triggering on push or merge request events:

1. Verify deployment settings are enabled under **Stack** > **Settings** > **Deploy**.
1. Check that the branch matches your configured deployment branch.
1. If using path filters, confirm that the changed files match your glob patterns.

## Learn more

- [Identity providers](/docs/administration/concepts/identity-providers/#gitlab) — backing your Pulumi organization's membership with a GitLab group.
- [Pulumi Deployments](/docs/deployments/concepts/) — the deployment engine this integration triggers.
- [Version control integrations](/docs/integrations/version-control/) — the same capabilities on GitHub, Bitbucket, and Azure DevOps.
