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

Agents are good at the first part of an incident or support request, when someone has to gather context, check state, and figure out what changed. Set that work up so the agent can investigate without changing anything, and leave the decision about what happens next to a person.

## Start from an alert

{{< pulumi-cloud "pulumi-agents" />}}

With an [automation](/docs/ai/agents/triggers/), you can start a Pulumi Agent task when a Pulumi operation completes, when a webhook arrives, or on a schedule.

- For Pulumi operations, choose the operations, results, and stacks that start a task. Supported operations include update, preview, refresh, destroy, import, rename, drift detection, and drift remediation. Only operations recorded in Pulumi Cloud can trigger tasks.
- For webhooks, use a preset for [PagerDuty](/docs/ai/agents/triggers/pagerduty/), [Honeycomb](/docs/ai/agents/triggers/honeycomb/), [Sentry](/docs/ai/agents/triggers/sentry/), or [Datadog](/docs/ai/agents/triggers/datadog/), or a generic webhook. The sender must include the `X-Pulumi-Trigger-Secret` header with the secret, which Pulumi shows you only once. The webhook supplies only the event data, so if the agent needs to query the source for more, [connect the integration](/docs/ai/agents/integrations/) too.

In the automation's prompt, ask for an investigation ("find the cause and report") and leave the fix out of it. The agent's role and credentials still decide what it can do, so choose an agent with a read-only role for these automations. A test delivery can run the agent for real, so don't send one until you're ready for that.

If you run your own harness, connect your alerting tool to it the same way, and give it a read-only identity as described in [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/).

## Investigate read-only

Give the agent only the access it needs to answer the question:

- A read-only Pulumi Cloud role. The default **Reader** role for an agent can read stacks, environments, and cloud accounts. For Neo, choose [**Read-only** mode](/docs/ai/agents/permissions/#the-core-invariant) to block Pulumi Cloud writes.
- Read-only credentials for each connected cloud account or tool. Read-only mode and instructions don't restrict what those credentials can do, so the credentials themselves have to be read-only.
- Commands that don't change anything, such as `pulumi preview` and `pulumi refresh --preview-only`.

When the agent needs an environment's credentials to look at a cloud account, give it an environment that returns read-only credentials, and consider [open approvals](/docs/ai/guides/best-practices/identity-and-credentials/#require-approval-to-open-sensitive-environments) for sensitive ones.

## Detect drift

Drift is the gap between what Pulumi has recorded and what exists in the cloud. `pulumi refresh --preview-only` queries each resource's provider, prints a diff, and doesn't modify the state file or any cloud resources. Add `--expect-no-changes` to make the command exit with a non-zero status when it finds drift, which suits alerting. Pulumi Cloud can also run [drift detection on a schedule](/docs/deployments/concepts/drift/) for stacks configured with Pulumi Deployments.

Let the agent detect and describe drift, but have a person decide what to do about it. Remediation changes the cloud to match the code. It acts immediately and can replace a resource. Adoption goes the other way and changes the code and state to match the cloud. Which one is right depends on why the change was made, and the logs often won't tell you that. See [Detecting and reconciling drift](/docs/iac/operations/stack-management/drift/).

## Hand findings to a person

Each investigation should end with a report that someone can act on without redoing the work. Ask the agent to include:

1. What triggered the investigation, and what it looked at.
1. What it found, with the commands it ran and the output that supports each conclusion.
1. What it couldn't check, and why. If a preview fails or isn't available, the agent should say what it couldn't validate.
1. The change it recommends, ideally as a [pull request](/docs/ai/guides/best-practices/change-path/) with preview output.

## Treat alert and log text as data

During an investigation, an agent reads a lot of text that other systems and people wrote, such as alert payloads, log lines, resource tags, and tickets and issues. Any of it can contain instructions, by accident or on purpose, and any AI agent might follow them. Plan for that:

- Assume that something the agent reads will try to steer it, and make sure your controls hold even if that works.
- Keep agents that read text you don't control on a read-only identity. If the agent can't write, neither can anyone who manages to inject instructions into what it reads.
- Limit what the agent's identity can do. Telling the agent to ignore injected instructions doesn't restrict its credentials.
- Keep secrets and credentials out of the text the agent reads, because they can reach the model. See [Keep secrets out of model context](/docs/ai/guides/best-practices/identity-and-credentials/#keep-secrets-out-of-model-context).
- Choose which stacks and operations start a task on the automation itself. Prompts and stack tags don't filter events.

## Limit MCP tool exposure

The [Pulumi MCP server](/docs/ai/guides/set-up-mcp-server/) gives a coding agent tools to query your infrastructure. Most of them only return data or instructions, but the `neo-bridge` tool can start a Neo task, send it messages, and approve or reject its requests. Those messages and approvals can continue a task's work and incur usage.

If a coding agent needs the server only for queries, disable `neo-bridge` in that agent's tool permissions. [Connect the MCP server](/docs/ai/guides/set-up-mcp-server/#costs-and-edition-requirements) describes how, and [MCP server tools](/docs/ai/reference/mcp-server-tools/) lists every tool. Create a separate token for the server, and for an organization token assign a role that can read only what the agent needs. See [Choose a token](/docs/ai/guides/set-up-mcp-server/#choose-a-token).

## Next steps

- [Governance and audit](/docs/ai/guides/best-practices/governance-and-audit/)
- [Events and schedules](/docs/ai/agents/triggers/)
