---
title_tag: Support and incident workflows with agents | Pulumi Docs
meta_desc: Start agents from alerts, investigate read-only, detect drift, treat alert and log text as data you don't control, and hand findings to a person.
title: Support and incident workflows
h1: Support and incident workflows with agents
menu:
  ai:
    name: Support and incident workflows
    parent: ai-best-practices
    identifier: ai-best-practices-support
    weight: 50
aliases: []
---

Agents are well suited to the first part of an incident or support request: gathering context, checking state, and finding what changed. This page describes how to set that work up so the agent investigates without changing anything, and so a person decides what happens next.

## Start from an alert

{{< pulumi-cloud "pulumi-agents" />}}

You can start a Pulumi Agent task automatically from an event. An [automation](/docs/ai/agents/triggers/) can run when a Pulumi operation completes, when a webhook arrives, or on a schedule.

- **Pulumi operations.** Choose the operations, results, and stacks that start a task. Supported operations include update, preview, refresh, destroy, import, rename, drift detection, and drift remediation. Only operations recorded in Pulumi Cloud can trigger tasks.
- **Webhooks.** Use a preset for [PagerDuty](/docs/ai/agents/triggers/pagerduty/), [Honeycomb](/docs/ai/agents/triggers/honeycomb/), [Sentry](/docs/ai/agents/triggers/sentry/), or [Datadog](/docs/ai/agents/triggers/datadog/), or a generic webhook. The sender must include the `X-Pulumi-Trigger-Secret` header with the secret Pulumi shows once. A webhook supplies event data, so also [connect the integration](/docs/ai/agents/integrations/) if the agent needs to query the source for more.

Write the automation's prompt as an investigation assignment, such as "find the cause and report", not as a fix. The agent's role and credentials still decide what it can do, so choose an agent with a read-only role for these automations. Test deliveries can run the agent, so send a test only to an automation you're ready to run.

If you run your own harness, wire your alerting tool to it the same way and give the harness the read-only identity described in [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/).

## Investigate read-only

Give an investigating agent the least access that answers the question:

- A read-only Pulumi Cloud role. The default **Reader** role for an agent can read stacks, environments, and cloud accounts. For Neo, choose [**Read-only** mode](/docs/ai/agents/permissions/#the-core-invariant) to block Pulumi Cloud writes.
- Read-only credentials for each connected cloud account or tool. Read-only mode and instructions don't restrict those credentials, so they must enforce the limit.
- Commands that don't change anything, such as `pulumi preview` and `pulumi refresh --preview-only`.

When the agent needs an environment's credentials to look at a cloud account, give it an environment that returns read-only credentials, and consider [open approvals](/docs/ai/guides/best-practices/identity-and-credentials/#require-approval-to-open-sensitive-environments) for sensitive ones.

## Detect drift

Drift is the gap between what Pulumi has recorded and what exists in the cloud. `pulumi refresh --preview-only` queries each resource's provider, prints a diff, and doesn't modify the state file or any cloud resources. Add `--expect-no-changes` to make the command exit with a non-zero status when it finds drift, which suits alerting. Pulumi Cloud can also run [drift detection on a schedule](/docs/deployments/concepts/drift/) for stacks configured with Pulumi Deployments.

Let the agent detect drift and describe it. Leave the choice of direction to a person. Remediation changes the cloud to match the code, acts immediately, and can replace a resource. Adoption changes the code and state to match the cloud. The right choice depends on why the change was made, which is often not in the logs. See [Detecting and reconciling drift](/docs/iac/operations/stack-management/drift/).

## Hand findings to a person

End each investigation with a report that a person can act on without repeating the work. Ask the agent to include:

1. What triggered the investigation, and what it looked at.
1. What it found, with the commands it ran and the output that supports each conclusion.
1. What it couldn't check, and why. If a preview fails or isn't available, the agent should say what it couldn't validate.
1. The change it recommends, ideally as a [pull request](/docs/ai/guides/best-practices/change-path/) with preview output.

## Treat alert and log text as data

An agent reads text that other systems and people wrote: alert payloads, log lines, resource tags, ticket and issue text. Any of it can contain instructions, whether by accident or on purpose. This is a general property of AI agents, not a Pulumi feature, so plan for it.

- Assume that text the agent reads could try to steer it. Your controls must hold even if it succeeds.
- Keep agents that read text you don't control on a read-only identity. If the agent can't write, injected text has nothing to write with.
- Don't rely on instructions to protect you. Instructions guide an agent but don't restrict its credentials. Limit what the identity can do instead.
- Don't pass secrets or credentials into text the agent reads, because secrets can reach the model. See [Keep secrets out of model context](/docs/ai/guides/best-practices/identity-and-credentials/#keep-secrets-out-of-model-context).
- Prompts and stack tags don't filter which events start a task. Choose the stacks and operations on the automation itself.

## Limit MCP tool exposure

The [Pulumi MCP server](/docs/ai/guides/set-up-mcp-server/) gives a coding agent tools to query your infrastructure. Most return data or instructions. The `neo-bridge` tool can start a Neo task, send it messages, and approve or reject its requests. Approvals and messages sent this way can continue a task's work and incur usage.

If a coding agent needs the server only for queries, disable `neo-bridge` in that agent's tool permissions. [Connect the MCP server](/docs/ai/guides/set-up-mcp-server/#costs-and-edition-requirements) describes how. See [MCP server tools](/docs/ai/reference/mcp-server-tools/) for every tool. Create a separate token for the server, and for an organization token assign a role that can read only what the agent needs. See [Choose a token](/docs/ai/guides/set-up-mcp-server/#choose-a-token).

## Next steps

- [Governance and audit](/docs/ai/guides/best-practices/governance-and-audit/)
- [Events and schedules](/docs/ai/agents/triggers/)
