---
title: Connect Cloudflare
title_tag: Connect Cloudflare | Pulumi Agents
h1: Connect Cloudflare
meta_desc: Connect a Cloudflare account to Pulumi Agents using an account-owned API token.
menu:
    ai:
        name: Cloudflare
        parent: ai-integrations-mcp
        weight: 20
---

Connect Cloudflare so an agent can inspect DNS, network, security, and Workers configuration. You need an account-owned Cloudflare API token.

## Create the credentials

1. In Cloudflare, open **Manage Account** > **Account API Tokens** and create an account-owned token.
1. Include **Account Resources: Read** so the MCP server can identify the account. Grant the token access only to the accounts, zones, and actions the agent needs.

## Connect Cloudflare

To connect Cloudflare, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Agent settings** > **Integrations** > **MCP servers**.
1. Find **Cloudflare** under **Available** and select **Authorize**.
1. Enter the **Account API Token**, then select **Save**.

Before you assign a task to an agent your team created, [select Cloudflare in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Cloudflare by default; turn it off in the task composer when a task doesn't need it.
