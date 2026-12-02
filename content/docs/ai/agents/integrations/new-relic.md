---
title: Connect New Relic
title_tag: Connect New Relic | Pulumi Agents
h1: Connect New Relic
meta_desc: Connect New Relic to Pulumi Agents using a User API key for a centrally managed automation account.
menu:
    ai:
        name: New Relic
        parent: ai-integrations-mcp
        weight: 70
---

Connect New Relic so an agent can query logs, metrics, traces, errors, and infrastructure change events. You need a User API key for a New Relic automation account.

## Create the credentials

1. Have an administrator enable **New Relic MCP Server > API Keys** in **Feature Control Manager** and grant MCP read access to a centrally managed automation account.
1. Create a **User API Key** for that account.

The key uses the automation account's permissions. Tools that require OAuth are unavailable through this API-key integration. See [New Relic MCP authentication](https://docs.newrelic.com/docs/agentic-ai/mcp/overview/#authentication-options).

## Connect New Relic

To connect New Relic, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Agent settings** > **Integrations** > **MCP servers**.
1. Find **New Relic** under **Available** and select **Authorize**.
1. Enter your account's **Region** (`us`, `eu`, or `jp`) and the **User API Key**, then select **Save**.

Before you assign a task to an agent your team created, [select New Relic in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to New Relic by default; turn it off in the task composer when a task doesn't need it.
