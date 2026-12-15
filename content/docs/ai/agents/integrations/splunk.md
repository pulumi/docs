---
title: Connect Splunk Cloud Platform
title_tag: Connect Splunk Cloud Platform | Pulumi Agents
h1: Connect Splunk Cloud Platform
meta_desc: Connect Splunk Cloud Platform to Pulumi Agents through the Splunk MCP Server app so agents can search logs and events.
menu:
    ai:
        name: Splunk Cloud Platform
        parent: ai-integrations-mcp
        weight: 95
---

Connect Splunk Cloud Platform so an agent can search logs and events. The connection uses an encrypted MCP token and the MCP server that the Splunk MCP Server app provides on your Splunk Cloud Platform instance.

The integration supports Splunk Cloud Platform. It does not support Splunk Enterprise or Splunk Observability Cloud.

## Prepare Splunk

1. Install the **Splunk MCP Server** app on your Splunk Cloud Platform instance.
1. In Splunk, open **Settings** > **Tokens** and enable token authentication.
1. In the Splunk MCP Server app, confirm that an encryption key is active.
1. Give the user who owns the token the `mcp_tool_execute` capability and access to only the indexes the agent needs.

See [Choose integration permissions](/docs/ai/agents/permissions/#scope-credentials-for-connected-tools) to decide which access to grant.

## Create the credentials

1. In the Splunk MCP Server app, create an encrypted token under **Setting** > **Encrypted Tokens**. Copy only the token, without the `Bearer` prefix.
1. From the app's MCP client configuration, copy the web endpoint URL. It uses port 443, for example `https://<stack>.splunkcloud.com/en-US/splunkd/__raw/services/mcp`. The integration does not support the management endpoint on port 8089.

## Connect Splunk Cloud Platform

To connect Splunk Cloud Platform, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Settings** > **Integrations** and select **Splunk Cloud Platform**.
1. Select **Add connection**.
1. Enter the **MCP Endpoint URL** and the **Encrypted MCP Token**, then select **Connect**.

The URL must use HTTPS and be on a subdomain of `splunkcloud.com`. Pulumi Cloud rejects other hosts, so it sends the token only to Splunk Cloud Platform.

Before you assign a task to an agent your team created, [select Splunk Cloud Platform in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Splunk Cloud Platform by default; turn it off in the task composer when a task doesn't need it.
