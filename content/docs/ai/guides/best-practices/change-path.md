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

The safest default is to have an agent propose a change, a person review it, and a pipeline apply it. That works for any agent that can change code, including a harness you run yourself, and Pulumi has features to help at each point along the way.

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

Have the agent change code on a branch, run a preview, and open a pull request that includes the preview output. That way, the reviewer can see what the change would do to your infrastructure as well as what it does to the code.

- With Pulumi Agents, ask the agent to [run a preview](/docs/ai/agents/previews/) in the task and to [prepare a pull request](/docs/ai/agents/pull-requests/).
- In a harness, have the agent run `pulumi preview` and read the result. See [CLI for agents](/docs/ai/concepts/cli-for-agents/#preview-code-changes) for previewing and reading JSON output.

When you review, look for unrelated changes in the diff, then read the preview for resource creations, updates, deletions, and replacements, along with any policy results and test output. Some preview values, such as the IDs of new resources, aren't known until an update runs. If a preview fails or isn't available, ask the agent to explain what it couldn't validate before you decide whether to proceed. [Review proposed changes](/docs/ai/agents/review-changes/) describes the review in detail.

## Run a final preview before merge

The code, configuration, or infrastructure may have changed since the last preview, so run another one against the code you intend to merge. Even a fresh preview doesn't guarantee a successful update. If you need the update to do only what you reviewed, [save the preview as an update plan](/docs/iac/operations/stack-management/update-plans/) and apply the update with that plan. The plan limits the update to the planned operations, and the update fails if it departs from them. Read up on the limitations of update plans first, because a plan can only record what's known at preview time.

## Let a pipeline apply the change

For critical and standard stacks, don't have the agent run `pulumi up` itself. The exception is a [low-risk stack](/docs/ai/guides/best-practices/protect-critical-stacks/#tier-your-stacks), such as development or test, where an agent with a scoped role can apply changes directly. Everywhere else, once the pull request merges, apply the change through the workflow your team already uses. You still need your repository reviews and deployment approvals, even if someone has approved an action in the agent's task.

### Use Pulumi Deployments or your own pipeline

[Pulumi Deployments](/docs/deployments/) runs a deployment as the identity selected in the stack's [**Run as**](/docs/deployments/concepts/settings/pulumi-cloud-role/) setting. When you select a service principal or a team, every deployment runs with exactly its permissions, no matter who or what starts it. If your organization uses the restricted permission mode, a stack with nothing selected refuses to deploy. Choose a service principal that has only Stack Write on the stack, Stack Read on any stacks it references, and Environment Open on the environments the stack uses. See [Deployment permissions](/docs/deployments/operations/permissions/).

If you apply changes from a pipeline of your own, see the [continuous delivery guides](/docs/iac/operations/continuous-delivery/). If a pipeline manages a stack, treat the pipeline as its owner: run one update at a time per stack, and have both agents and people either go through the pipeline or stick to previews. [Update conflicts](/docs/iac/operations/troubleshooting/update-conflicts/) explains why.

### Gate promotion

Pulumi Deployments doesn't include a built-in approval gate. Use your repository's merge requirements to put a review in front of it, and add a gate where a release moves between environments. Two Pulumi features can help with that.

#### Pulumi Delivery gates

{{< pulumi-cloud "delivery-approvals" "named" />}}

A [Delivery stage](/docs/delivery/concepts/stages-and-gates/) can hold a release until a rule passes. An approval gate names the users or teams who must approve and how many approvals are needed, shows those reviewers a preview of the changes, and lets them reject the release. Delivery also supports manual gates, decision gates, and HTTP gates, and you can combine them. A pipeline can [run as your own service principal or a team](/docs/delivery/concepts/identity/), so give it an identity scoped to its stacks. Delivery can also run a [custom agent as a step in a stage](/docs/delivery/concepts/agents/).

#### Pulumi ESC approvals

{{< pulumi-cloud "esc-change-requests" />}}

[Update approvals](/docs/esc/concepts/approvals/#update-approvals) block direct writes to an environment and require a draft that reviewers approve before it applies. [Open approvals](/docs/esc/concepts/approvals/#open-approvals) require review before anyone can open an environment. With update approvals, an agent can't change an environment's configuration until someone reviews the change. With open approvals, it can't read the environment's credentials until someone agrees to it.

## Choose an approval mode for each tier

An agent's [approval mode](/docs/ai/agents/permissions/#separate-approvals-from-access) controls when it asks you before acting. Match the mode to the tier of stack, but don't make it your only control. Approval modes don't check every shell command or integration call, so even in **Manual** mode, an agent can make a write that its credentials allow without asking you first. Use roles and credentials to restrict commands such as `pulumi destroy`, `pulumi refresh`, and state commands.

| Mode | What it does | Fits |
| --- | --- | --- |
| **Manual** | Waits for a response to every approval request, including previews, pull requests, and deployments. | Critical tiers, and new agents whose work you haven't yet reviewed. |
| **Balanced** | Approves routine requests automatically and waits for sensitive actions such as `pulumi up`, state-modifying `pulumi import`, and destructive changes. | Standard tiers. |
| **Auto** | Approves action requests automatically. | Low-risk tiers whose roles, credentials, and policies already limit the damage. |

Set a mode explicitly on every agent you create. An agent with no saved mode uses **Auto**, even when its configuration shows **Default**.

## Next steps

- [Protect critical stacks](/docs/ai/guides/best-practices/protect-critical-stacks/)
- [Recovery and limits](/docs/ai/guides/best-practices/recovery-and-limits/)
- [Permissions and approvals](/docs/ai/agents/permissions/)
