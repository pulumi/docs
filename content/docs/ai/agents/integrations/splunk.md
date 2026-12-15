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

Connect Splunk Cloud Platform so an agent can search logs and events to investigate application and infrastructure issues. The connection uses the MCP server from the Splunk MCP Server app on your Splunk Cloud Platform instance and an encrypted MCP token.

The integration supports Splunk Cloud Platform only. It does not support Splunk Enterprise or Splunk Observability Cloud.

## Prepare Splunk

1. Install the **Splunk MCP Server** app on your Splunk Cloud Platform instance.
1. In Splunk, open **Settings** > **Tokens** and enable token authentication.
1. Make sure the MCP Server app has an active encryption key.
1. Give the user that will own the token the `mcp_tool_execute` capability, and only the index access the agent needs.

See [Choose integration permissions](/docs/ai/agents/permissions/#scope-credentials-for-connected-tools) to decide which access to grant.

## Create the credentials

1. In the MCP Server app, create an encrypted token under **Setting** > **Encrypted Tokens**. Copy only the token, without the `Bearer` prefix.
1. From the app's MCP client configuration, copy the web endpoint URL, which is served on port 443 under `/en-US/splunkd/__raw/services/mcp`, for example `https://<stack>.splunkcloud.com/en-US/splunkd/__raw/services/mcp`. The management endpoint on port 8089 is not supported.

## Connect Splunk Cloud Platform

With permission to manage organization integrations (`org_integrations:update`):

1. Open **Settings** > **Integrations** and select **Splunk Cloud Platform**.
1. Select **Add connection**.
1. Enter the **MCP Endpoint URL** and the **Encrypted MCP Token**, then select **Connect**.

The URL must use HTTPS and be on a subdomain of `splunkcloud.com`. Pulumi Cloud rejects other hosts, so the token is sent only to Splunk Cloud Platform.

Before you assign a task to an agent your team created, [select Splunk Cloud Platform in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Splunk Cloud Platform by default; turn it off in the task composer when a task doesn't need it.
