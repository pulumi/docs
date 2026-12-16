---
title_tag: Governance and audit for agents | Pulumi Docs
meta_desc: Choose where agent model traffic goes, understand redaction limits, and trace agent activity through the audit log and approval records.
title: Governance and audit
h1: Governance and audit for agents
menu:
  ai:
    name: Governance and audit
    parent: ai-best-practices
    identifier: ai-best-practices-governance
    weight: 60
aliases: []
---

When agents work on your infrastructure, you need to know where their model requests go and what those requests might expose. You also need to be able to piece together what an agent did after the fact, and today's records cover some of that better than others.

## Choose a model provider

{{< pulumi-cloud "neo-byok" />}}

To send Pulumi Agents' model requests through your own provider account, [connect your model provider](/docs/ai/agents/model-providers/). Your provider bills you directly for the usage. You can save several providers, set one as the organization default, and choose a different one for an individual agent. Supported providers include Anthropic, OpenAI, Google, Azure Foundry, Amazon Bedrock, and a [custom endpoint](/docs/ai/agents/model-providers/custom-endpoint/) such as an LLM gateway.

Registering a provider, changing its endpoint, or changing the default redirects the agents' model traffic, so Pulumi Cloud records each of those changes as an audit event. Review those events, and limit who can cause them: connecting a provider takes permission to manage your organization's integrations, which the Admin role includes.

Pulumi's provider settings don't apply to a harness you run yourself, which uses whatever model provider you configure there.

## Know what can reach the model

Anything an agent reads in a task can reach the model, including command output, files, and previews. If a command prints a secret supplied through Pulumi ESC, the model can see that too. Pulumi replaces recognized credential patterns in task events with `[REDACTED]` before it stores them, but it can't detect every secret, so don't count on redaction to catch them all. Keep secrets out of anything the agent can print, as described in [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/#keep-secrets-out-of-model-context).

## What the audit log records

{{< pulumi-cloud "audit-logs" />}}

The [audit log](/docs/administration/concepts/audit-logs/) records who did what in your organization. An entry for an action taken with a team token names the team's service principal alongside the token's name, and an entry for an organization token is attributed to the organization with the token's name. If each agent has its own named token, you can tell its actions apart from everything else in the log. See [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/#use-a-team-token-when-oidc-isnt-available).

The [audit log event catalog](/docs/administration/reference/audit-log-events/) includes these events, among others:

| What you want to trace | Events |
| --- | --- |
| An agent task's lifecycle | A task was created, updated (for example, by changing its permission mode), shared, unshared, or deleted. |
| An agent reading secrets | An ESC environment was opened, opened at a version tag, opened as an import, or opened as a draft. An environment's definition was read with secrets decrypted. A stack secret, or a batch of them, was decrypted. |
| A change to the agent's model provider | A model provider was created, updated, deleted, or made the default. |
| An agent's integrations | A CLI integration was connected, updated, or disconnected, and an integration was enabled or disabled. |
| Promotion through a gate | A Delivery gate was approved or rejected, and a release was force-promoted past any gate nobody approved. |
| A change to approval requirements | A change gate was created. |

The catalog doesn't list an event for approving an individual request inside an agent task. To find out who approved a change, look at the approvals on the pull request in your version control system, [ESC approval](/docs/esc/concepts/approvals/) requests, and Delivery gate events. Set your approval requirements in those places too, so they don't exist only in the agent's task.

You can view the log in the console, export it on demand from the console, the CLI, or the REST API, or use [`pulumi org audit-log`](/docs/iac/cli/commands/pulumi_org_audit-log/). See [Audit logs](/docs/administration/concepts/audit-logs/#export-audit-logs). The `audit_logs:read` and `audit_logs:export` scopes control access.

## Review access on a schedule

Access tends to drift over time, so on a regular schedule:

1. Review the audit log for access and deployment activity by each agent's identity.
1. Check which environments agents open, and whether you expected them to.
1. Revisit team and role assignments, and remove any access that's no longer used.
1. Check which tokens exist, and delete the ones for agents you've retired. A deleted token's name stays reserved.

## Next steps

- [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/)
- [Least privilege](/docs/administration/guides/least-privilege/#audit-and-review-access)
