---
title_tag: Protect critical stacks from agents | Pulumi Docs
meta_desc: Tier your stacks, protect critical resources, and keep a break-glass path that doesn't depend on the systems an agent uses.
title: Protect critical stacks
h1: Protect critical stacks from agents
menu:
  ai:
    name: Protect critical stacks
    parent: ai-best-practices
    identifier: ai-best-practices-protect
    weight: 30
aliases: []
---

An agent's mistakes cost more on some stacks than on others. Decide which of your stacks are critical, put your strongest controls on those, and make sure you can recover them without the agent or the systems it uses.

## Tier your stacks

Sort your stacks into a few tiers by how much a mistake would cost, then decide the most an agent may do in each one. Here's an example to adapt to your organization:

| Tier | Examples | Most an agent may do |
| --- | --- | --- |
| Critical | Production data stores, shared networking, identity, and secrets infrastructure | Investigate, or propose through a pull request. A person applies the change. |
| Standard | Production application stacks | Propose through a pull request. A pipeline applies it after review and a gate. |
| Low risk | Development and test stacks | Apply changes in **Balanced** or **Auto** mode, within a scoped role. |

Then set up the controls to match each tier: the agent's role, the [Run as identity](/docs/deployments/concepts/settings/pulumi-cloud-role/) of the stack's deployments, the ESC environments it can open, and the gates on promotion. [The change path](/docs/ai/guides/best-practices/change-path/) covers these controls.

## Protect critical resources

The [`protect`](/docs/iac/concepts/resources/options/protect/) resource option keeps a resource from being deleted. You can't delete a protected resource directly, and any deployment that would delete it, including by replacing it, fails with an error. Use it for stateful resources that are hard to recreate, such as databases and storage buckets. If you set it from stack configuration, you can protect the resource in production and still tear down your development stacks.

The [`retainOnDelete`](/docs/iac/concepts/resources/options/retainondelete/) option works differently. When Pulumi deletes or replaces the resource, it doesn't call the provider's `Delete` method, so the resource stays in the cloud and leaves the Pulumi state. Use it when you'd rather have a leftover resource to clean up than lose the data in it.

Both options live in the program, so an agent that can edit the program can also remove them. When a pull request changes either one, review it as carefully as you would a deletion.

## Lock in a reviewed plan

An [update plan](/docs/iac/operations/stack-management/update-plans/) limits a later update to the operations in a saved preview, and the update fails if anything departs from the plan. Use one on your critical stacks so that what gets applied is what the reviewer saw. To combine plans with targeted updates, drift detection, and CI gating, see [protecting against undesired changes](/docs/iac/operations/stack-management/protecting-against-undesired-changes/).

## Enforce guardrails with policy

[Policy packs](/docs/discovery-governance/concepts/policy-as-code/policy-packs/) evaluate resources during an update. A `mandatory` policy stops a deployment that violates it, while an `advisory` policy only reports a warning. If you can't count on a reviewer to catch something every time, such as a forbidden resource type or a missing required setting, write a mandatory policy for it. The policy applies whether a person or an agent wrote the change. Some enforcement levels require particular editions when policies are managed centrally. See [Policies](/docs/discovery-governance/concepts/policy-as-code/policies/).

## Protect what the agent depends on

An agent's own access depends on infrastructure that it might be able to change:

- The identity provider and [OIDC issuers](/docs/administration/concepts/oidc-issuers/) that issue its tokens
- The secrets store and the ESC environments that hold its credentials
- The version control system that holds its code and reviews
- The state backend that records what exists

Keep all of these in the critical tier. An agent that can change its own trust or access can widen it without review, so don't give its role permission to manage organization resources such as teams, members, or OIDC issuers. The same goes for a deployment's service principal: it can manage those resources only if its role includes those permissions, so leave them out unless the work requires them.

## Keep a break-glass path

At some point, you may need to act when the agent, or something it depends on, is unavailable or can't be trusted. Prepare for that ahead of time:

1. Keep direct, elevated production access behind an audited break-glass process, and use a break-glass user as the owner of stacks your automation creates. See [Least privilege](/docs/administration/guides/least-privilege/#not-everyone-needs-full-access-everywhere).
1. Make sure a person can revoke the agent's access without the agent. Deleting an organization token needs a user credential and immediately revokes the token's access. For a Pulumi Agent, [pause or delete it](/docs/ai/agents/manage/#pause-future-work-and-stop-current-work).
1. Keep a recent [state backup](/docs/ai/guides/best-practices/recovery-and-limits/#back-up-and-restore-state) of critical stacks.

## Next steps

- [Recovery and limits](/docs/ai/guides/best-practices/recovery-and-limits/)
- [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/)
