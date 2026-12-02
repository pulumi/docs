---
title: Connect PagerDuty
title_tag: Connect PagerDuty | Pulumi Agents
h1: Connect PagerDuty
meta_desc: Connect PagerDuty to Pulumi Agents using a PagerDuty User API token.
menu:
    ai:
        name: PagerDuty
        parent: ai-integrations-mcp
        weight: 80
---

Connect PagerDuty so an agent can work with incidents, on-call schedules, and escalation policies. You need a PagerDuty User API token.

{{% notes type="info" %}}
PagerDuty User API Tokens are tied to a single user account. All actions an agent takes through this integration are attributed to the user who created the token, regardless of who creates the task. For shared use, consider creating a dedicated PagerDuty user (for example, `pulumi-bot`) whose token agents can use.
{{% /notes %}}

## Create the credentials

1. In PagerDuty, open your user profile and select **User Settings**.
1. Select **Create API User Token** and give it a name (for example, "Pulumi Agents"). The token inherits the user's existing PagerDuty permissions, so its access matches whatever the user can already see in the PagerDuty UI.
1. Copy the token.

## Connect PagerDuty

To connect PagerDuty, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Agent settings** > **Integrations** > **MCP servers**.
1. Find **PagerDuty** under **Available** and select **Authorize**.
1. Enter the **User API Token**, then select **Save**.

Before you assign a task to an agent your team created, [select PagerDuty in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to PagerDuty by default; turn it off in the task composer when a task doesn't need it.
