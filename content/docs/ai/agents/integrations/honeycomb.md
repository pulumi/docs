---
title: Connect Honeycomb
title_tag: Connect Honeycomb | Pulumi Agents
h1: Connect Honeycomb
meta_desc: Connect Honeycomb to Pulumi Agents using a Management API key scoped for MCP.
menu:
    ai:
        name: Honeycomb
        parent: ai-integrations-mcp
        weight: 50
---

Connect Honeycomb so an agent can query traces and analyze performance during an investigation. You need a Honeycomb Management API key.

## Create the credentials

1. In Honeycomb, navigate to **Account**, then **Team Settings**, then **API Keys**.
1. Select **Create Management API Key** and give it a name (for example, "MCP Integration").
1. Choose the **Model Context Protocol** and **Environments** scopes, then grant permissions:
    - **Read**: Required for all Honeycomb MCP operations. Make sure to grant read for both MCP and Environments.
    - **Write**: Required for the `create_board` tool.
1. Copy the **Key ID** and **Key Secret**. You will not be able to see the Key Secret again.

## Connect Honeycomb

To connect Honeycomb, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Agent settings** > **Integrations** > **MCP servers**.
1. Find **Honeycomb** under **Available** and select **Authorize**.
1. Enter the **Key ID** and **Key Secret**, then select **Save**.

Before you assign a task to an agent your team created, [select Honeycomb in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Honeycomb by default; turn it off in the task composer when a task doesn't need it.
