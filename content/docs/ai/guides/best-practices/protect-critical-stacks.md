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

An agent's mistakes cost more on some stacks than on others. Decide which stacks are critical, put the strongest controls on them, and keep a way to recover that doesn't depend on the agent or the systems it uses.

## Tier your stacks

Sort your stacks into a few tiers by the cost of a mistake, then decide the most an agent may do in each one. The tiers below are an example, so adjust them to your organization.

| Tier | Examples | Most an agent may do |
| --- | --- | --- |
| Critical | Production data stores, shared networking, identity, and secrets infrastructure | Investigate, or propose through a pull request. A person applies the change. |
| Standard | Production application stacks | Propose through a pull request. A pipeline applies it after review and a gate. |
| Low risk | Development and test stacks | Apply changes in **Balanced** or **Auto** mode, within a scoped role. |

Express the tier in the controls: the agent's role, the [Run as identity](/docs/deployments/concepts/settings/pulumi-cloud-role/) of the stack's deployments, the ESC environments it can open, and the gates on promotion. See [The change path](/docs/ai/guides/best-practices/change-path/) for those controls.

## Protect critical resources

The [`protect`](/docs/iac/concepts/resources/options/protect/) resource option marks a resource as protected. A protected resource can't be deleted directly, and any deployment that would delete it, including by replacing it, fails with an error. Apply it to stateful, hard-to-recreate resources such as databases and storage buckets. Drive it from stack configuration so production stacks protect the resource while development stacks can still be torn down.

The [`retainOnDelete`](/docs/iac/concepts/resources/options/retainondelete/) option works differently. When Pulumi deletes or replaces the resource, it doesn't call the provider's `Delete` method, so the resource stays in the cloud and leaves the Pulumi state. Use it where losing the data would be worse than leaving the resource behind.

Both options live in the program, so an agent that can edit the program can also remove them. Review changes to these options in a pull request as you would any deletion.

## Lock in a reviewed plan

An [update plan](/docs/iac/operations/stack-management/update-plans/) constrains a later update to the operations in a saved preview. If anything departs from the plan, the update fails. Use one on critical stacks so the update applies what the reviewer saw. The [protecting against undesired changes](/docs/iac/operations/stack-management/protecting-against-undesired-changes/) guide covers this with targeted updates, drift detection, and CI gating.

## Enforce guardrails with policy

[Policy packs](/docs/discovery-governance/concepts/policy-as-code/policy-packs/) evaluate resources during an update. A policy set to `mandatory` stops a deployment that violates it, and `advisory` only reports a warning. Write mandatory policies for the rules you can't leave to a reviewer, such as forbidden resource types or required settings, so they hold whether a person or an agent wrote the change. Some enforcement levels require particular editions when policies are managed centrally. See [Policies](/docs/discovery-governance/concepts/policy-as-code/policies/).

## Protect what the agent depends on

An agent's access depends on infrastructure it could also change:

- The identity provider and [OIDC issuers](/docs/administration/concepts/oidc-issuers/) that issue its tokens
- The secrets store and the ESC environments that hold its credentials
- The version control system that holds its code and reviews
- The state backend that records what exists

Keep these in the critical tier. Don't give an agent's role the permissions to manage organization resources such as teams, members, or OIDC issuers. A deployment's service principal needs a role that includes those permissions to manage them, so leave them out of the role unless the work requires them. An agent that can change its own trust or access can widen it without review.

## Keep a break-glass path

Plan for a day when you need to act and the agent, or something it depends on, isn't available or shouldn't be trusted.

1. Keep direct, elevated production access behind an audited break-glass process, and use a break-glass user as the owner of stacks your automation creates. See [Least privilege](/docs/administration/guides/least-privilege/#not-everyone-needs-full-access-everywhere).
1. Make sure a person can revoke the agent's access without the agent. Deleting an organization token needs a user credential and immediately revokes the token's access. For a Pulumi Agent, [pause or delete it](/docs/ai/agents/manage/#pause-future-work-and-stop-current-work).
1. Keep a recent [state backup](/docs/ai/guides/best-practices/recovery-and-limits/#back-up-and-restore-state) of critical stacks.

## Next steps

- [Recovery and limits](/docs/ai/guides/best-practices/recovery-and-limits/)
- [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/)
