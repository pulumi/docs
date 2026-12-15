---
title_tag: The change path for agent changes | Pulumi Docs
meta_desc: Route agent changes through pull requests with preview output, a final preview before merge, and gated promotion, not direct applies by the agent.
title: The change path
h1: The change path for agent changes
menu:
  ai:
    name: The change path
    parent: ai-best-practices
    identifier: ai-best-practices-change-path
    weight: 20
aliases: []
---

The safest default is that an agent proposes a change and a pipeline applies it, with a person reviewing before it applies. This page describes that path and the Pulumi features you can use at each point. It applies to any agent that can change code, including a harness you run yourself.

```mermaid
flowchart LR
    A[Agent changes code] --> B[Preview output]
    B --> C[Pull request]
    C --> D[Person reviews]
    D --> E[Final preview]
    E --> F[Merge]
    F --> G[Pipeline applies]
```

## Open a pull request with preview evidence

Have the agent change code on a branch, run a preview, and open a pull request that includes the preview output. A reviewer can then judge the actual effect of the change, not only the diff.

- With Pulumi Agents, ask the agent to [run a preview](/docs/ai/agents/previews/) in the task and to [prepare a pull request](/docs/ai/agents/pull-requests/).
- In a harness, have the agent run `pulumi preview` and read the result. See [CLI for agents](/docs/ai/concepts/cli-for-agents/#preview-code-changes) for previewing and reading JSON output.

A reviewer should check the diff for unrelated changes, and check the preview for resource creations, updates, deletions, and replacements, along with any policy results and test output. Some preview values, such as the IDs of new resources, stay unknown until an update. If a preview fails or isn't available, ask the agent to explain what it couldn't validate before you decide whether to proceed. [Review proposed changes](/docs/ai/agents/review-changes/) describes the review in detail.

## Run a final preview before merge

An earlier preview may no longer reflect changes to the code, configuration, or infrastructure, and it doesn't guarantee that an update will succeed. Run a preview against the code you intend to merge. If you need the update to do only what you reviewed, [save the preview as an update plan](/docs/iac/operations/stack-management/update-plans/) and apply the update with that plan. The plan constrains the update to the planned operations, and the update fails if execution departs from it. Read the plan's limitations first, because it can record only information available at preview time.

## Let a pipeline apply the change

Don't have the agent run `pulumi up` itself. After the pull request merges, apply the change through the workflow your team already uses. Approving an action in an agent task doesn't replace repository reviews or deployment approvals.

### Use Pulumi Deployments or your own pipeline

[Pulumi Deployments](/docs/deployments/) runs a deployment as the identity selected in the stack's [**Run as**](/docs/deployments/concepts/settings/pulumi-cloud-role/) setting. When you select a service principal or a team, every deployment runs with exactly its permissions, whoever or whatever starts it. In an organization on the restricted permission mode, a stack with nothing selected refuses to deploy. Select a service principal that has Stack Write on the stack, Stack Read on any stacks it references, and Environment Open on the environments the stack uses, and nothing more. See [Deployment permissions](/docs/deployments/operations/permissions/).

If you apply changes from a pipeline of your own, see the [continuous delivery guides](/docs/iac/operations/continuous-delivery/). Treat any stack a pipeline manages as pipeline-owned, serialize updates per stack, and have agents and people go through the pipeline or run previews only. [Update conflicts](/docs/iac/operations/troubleshooting/update-conflicts/) explains why.

### Gate promotion

Pulumi Deployments doesn't include a built-in approval gate. Put review in front of it with your repository's merge requirements, and add a gate where a release moves between environments. Pulumi offers two features for that.

#### Pulumi Delivery gates

{{< pulumi-cloud "delivery-approvals" "named" />}}

A [Delivery stage](/docs/delivery/concepts/stages-and-gates/) can hold a release until a rule passes. An approval gate names the users or teams who must approve and how many approvals it needs. It shows them a preview of the changes and lets them reject the release. Delivery also supports manual gates, decision gates, and HTTP gates, and you can combine them. A pipeline can [run as your own service principal or a team](/docs/delivery/concepts/identity/), so give it an identity scoped to its stacks. Delivery can also run a [custom agent as a step in a stage](/docs/delivery/concepts/agents/).

#### Pulumi ESC approvals

{{< pulumi-cloud "esc-change-requests" />}}

[Update approvals](/docs/esc/concepts/approvals/#update-approvals) block direct writes to an environment and require a draft that reviewers approve before it applies. [Open approvals](/docs/esc/concepts/approvals/#open-approvals) require review before anyone can open an environment. Use update approvals so an agent can't change an environment's configuration without review, and open approvals so it can't read an environment's credentials without review.

## Choose an approval mode for each tier

An agent's [approval mode](/docs/ai/agents/permissions/#separate-approvals-from-access) controls when it asks you before acting. Match the mode to the tier of stack, and don't rely on it as your only control. Approval modes don't check every shell command or integration call, so a write that the agent's credentials allow can happen without an approval request, even in **Manual** mode. Use roles and credentials to restrict commands such as `pulumi destroy`, `pulumi refresh`, and state commands.

| Mode | What it does | Fits |
| --- | --- | --- |
| **Manual** | Waits for a response to every approval request, including previews, pull requests, and deployments. | Critical tiers, and new agents whose work you haven't yet reviewed. |
| **Balanced** | Approves routine requests automatically and waits for sensitive actions such as `pulumi up`, state-modifying `pulumi import`, and destructive changes. | Standard tiers. |
| **Auto** | Approves action requests automatically. | Low-risk tiers whose roles, credentials, and policies already limit the damage. |

An agent with no saved mode uses **Auto**, including when its configuration shows **Default**. Set a mode explicitly on every agent you create.

## Next steps

- [Protect critical stacks](/docs/ai/guides/best-practices/protect-critical-stacks/)
- [Recovery and limits](/docs/ai/guides/best-practices/recovery-and-limits/)
- [Permissions and approvals](/docs/ai/agents/permissions/)
