---
title: Connect Atlassian
title_tag: Connect Atlassian | Pulumi Agents
h1: Connect Atlassian
meta_desc: Connect Jira and Confluence to Pulumi Agents using an Atlassian service account API token.
menu:
    ai:
        name: Atlassian
        parent: ai-integrations-mcp
        weight: 10
---

Connect Atlassian so an agent can work with Jira issues and Confluence spaces. You need an API token for an Atlassian service account.

## Create the credentials

1. In Atlassian Administration, select your organization, then open **Connectors** > **Atlassian MCP server**. Under **Authentication**, turn on **API token**.
1. Open **Directory** > **Service accounts**, create or select a service account, and give it access to the products the agent needs.
1. Select **Create credentials** > **API token**. Choose an expiration date and the scopes the agent needs, then copy the token.

See Atlassian's [MCP authentication settings](https://support.atlassian.com/security-and-access-policies/docs/control-atlassian-mcp-server-settings/#Configure-authentication) and [service account API tokens](https://support.atlassian.com/user-management/docs/manage-api-tokens-for-service-accounts/).

## Connect Atlassian

To connect Atlassian, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Agent settings** > **Integrations** > **MCP servers**.
1. Find **Atlassian** under **Available** and select **Authorize**.
1. Enter the **Service Account API Token** and your **Site URL**, such as `https://yoursite.atlassian.net`, then select **Save**.

Before you assign a task to an agent your team created, [select Atlassian in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Atlassian by default; turn it off in the task composer when a task doesn't need it.
