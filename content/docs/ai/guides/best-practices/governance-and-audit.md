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

Operating with agents means knowing where their model requests go, what they might expose, and how to reconstruct what they did. This page covers each, and says what the records can and can't tell you today.

## Choose a model provider

{{< pulumi-cloud "neo-byok" />}}

To send Pulumi Agents' model requests through your own provider account, [connect your model provider](/docs/ai/agents/model-providers/). Your provider bills you directly for the usage, and you can save several providers, set an organization default, and choose a different provider for an individual agent. Supported providers include Anthropic, OpenAI, Google, Azure Foundry, Amazon Bedrock, and a [custom endpoint](/docs/ai/agents/model-providers/custom-endpoint/) such as an LLM gateway.

Registering a provider, changing its endpoint, or changing the default redirects the agents' model traffic, so each of those changes is an audit event. Connecting a provider takes permission to manage your organization's integrations, such as the Admin role. Limit who holds that permission, and review the events.

If you run your own harness, the model provider is whatever you configure in the harness. Pulumi's provider settings don't apply to it.

## Know what can reach the model

Anything an agent reads in a task can reach the model. That includes command output, files, and previews. Secrets supplied through Pulumi ESC can reach the model if a command prints them. Pulumi replaces recognized credential patterns in task events with `[REDACTED]` before it stores them, but it can't detect every secret, so redaction is a safety net, not a boundary. Keep secrets out of what the agent can print, as described in [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/#keep-secrets-out-of-model-context).

## What the audit log records

{{< pulumi-cloud "audit-logs" />}}

The [audit log](/docs/administration/concepts/audit-logs/) records who did what in your organization. An entry for an action taken with a team token names the team's service principal alongside the token's name, and an entry for an organization token is attributed to the organization with the token's name. That's why one named token per agent matters: it lets you tell an agent's actions apart from everything else. See [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/#use-a-team-token-when-oidc-isnt-available).

The [audit log event catalog](/docs/administration/reference/audit-log-events/) includes events for the following.

| What you want to trace | Events |
| --- | --- |
| An agent task's lifecycle | A task was created, updated (for example, by changing its permission mode), shared, unshared, or deleted. |
| An agent reading secrets | An ESC environment was opened, opened at a version tag, opened as an import, or opened as a draft. An environment's definition was read with secrets decrypted. A stack secret, or a batch of them, was decrypted. |
| A change to the agent's model provider | A model provider was created, updated, deleted, or made the default. |
| An agent's integrations | A CLI integration was connected, updated, or disconnected, and an integration was enabled or disabled. |
| Promotion through a gate | A Delivery gate was approved or rejected, and a release was force-promoted past any gate nobody approved. |
| A change to approval requirements | A change gate was created. |

The catalog doesn't list an event for approving an individual request inside an agent task. To answer who approved a change, use the records that do exist: the approvals on the pull request in your version control system, [ESC approval](/docs/esc/concepts/approvals/) requests, and Delivery gate events. Keep your approval requirements in those places instead of in the agent's task alone.

To work with the log, view it in the console, export it on demand from the console, the CLI, or the REST API, or use [`pulumi org audit-log`](/docs/iac/cli/commands/pulumi_org_audit-log/). See [Audit logs](/docs/administration/concepts/audit-logs/#export-audit-logs). The `audit_logs:read` and `audit_logs:export` scopes control access.

## Review access on a schedule

Access drifts over time. On a regular cadence:

1. Review the audit log for access and deployment activity by each agent's identity.
1. Check which environments agents open, and whether you expected it.
1. Revisit team and role assignments, and remove access nothing uses.
1. Check which tokens exist, and delete the ones for agents you've retired. A deleted token's name stays reserved.

## Next steps

- [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/)
- [Least privilege](/docs/administration/guides/least-privilege/#audit-and-review-access)
