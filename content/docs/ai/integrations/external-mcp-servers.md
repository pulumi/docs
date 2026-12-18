---
title: External MCP integrations
title_tag: External MCP integrations | Pulumi Agents
h1: External MCP integrations
meta_desc: Connect Pulumi Agents to issue trackers, monitoring tools, and other providers through external Model Context Protocol servers.
aliases:
- /docs/ai/integrations/mcp/
- /docs/ai/neo/integrations/mcp/
menu:
    ai:
        name: External MCP integrations
        parent: ai-agents-integrations
        weight: 30
        identifier: ai-integrations-mcp
---

<script>
// Old links, including blog posts, still point at the provider sections that used to be on this page.
(function() {
  var pages = {'atlassian-jira-and-confluence': 'atlassian', 'cloudflare': 'cloudflare', 'dash0': 'dash0', 'datadog': 'datadog', 'honeycomb': 'honeycomb', 'linear': 'linear', 'new-relic': 'new-relic', 'pagerduty': 'pagerduty', 'sentry': 'sentry', 'supabase': 'supabase'};
  var page = pages[window.location.hash.replace(/^#/, '')];
  if (page) {
    window.location.replace('/docs/ai/agents/integrations/' + page + '/');
  }
})();
</script>

Connect monitoring tools and issue trackers so agents can query logs, read runbooks, and create or update issues. Each connection uses the service's [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server to make its tools available to the agent.

You need permission to manage organization integrations (`org_integrations:update`) and credentials for the service you want to connect. Pulumi Cloud stores those credentials for the organization's agents.

> [!INFO]
> To let Claude Code, Codex, or another coding agent query Pulumi Cloud, see the [Pulumi MCP server](/docs/ai/guides/set-up-mcp-server/).

## Enabling an MCP integration

1. Follow the [provider instructions below](#configuration) to create credentials with the permissions the agent needs.
1. Open **Settings** > **Integrations** and select the integration.
1. Select **Add connection**. If the integration also offers a CLI, choose **MCP server** under **Type**.
1. Enter the required credentials, then select **Connect**.
1. [Select the integration for the agent](#per-task-control) before assigning work that needs it.

The credentials determine which of the service's tools and resources the agent can use. An organization can have only one connection to each MCP server. To use different credentials, disconnect the existing connection and connect again.

## Select integrations for an agent or task {#per-task-control}

For an agent your team configures, [add the integration to its configuration](/docs/ai/agents/configure/#select-integrations).

All integrations connected to the organization are selected by default for Neo tasks. Before starting a task, turn off any integrations it does not need in the task composer. This selection applies only to that task.

## Configuration

- [Atlassian (Jira and Confluence)](/docs/ai/agents/integrations/atlassian/)
- [Cloudflare](/docs/ai/agents/integrations/cloudflare/)
- [Dash0](/docs/ai/agents/integrations/dash0/)
- [Datadog](/docs/ai/agents/integrations/datadog/)
- [Dynatrace](/docs/ai/agents/integrations/dynatrace/)
- [Elastic](/docs/ai/agents/integrations/elastic/)
- [Honeycomb](/docs/ai/agents/integrations/honeycomb/)
- [Linear](/docs/ai/agents/integrations/linear/)
- [New Relic](/docs/ai/agents/integrations/new-relic/)
- [PagerDuty](/docs/ai/agents/integrations/pagerduty/)
- [Render](/docs/ai/agents/integrations/render/)
- [Sentry](/docs/ai/agents/integrations/sentry/)
- [Splunk Cloud Platform](/docs/ai/agents/integrations/splunk/)
- [Supabase](/docs/ai/agents/integrations/supabase/)

## Credential storage

Pulumi Cloud encrypts the credentials with a key specific to your organization and uses them to authenticate requests to the connected tool.
If your organization has a [customer managed key](/docs/administration/concepts/customer-managed-keys/#what-customer-managed-keys-protect), that key protects them. The language model does not receive the credentials, and they are not stored in the task's state.

## Disabling an integration

To disconnect an MCP server, open **Settings** > **Integrations** and select the integration. In **Connections**, select **Manage** for the MCP server connection, then select **Disconnect** and confirm.

Disabling an integration deletes its stored credentials and immediately prevents any new tasks from using it. Existing tasks reload the available integrations when the agent next resumes work. To revoke credentials already in use, revoke them at the provider.

## If an integration fails

If an integration fails, check that its credentials are valid, that they grant access to the requested data, and that the provider's MCP server is reachable. To replace expired credentials, disconnect the integration, then connect the same provider again with new credentials. Agents cannot use the integration until you reconnect it. Once reconnected, it is available to agents that already had it selected.

If Pulumi cannot retrieve or decrypt the stored credentials, the task may fail to start or continue.
