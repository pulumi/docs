---
title: Connect Grafana
title_tag: Connect Grafana | Pulumi Agents
h1: Connect Grafana
meta_desc: Connect Grafana to Pulumi Agents with a service account token supplied by Pulumi ESC so agents can query metrics, logs, and traces with gcx.
menu:
    ai:
        name: Grafana
        parent: ai-integrations-cli
        weight: 14
---

Connect Grafana so an agent can read dashboards and query metrics, logs, and traces with the Grafana CLI (`gcx`). [Pulumi ESC](/docs/esc/) supplies the instance URL and a service account token whenever the agent runs `gcx`.

The integration supports Grafana Cloud, and Grafana 12 or later at an HTTPS URL that the agent can reach, including self-hosted Grafana and Azure Managed Grafana. For a private instance, the agent's runtime must already have a network route to the instance. The integration does not create one. The integration does not support Grafana Assistant or the Grafana Cloud management APIs.

## Create a service account token

On Azure Managed Grafana, an administrator must enable service accounts before you start: in the Azure portal, open the workspace, select **Settings** > **Configuration**, and turn on **API keys and service accounts**. See [service accounts in Azure Managed Grafana](https://learn.microsoft.com/en-us/azure/managed-grafana/how-to-service-accounts).

1. In Grafana, create a service account with the **Viewer** role.
1. Give the service account access to only the data sources and dashboards the agent needs. The token's Grafana permissions determine which queries succeed.
1. Create a token for the service account. On Azure Managed Grafana, a new token expires after one day by default, so set the token to last as long as you plan to use the connection.

See [Choose integration permissions](/docs/ai/agents/permissions/#scope-credentials-for-connected-tools) to decide which access to grant.

## Prepare an ESC environment

Create an ESC environment, such as `integrations/grafana-production`, that sets the instance URL and the token:

```yaml
values:
  environmentVariables:
    GRAFANA_SERVER: https://your-stack.grafana.net
    GRAFANA_TOKEN:
      fn::secret: <service-account-token>
  files:
    GCX_CONFIG: |
      version: 1
      stacks:
        default:
          grafana:
            org-id: 1
      contexts:
        default:
          stack: default
      current-context: default
```

- `GRAFANA_SERVER` is the instance's HTTPS URL. For Azure Managed Grafana, use the **Endpoint** value on the workspace's **Overview** page.
- `GRAFANA_TOKEN` is the service account token. Store it with `fn::secret`.
- `files.GCX_CONFIG` gives each command its own configuration file, so saved local `gcx` settings do not carry over between connections. The example file sets the Grafana organization ID to `1`, the default organization. Keep credentials out of this file.
- On self-hosted Grafana, set `GRAFANA_ORG_ID` under `environmentVariables` only if the service account belongs to an organization other than `1`.
- On Grafana Cloud, `gcx` discovers the stack ID. Set `GRAFANA_STACK_ID` to the stack's numeric ID only if discovery fails.

Use a separate ESC environment and connection for each Grafana instance.

Grant the agent's Pulumi Cloud role [permission to open the environment](/docs/ai/agents/permissions/#scope-pulumi-cloud-access), so ESC can supply the token to `gcx`. For a Neo task, the user who runs it needs that permission instead.

## Connect the environment

To connect Grafana, you need permission to manage organization integrations (`org_integrations:update`):

{{% agent-cli-connection tool="Grafana" %}}

For example, name the connection `grafana-production` and identify the instance in its notes.

## Use the connection

In the [assignment](/docs/ai/agents/configure/#save-and-assign-a-task), include the connection name and the dashboards, services, or time range to investigate. The agent first lists the instance's data sources, then queries each one with the command for its type: `gcx metrics` for Prometheus, `gcx logs` for Loki, `gcx traces` for Tempo, and `gcx datasources <type>` for other types, such as Azure Monitor.

To rotate the token, update `GRAFANA_TOKEN` in the ESC environment. The agent uses the new token the next time it runs `gcx`.
