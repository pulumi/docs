---
title: Slack
title_tag: Slack integration | Pulumi Agents
h1: Slack integration
meta_desc: Start Pulumi Agents tasks in Slack, connect your account, and collaborate in task threads.
aliases:
- /docs/ai/neo/integrations/slack/
menu:
    ai:
        name: Slack
        parent: ai-agents-integrations
        weight: 40
        identifier: ai-integrations-slack
pulumi_cloud_feature: neo-slack
---

<span id="what-you-can-do-with-neo"></span>

Delegate work by mentioning the Pulumi app in a channel or sending it a direct message. The agent posts its results in the Slack thread. You can use Neo or choose an agent your team has configured.

## Setting up the integration

### 1. Install the Slack app {#1-install-the-pulumi-neo-slack-app}

To install the app, you must be a Pulumi Cloud administrator with permission to manage organization integrations (`org_integrations:update`). You must also be able to approve apps in the Slack workspace. If you cannot, ask a Slack workspace administrator to do step 3.

1. In Pulumi Cloud, open **Settings** > **Integrations** and select **Slack**.
1. Select **Add connection**, then select **Continue to Slack**. Slack opens in a new tab.
1. Approve the **Pulumi Slack app** for the workspace. Slack returns you to Pulumi Cloud, which shows **Slack app approved**.

The **Slack** page in **Settings** > **Integrations** does not list the workspace until a member links their Slack account in step 2. The page shows each workspace with the date when its first member linked an account.

### 2. Connect your Pulumi user to Slack

Each member who uses the app must link their own Slack account. To link yours:

1. In Pulumi Cloud, open **Account settings** and find the **Slack** section.
1. Select **Connect** for the organization.
1. In Slack, approve the request to share your Slack identity with Pulumi.

This links requests from your Slack account to your Pulumi account. To unlink your Slack account, select **Disconnect** in the **Slack** section. If the app is not installed, **Connect** shows an error that points to **Settings** > **Integrations** > **Slack**. Install the app there first (step 1).

### 3. Start a task {#3-mention-neo-in-a-channel}

Add the app to the channel, then mention `@pulumi` with your request. For example:

> @pulumi explain why the preview failed for the checkout production stack. Show the relevant error and prepare a pull request if a code change is needed.

You can also open the app's **Messages** tab and send your request directly. If prompted to choose an agent, select the agent you want to use.

## How permissions work

Your Neo tasks use the permissions of your linked Pulumi Cloud account. Tasks assigned to an agent your team has configured use that agent's role.

To reply to a task assigned to a team agent, each participant must link their Pulumi account and have permission to contribute to that task. Joining a Slack channel does not grant Pulumi Cloud access. See [Permissions](/docs/ai/agents/permissions/) for agent roles and access to connected tools.

Channel members can read messages posted in the thread. Choose a channel whose membership is appropriate for the task's findings.

## Continue a task {#limitations}

Reply in the existing thread to provide context or request revisions. Each thread corresponds to one task. Start a new conversation for a separate assignment.
