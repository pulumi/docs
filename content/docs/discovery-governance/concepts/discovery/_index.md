---
title: Discovery
title_tag: "Discovery Overview | Discovery & governance"
meta_desc: Discover and manage all your cloud infrastructure with Pulumi's Discovery feature—scan cloud accounts, explore resources, and gain complete visibility.
h1: Discovery
menu:
  discovery-governance:
    name: Discovery
    parent: dg-concepts
    identifier: dg-concepts-discovery
    weight: 10
aliases:
- /docs/intro/insights/
- /docs/pulumi-cloud/insights/
- /docs/insights/concepts/
- /docs/insights/concepts/how-insights-works/
- /docs/insights/discovery/
- /docs/discovery-governance/discovery/
pulumi_cloud_feature: insights-discovery
---

Pulumi's Discovery feature enables organizations to gain complete visibility into their cloud infrastructure by scanning cloud provider accounts and building a comprehensive inventory of all resources—regardless of how those resources were created or are currently managed.

## How discovery works

Discovery integrates with [Pulumi ESC (Environments, Secrets, and Configuration)](/docs/esc/) to securely manage credentials and scan your cloud infrastructure. The process involves:

1. **Account management**: Create and configure [cloud accounts](/docs/discovery-governance/concepts/discovery/cloud-accounts/) under **Resources** > **Discovery** in Pulumi Cloud, where you can view scan status, monitor progress, and manage settings.

2. **Resource scanning**: Discovery authenticates to your cloud provider using credentials from ESC, then identifies resources, collects metadata, records relationships, and updates the resource graph with the latest state.

3. **Exploration**: Once scanning completes, explore your infrastructure through [Resource Search](/docs/discovery-governance/guides/search-resources/), which provides powerful filtering, grouping, and natural language queries via [Pulumi Neo](/docs/ai/).

4. **Import**: Use [Visual Import](/docs/discovery-governance/guides/visual-import/) to convert discovered resources into Pulumi IaC code, bringing unmanaged infrastructure under automated management.

5. **Migration**: [Discovered stacks](/docs/discovery-governance/concepts/discovery/discovered-stacks/) automatically group resources managed by CloudFormation and ARM into stacks in Pulumi Cloud, with a per-resource [migration path to Pulumi](/docs/discovery-governance/guides/migrate-discovered-stack/).

### Account hierarchies

Discovery automatically creates child accounts when applicable. For AWS, each selected region becomes a child account under the main parent account, making it easy to manage resources across regions. Actions performed on parent accounts (like scanning or deletion) cascade to all children, while individual child accounts can be managed independently.

## Key capabilities

### Resource search and exploration

The Resource Search interface provides:

- **Advanced search**: Query resources by name, type, stack, project, properties, and more using a rich query syntax
- **Filtering and grouping**: Organize resources by dragging column headers to create custom views
- **Column customization**: Show or hide information to focus on what matters
- **Favorites**: Save and share custom views with your team
- **AI assist**: Use natural language queries to find resources (e.g., "How many VPCs do I have?")

Resources are displayed in a paginated table showing up to 10,000 results. For larger datasets, use the [Data Export](/docs/discovery-governance/guides/export-resource-data/) feature or the [Pulumi Cloud REST API](/docs/reference/cloud-rest-api/resource-search/).

### Resource relationships

Discovery maintains a graph of relationships between resources, tracking connections like S3 buckets and their bucket policies, virtual machines and attached storage, or network interfaces and security groups. These relationships are visible on the **Resources** page and help you understand infrastructure dependencies.

### Unified resources

When a resource exists in multiple sources (IaC stacks and Discovery scans), Pulumi Cloud consolidates them in search results, indicated by a spoke icon. This reduces duplicate entries while ensuring all sources matching your query are considered.

### Managed by attribute

The **Managed By** column categorizes resources as either:

- **Pulumi**: Resources provisioned and tracked through Pulumi stacks
- **Other**: Resources detected by Discovery but not managed by any Pulumi stack

This helps identify which infrastructure is under IaC management and which could benefit from being imported.

## Access controls

Resource search is available to all organization members, but users can only see and query resources they have [permission](/docs/administration/concepts/rbac/permission-sets/#stack-permission-sets) to access:

- Organization admins have access to all resources
- Members who can read every stack can query all resources. That includes every member in the Essentials edition, and in the Pro and Enterprise editions, every member whose [default role](/docs/administration/concepts/rbac/default-roles/) is `Reader`, `Builder`, or `Maintainer`
- Otherwise, members can only query resources in stacks they can read through their role, their teams, or entity access

## Next steps

- [Get started with Discovery](/docs/discovery-governance/get-started/)

## Learn more

- [Connect cloud accounts in bulk](/docs/discovery-governance/guides/connect-cloud-accounts/)
- [Create and manage cloud accounts](/docs/discovery-governance/concepts/discovery/cloud-accounts/)
- [Learn Resource Search syntax](/docs/discovery-governance/guides/search-resources/)
- [Explore discovered stacks](/docs/discovery-governance/concepts/discovery/discovered-stacks/)
- [Import resources into Pulumi IaC](/docs/discovery-governance/guides/visual-import/)
- [Export resource data](/docs/discovery-governance/guides/export-resource-data/)
