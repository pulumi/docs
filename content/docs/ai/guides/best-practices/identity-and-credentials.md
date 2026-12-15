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

An agent acts with whatever identity and credentials you give it. Everything it does in Pulumi Cloud is checked against that identity's permissions, and the audit log attributes the action to it. This page covers how to choose that identity for each kind of agent and how to supply credentials that expire.

## Give each agent its own identity

If an agent uses a person's identity, it has that person's access, and audit entries show the person. A user-owned token gives the agent the token owner's access. Give the agent an identity of its own, so you can scope its access, tell its actions apart in the audit log, and revoke it without affecting anyone else.

How you do that depends on the kind of agent:

| Agent | Identity it uses |
| --- | --- |
| A Pulumi Agent your team creates | Its own identity, with the Pulumi Cloud role you select in its **Role** field. The default is **Reader**. |
| Neo | By default, the account that starts the task. In the console that is the signed-in user, and for the API it is the token's owner or the organization's service account. See [Identity](/docs/ai/agents/permissions/#execution-identity-per-surface) for every entry point. |
| A third-party coding agent or custom harness | The credential you give it: a personal token, an organization token, a team token, or a token from an OIDC exchange. |

For Neo, the starting account's role sets the ceiling on what a task can do. To block Pulumi Cloud writes for a task, choose [**Read-only** mode](/docs/ai/agents/permissions/#the-core-invariant). For a harness, the sections below describe the identities to choose from.

{{% notes type="info" %}}
[Agent accounts](/docs/administration/concepts/agent-accounts/) let a coding agent start using Pulumi Cloud before a person has an account. They are ephemeral individual accounts with one owner, write access for 72 hours, and a 30-day window to claim them. They suit first use, not operating an organization's infrastructure. For that, use the identities described on this page.
{{% /notes %}}

## Prefer OIDC token exchange for a harness

When your harness runs on a service that issues OIDC tokens, such as GitHub Actions, GitLab CI, Amazon EKS, or Google Kubernetes Engine, let it exchange its own short-lived ID token for a short-lived Pulumi access token. You don't store a long-lived Pulumi token anywhere.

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

A harness that runs somewhere that can't issue an OIDC token needs a machine token. Don't use a personal access token for an agent. It carries every organization membership, team membership, and role assignment of the person who created it.

[Team tokens](/docs/administration/concepts/access-tokens/#team-access-tokens) authenticate as the team's service principal, and the team's roles and access decide what they can do. [Organization tokens](/docs/administration/concepts/access-tokens/#creating-an-organization-access-token) authenticate as the organization and are available in {{< pulumi-cloud-editions "org-team-access-tokens" >}}. To keep agents apart:

- Create one token per agent and name it for the agent. A token's name is unique across all organization and team tokens in the organization, and it appears in audit log events alongside the actor.
- Create separate teams when agents need different access. A team token's permissions are the union of the roles and entity access assigned to its team, evaluated on each request.
- Set an expiration on every token. You can assign up to two years, and organization administrators can make expiration mandatory with an [access token expiry policy](/docs/administration/concepts/access-tokens/#access-token-expiry-policy).

Creating or deleting an organization token requires a user credential. A request made with an organization or team token fails. Make sure a person can delete an agent's token without the agent's help.

## Hand off stacks the agent creates

A token that creates a stack receives an automatic creator grant of Stack Admin on that stack, and the grant persists after the token is deleted. An agent that creates stacks therefore accumulates administrative access to all of them. To prevent that, transfer ownership of each stack the agent creates to a break-glass user. See [Hand off ownership of stacks your automation creates](/docs/administration/guides/least-privilege/#hand-off-ownership-of-stacks-your-automation-creates).

## Supply cloud credentials from Pulumi ESC

Prefer short-lived cloud credentials issued on demand over long-lived keys. [ESC login providers](/docs/esc/providers/login/) exchange an OIDC token for temporary credentials from AWS, Azure, Google Cloud, and other providers when an environment is opened.

The agent's role needs `environment:open` on an environment to open it. Permission to read an environment's definition doesn't grant that. The credentials that ESC returns decide what the agent can do in the cloud account, so scope them to the work.

### Scope environments to an agent and a tier

Give each agent its own environment, or one per tier of stack, rather than sharing an environment with people or other agents. A shared environment makes the agent's access as broad as everyone else's and makes it hard to revoke one without the other. The [ESC environment patterns](/docs/idp/guides/best-practices/patterns/one-esc-environment-per-lifecycle-stage/) show ways to split environments.

### Require approval to open sensitive environments

{{< pulumi-cloud "esc-change-requests" />}}

[Open approvals](/docs/esc/concepts/approvals/#open-approvals) add a gate in front of opening an environment. A request states a reason and a duration, designated reviewers approve it, and access lasts for the approved window. A ruleset sets who can review, how many approvals are needed, and whether the person who made the request can approve it. For environments in your most sensitive tier, require approvals and prevent self-approval.

### Keep secrets out of model context

Secrets supplied through ESC are accessible to the task and can reach the model if a command prints them. The protections that exist today are limited:

- Pulumi Agents are instructed not to run secret-revealing commands such as `pulumi env open` and `pulumi env get --show-secrets`. Instructions don't enforce anything.
- Pulumi replaces recognized credential patterns in task events with `[REDACTED]` before it stores them, but it can't detect every secret.
- In a [`pulumi neo` terminal session](/docs/ai/concepts/neo/neo-in-the-cli/#what-local-execution-unlocks), the agent declines a local command or file write whose arguments contain a recognized credential.
- [MCP integration credentials](/docs/ai/integrations/external-mcp-servers/) are supplied to the integration without being exposed to the model.

In your own harness, reference credentials through environment variables and scope what an agent's identity can decrypt, rather than putting literal values in prompts, files, or command arguments. Store credentials through ESC or an [integration setup](/docs/ai/agents/integrations/), never in task messages or instructions.

## Next steps

- [Permissions and approvals](/docs/ai/agents/permissions/) for roles, approval modes, and identity per entry point
- [Least privilege](/docs/administration/guides/least-privilege/) across IaC, ESC, and CI/CD
- [The change path](/docs/ai/guides/best-practices/change-path/)
