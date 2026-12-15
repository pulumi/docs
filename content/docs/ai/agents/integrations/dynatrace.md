---
title: Connect Dynatrace
title_tag: Connect Dynatrace | Pulumi Agents
h1: Connect Dynatrace
meta_desc: Connect Dynatrace to Pulumi Agents with an environment ID and a platform token so agents can run DQL queries and investigate problems.
menu:
    ai:
        name: Dynatrace
        parent: ai-integrations-mcp
        weight: 45
---

Connect Dynatrace so an agent can run DQL queries on your operational and security data to investigate problems. The connection uses Dynatrace's hosted MCP server, your environment ID, and a platform token.

## Create the credentials

1. Find your environment ID, the first part of your Dynatrace URL: `abc12345` in `https://abc12345.apps.dynatrace.com`.
1. Create a platform token for that environment at `myaccount.dynatrace.com/platformTokens`. Assign it to a service user rather than a person, so the connection does not depend on one person's account.
1. Give both the token and its user `mcp-gateway:servers:read` and `mcp-gateway:servers:invoke`.
1. Add read permissions only for the data the agent should query, such as `storage:logs:read`, `storage:metrics:read`, `storage:spans:read`, `storage:events:read`, `storage:entities:read`, or `storage:buckets:read`.
1. To let the agent generate or explain DQL and ask questions about Dynatrace, also add `davis-copilot:nl2dql:execute`, `davis-copilot:dql2nl:execute`, and `davis-copilot:conversations:execute`.

See [Dynatrace MCP server](https://docs.dynatrace.com/docs/dynatrace-intelligence/dynatrace-mcp) for the permissions each tool needs, and [Choose integration permissions](/docs/ai/agents/permissions/#scope-credentials-for-connected-tools) to decide which to grant.

## Connect Dynatrace

To connect Dynatrace, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Settings** > **Integrations** and select **Dynatrace**.
1. Select **Add connection**.
1. Enter the **Environment ID** and the **Platform Token**, then select **Connect**. Enter only the environment ID. Pulumi Cloud rejects a URL, host name, or path in this field, so it sends the token only to your Dynatrace environment.

Before you assign a task to an agent your team created, [select Dynatrace in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Dynatrace by default; turn it off in the task composer when a task doesn't need it.
