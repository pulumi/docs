---
title: Connect Elastic
title_tag: Connect Elastic | Pulumi Agents
h1: Connect Elastic
meta_desc: Connect Elastic to Pulumi Agents through Elastic Agent Builder so agents can search logs, metrics, and traces in Elasticsearch.
menu:
    ai:
        name: Elastic
        parent: ai-integrations-mcp
        weight: 47
---

Connect Elastic so an agent can query Elasticsearch indices, such as those that hold logs, metrics, and traces. The connection uses the MCP server in Elastic Agent Builder, your Kibana MCP endpoint URL, and an Elasticsearch API key.

The integration supports Elastic Cloud Hosted 9.3 or later and Elastic Serverless. On Elastic Cloud Hosted 9.2, Elastic Agent Builder is a preview feature. The integration does not support self-hosted Kibana.

## Create the credentials

1. Create a non-human Elastic user for the agent.
1. Create an Elasticsearch API key owned by that user. Give it role descriptors with `read` and `view_index_metadata` on only the indices the agent needs.
1. In the same role descriptors, add the Kibana application privileges `feature_agentBuilder.read` and `feature_actions.read` for the Kibana space the agent uses.
1. Copy the encoded API key value.
1. Build the MCP endpoint URL: your Kibana URL followed by `/api/agent_builder/mcp`, or `/s/<space>/api/agent_builder/mcp` for a custom space. For example, `https://my-deployment.kb.us-east-1.aws.elastic-cloud.com/api/agent_builder/mcp`. The URL must use HTTPS and have no port, and its host name must end in `elastic-cloud.com` or `elastic.cloud`.

See [Connected credentials](/docs/ai/agents/permissions/#scope-credentials-for-connected-tools) to decide which indices to include.

## Connect Elastic

To connect Elastic, you need permission to manage organization integrations (`org_integrations:update`):

1. Open **Settings** > **Integrations** and select **Elastic**.
1. Select **Add connection**.
1. Enter the **MCP Endpoint URL** and the **API Key**, then select **Connect**.

Pulumi Cloud rejects a URL on any other host, so it sends the API key only to Elastic.

Before you assign a task to an agent your team created, [select Elastic in the agent's integrations](/docs/ai/agents/configure/#select-integrations). Neo tasks have access to Elastic by default; turn it off in the task composer when a task doesn't need it.
