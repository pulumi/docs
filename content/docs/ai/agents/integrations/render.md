---
title: Connect Render
title_tag: Connect Render | Pulumi Agents
h1: Connect Render
meta_desc: Connect Render to Pulumi Agents with a scoped API key so agents can inspect services, deploys, logs, and metrics.
menu:
    ai:
        name: Render
        parent: ai-integrations-mcp
        weight: 85
---

Connect Render so an agent can inspect services, deploy history, logs, and metrics. The connection uses Render's hosted MCP server, an API key, and the name or ID of one Render workspace.

Render's MCP server can also create resources, trigger deploys, and change environment variables. The API key's permissions determine which of these actions the agent can take.

## Create the credentials

1. In Render, open **Account Settings** at `dashboard.render.com/u/settings`.
1. Create an API key scoped to one workspace. To limit the agent to investigation, choose **Read only** permissions. See [Render API keys](https://render.com/docs/api-keys).
1. Note the exact name or ID of that workspace.

See [Choose integration permissions](/docs/ai/agents/permissions/#scope-credentials-for-connected-tools) to decide which permissions to grant.

## Connect Render

To connect Render, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Settings** > **Integrations** and select **Render**.
1. Select **Add connection**.
1. Enter the **API Key** and the **Workspace** name or ID, then select **Connect**.

The **Workspace** field selects the workspace the agent works in. It does not restrict the API key's access. If the agent reports a `forbidden` error from Render, the API key does not have permission for that action.

Before you assign a task to an agent your team created, [select Render in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Render by default; turn it off in the task composer when a task doesn't need it.
