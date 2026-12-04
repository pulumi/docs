---
title: Connect Dash0
title_tag: Connect Dash0 | Pulumi Agents
h1: Connect Dash0
meta_desc: Connect Dash0 to Pulumi Agents using your Dash0 MCP endpoint and an organization auth token.
menu:
    ai:
        name: Dash0
        parent: ai-integrations-mcp
        weight: 30
---

Connect Dash0 so an agent can query logs, metrics, and traces during an investigation. You need your Dash0 MCP endpoint and a Dash0 organization auth token.

## Create the credentials

1. In Dash0, open **Settings**, then **Endpoints**, and copy the **MCP** endpoint URL for your organization.
1. Under **Settings**, open **Auth Tokens** and create an organization auth token. Grant **Reading** permissions for the datasets the agent needs.

Use your organization's regional endpoint. See Dash0's [auth token documentation](https://www.dash0.com/docs/dash0/miscellaneous/glossary/auth-tokens) to scope the token's permissions.

## Connect Dash0

To connect Dash0, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Agent settings** > **Integrations** > **MCP servers**.
1. Find **Dash0** under **Available** and select **Authorize**.
1. Enter the **MCP Endpoint URL** and **Organization Auth Token**, then select **Save**.

Before you assign a task to an agent your team created, [select Dash0 in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Dash0 by default; turn it off in the task composer when a task doesn't need it.
