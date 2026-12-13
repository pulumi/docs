---
title: Connect Linear
title_tag: Connect Linear | Pulumi Agents
h1: Connect Linear
meta_desc: Connect Linear to Pulumi Agents with an API key so agents can read, file, and comment on issues.
menu:
    ai:
        name: Linear
        parent: ai-integrations-mcp
        weight: 60
---

Connect Linear so an agent can read, file, and comment on issues. You need a Linear API key.

{{% notes type="info" %}}
Linear API keys are user tokens. All actions an agent takes through this integration are attributed to the user who created the token, regardless of who creates the task.
{{% /notes %}}

## Create the credentials

1. In Linear, open **Settings**, then **Security & Access**.
1. Select **New API Key**, give it a name, and choose the permissions the agent needs:
    - **Read**: required for all operations the agent performs through Linear.
    - **Create issues** and **Create comments**: required if the agent needs to file or comment on issues.
    - **Write** or **Admin**: required if the agent needs to update or delete existing issues.
1. Optionally limit the key to specific teams using the team-access controls.

## Connect Linear

To connect Linear, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Agent settings** > **Integrations** > **MCP servers**.
1. Find **Linear** under **Available** and select **Authorize**.
1. Enter the **API Key**, then select **Save**.

Before you assign a task to an agent your team created, [select Linear in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Linear by default; turn it off in the task composer when a task doesn't need it.
