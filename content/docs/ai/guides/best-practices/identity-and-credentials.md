---
title_tag: Identity and credentials for agents | Pulumi Docs
meta_desc: Give each agent its own identity, use short-lived credentials from OIDC and Pulumi ESC, and keep secrets out of model context.
title: Identity and credentials
h1: Identity and credentials for agents
menu:
  ai:
    name: Identity and credentials
    parent: ai-best-practices
    identifier: ai-best-practices-identity
    weight: 10
aliases: []
---

An agent acts with whatever identity and credentials you give it. Pulumi Cloud checks everything the agent does against that identity's permissions, and the audit log attributes the action to it. Choose that identity deliberately for each kind of agent, and give the agent credentials that expire.

## Give each agent its own identity

If an agent uses a person's identity, such as through a token that person owns, it gets all of that person's access, and its actions show up in the audit log under their name. With an identity of its own, you can scope the agent's access, pick out its actions in the audit log, and revoke it without affecting anyone else.

How you do that depends on the kind of agent:

| Agent | Identity it uses |
| --- | --- |
| A Pulumi Agent your team creates | Its own identity, with the Pulumi Cloud role you select in its **Role** field. The default is **Reader**. |
| Neo | By default, the account that starts the task. In the console, that's the signed-in user. For the API, it's the token's owner or the organization's service account. See [Identity](/docs/ai/agents/permissions/#execution-identity-per-surface) for every entry point. |
| A third-party coding agent or custom harness | The credential you give it: a personal token, an organization token, a team token, or a token from an OIDC exchange. |

For Neo, the starting account's role sets the ceiling on what a task can do. To block Pulumi Cloud writes for a task, choose [**Read-only** mode](/docs/ai/agents/permissions/#the-core-invariant). For a harness, the sections below describe the identities to choose from.

{{% notes type="info" %}}
[Agent accounts](/docs/administration/concepts/agent-accounts/) let a coding agent start using Pulumi Cloud before a person has an account. They're ephemeral individual accounts with one owner, write access for 72 hours, and a 30-day window to claim them. They're meant for getting started. To operate an organization's infrastructure, use the identities described on this page.
{{% /notes %}}

## Prefer OIDC token exchange for a harness

When your harness runs on a service that issues OIDC tokens, such as GitHub Actions, GitLab CI, Amazon EKS, or Google Kubernetes Engine, let it exchange its own short-lived ID token for a short-lived Pulumi access token. That way, you don't have to store a long-lived Pulumi token anywhere.

1. [Register the service as an OIDC issuer](/docs/administration/guides/oidc-issuers/) in your organization.
1. Add an allow policy that names the kind of token to issue. A new issuer starts with no allow policies, so nothing can exchange tokens until you add one.
1. Have the harness exchange its ID token with `pulumi login --oidc-token`.

Write the policy as narrowly as you can:

- Check both the audience and the subject. A policy that checks only `aud` accepts any workload on the issuer that can request that audience. Pin `sub` to your own organization, repository, branch, environment, or service account.
- Issue the narrowest token type that works. Prefer a team token scoped to a team with only the permissions the agent needs over an organization token.
- Keep the issuer's maximum expiration close to the longest job the agent runs. The default is 25 hours, and a token lasts two hours unless the workload requests a different lifetime.
- Use deny policies for exceptions. Deny always takes precedence over allow.

See [OIDC issuers](/docs/administration/concepts/oidc-issuers/) for how token exchange works.

## Use a team token when OIDC isn't available

{{< pulumi-cloud "teams" />}}

If your harness runs somewhere that can't issue an OIDC token, give it a machine token. Don't use a personal access token, because it carries every organization membership, team membership, and role assignment of the person who created it.

[Team tokens](/docs/administration/concepts/access-tokens/#team-access-tokens) authenticate as the team's service principal, and the team's roles and access decide what they can do. [Organization tokens](/docs/administration/concepts/access-tokens/#creating-an-organization-access-token) authenticate as the organization and are available in {{< pulumi-cloud-editions "org-team-access-tokens" >}}. To keep agents apart:

- Create one token per agent and name it for the agent. A token's name is unique across all organization and team tokens in the organization, and it appears in audit log events alongside the actor.
- Create separate teams when agents need different access. A team token's permissions are the union of the roles and entity access assigned to its team, evaluated on each request.
- Set an expiration on every token. You can assign up to two years, and organization administrators can make expiration mandatory with an [access token expiry policy](/docs/administration/concepts/access-tokens/#access-token-expiry-policy).

Creating or deleting an organization token requires a user credential, and the request fails if you make it with an organization or team token. Make sure there's a person who can delete an agent's token without the agent's help.

## Hand off stacks the agent creates

When a token creates a stack, it automatically gets Stack Admin on that stack, and the grant persists after the token is deleted. An agent that creates a lot of stacks ends up with administrative access to all of them. To prevent that, transfer ownership of each stack the agent creates to a break-glass user. See [Hand off ownership of stacks your automation creates](/docs/administration/guides/least-privilege/#hand-off-ownership-of-stacks-your-automation-creates).

## Supply cloud credentials from Pulumi ESC

Prefer short-lived cloud credentials issued on demand over long-lived keys. [ESC login providers](/docs/esc/providers/login/) exchange an OIDC token for temporary credentials from AWS, Azure, Google Cloud, and other providers when an environment is opened.

To open an environment, the agent's role needs `environment:open` on it; permission to read the environment's definition isn't enough. The credentials that ESC returns decide what the agent can do in the cloud account, so scope them to the work.

### Scope environments to an agent and a tier

Give each agent its own environment, or one per tier of stack. If it shares an environment with people or other agents, its access is as broad as everyone else's, and it's hard to revoke one without the other. The [ESC environment patterns](/docs/idp/guides/best-practices/patterns/one-esc-environment-per-lifecycle-stage/) show ways to split environments.

### Require approval to open sensitive environments

{{< pulumi-cloud "esc-change-requests" />}}

[Open approvals](/docs/esc/concepts/approvals/#open-approvals) require someone to sign off before an environment can be opened. The request states a reason and a duration, designated reviewers approve it, and access lasts for the approved window. You use a ruleset to decide who can review, how many approvals are needed, and whether people can approve their own requests. For environments in your most sensitive tier, require approvals and prevent self-approval.

### Keep secrets out of model context

An agent's task can access any secrets you supply through ESC, and those secrets can reach the model if a command prints them. Some protections exist today, but they're limited:

- Pulumi Agents are instructed not to run secret-revealing commands such as `pulumi env open` and `pulumi env get --show-secrets`. That's only an instruction, though, and nothing enforces it.
- Pulumi replaces recognized credential patterns in task events with `[REDACTED]` before it stores them, but it can't detect every secret.
- In a [`pulumi neo` terminal session](/docs/ai/concepts/neo/neo-in-the-cli/#what-local-execution-unlocks), the agent declines a local command or file write whose arguments contain a recognized credential.
- [MCP integration credentials](/docs/ai/integrations/external-mcp-servers/) are supplied to the integration without being exposed to the model.

In your own harness, reference credentials through environment variables, keep literal values out of prompts, files, and command arguments, and scope what the agent's identity can decrypt. Store credentials in ESC or through an [integration setup](/docs/ai/agents/integrations/), and never put them in task messages or instructions.

## Next steps

- [Permissions and approvals](/docs/ai/agents/permissions/) for roles, approval modes, and identity per entry point
- [Least privilege](/docs/administration/guides/least-privilege/) across IaC, ESC, and CI/CD
- [The change path](/docs/ai/guides/best-practices/change-path/)
