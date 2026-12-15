---
title: Operating infrastructure with agents
title_tag: Operating infrastructure with agents | Pulumi Docs
h1: Operating infrastructure with agents
meta_desc: Operate Pulumi infrastructure with AI agents. Set a trust model, separate identities, and review and recovery practices that apply to any agent.
menu:
  ai:
    name: Best practices
    parent: ai-home
    identifier: ai-best-practices
    weight: 40
aliases: []
---

This section is for platform and operations engineers who give an AI agent access to real infrastructure for investigations, routine changes, and support work. The agent can be [Neo](/docs/ai/agents/), a Pulumi Agent your team created, or a third-party coding agent or custom harness that uses the Pulumi CLI, the Pulumi MCP server, or your own automation. The practices apply to all of them.

Where a Pulumi Cloud feature does part of the job, each page explains the feature and the practice behind it, so you can apply the practice in a harness you run yourself. The pages link to the concept and reference pages for the mechanics instead of repeating them.

## The operating model

An agent that proposes a change is safer than one that commits it. Four habits follow from that:

1. **Give each agent its own identity.** Access, audit entries, and revocation then belong to the agent, not to a person who happened to start it. See [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/).
1. **Route changes through review.** The agent prepares a pull request with preview output, a person reviews it, and a pipeline applies it. See [The change path](/docs/ai/guides/best-practices/change-path/).
1. **Enforce limits with controls, not instructions.** Instructions guide an agent but don't restrict what its credentials can do. The [table below](#what-each-control-enforces) lists what each control does.
1. **Plan for recovery.** Protect the stacks that matter, keep a way in that doesn't depend on the agent, and know which commands to keep from it. See [Protect critical stacks](/docs/ai/guides/best-practices/protect-critical-stacks/) and [Recovery and limits](/docs/ai/guides/best-practices/recovery-and-limits/).

## The trust ladder

Give an agent more autonomy one step at a time, and per tier of stack, not all at once.

```mermaid
flowchart LR
    A["Investigate<br/>read-only"] --> B["Propose<br/>pull request with preview"] --> C["Apply<br/>low-risk tiers only"]
```

| Step | What the agent does | Put this in place first |
| --- | --- | --- |
| Investigate | Reads stacks, resources, and logs, and runs previews. It changes nothing. | A read-only Pulumi Cloud role, and read-only credentials for every connected cloud or tool. Neo's **Read-only** mode blocks Pulumi Cloud writes but doesn't restrict connected credentials. |
| Propose | Changes code, runs a preview, and opens a pull request for a person to review. | Branch protection in your version control system that requires a person to approve before merge. |
| Apply | Applies changes on its own, only in tiers where a mistake is cheap to undo. | A role and credentials scoped to those stacks, [protected resources](/docs/ai/guides/best-practices/protect-critical-stacks/), [policy enforcement](/docs/discovery-governance/concepts/policy-as-code/policies/), and an [approval mode](/docs/ai/agents/permissions/#separate-approvals-from-access) that suits the tier. |

Before you move an agent up a step, review a run of its recent work at the current step, such as the pull requests it opened and the previews it ran, and confirm the controls for the next step exist. Move it back down when its work needs more correction than review.

## What each control enforces

Several controls look similar but enforce different things. The agent's credentials are the only limit on what it can do in a connected system.

| Control | What it enforces | What it doesn't |
| --- | --- | --- |
| [Instructions](/docs/ai/agents/instructions/) | Nothing. They guide the agent's work. | They don't restrict credential permissions or enforce a policy. |
| [Approval modes](/docs/ai/agents/permissions/#separate-approvals-from-access) | When the agent asks you before an action, such as previews, deployments, and state-changing imports. | They don't check every shell command or integration call. A write that the agent's credentials allow can happen without an approval request, even in **Manual** mode. |
| [Read-only mode](/docs/ai/agents/permissions/#the-core-invariant) (Neo) | Blocks Pulumi Cloud writes for the task. | It doesn't restrict the credentials of connected tools. |
| [Pulumi Cloud roles](/docs/ai/agents/permissions/#scope-pulumi-cloud-access) | Access to stacks, ESC environments, deployment settings, policy results, cloud accounts, and audit logs. Pulumi checks permissions each time a task accesses a resource. | They don't limit what connected cloud credentials can do. |
| [Connected credentials](/docs/ai/agents/permissions/#scope-credentials-for-connected-tools) | What the agent can do in AWS, Azure, Google Cloud, or another connected system. | They don't limit Pulumi Cloud access. |
| [ESC open approvals](/docs/esc/concepts/approvals/#open-approvals) | Review before anyone with `open` permission can open an environment and read its secrets and credentials. | They don't limit what the opened credentials can do. |
| [Policy packs](/docs/discovery-governance/concepts/policy-as-code/policies/) | `mandatory` policies stop a deployment that violates them. `advisory` policies only warn. | They evaluate resources during an update, not the commands an agent can run. |
| [Delivery gates](/docs/delivery/concepts/stages-and-gates/) | Hold a release at a stage until the gate's rule passes. | They govern promotion through a pipeline, not direct commands. |
| [`protect`](/docs/iac/concepts/resources/options/protect/) | A deployment that would delete a protected resource, including by replacing it, fails. | It doesn't prevent changes that don't delete the resource. |

## Pages in this section

- [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/): give each agent its own identity, with short-lived credentials and scoped access.
- [The change path](/docs/ai/guides/best-practices/change-path/): pull requests, preview evidence, and gated promotion.
- [Protect critical stacks](/docs/ai/guides/best-practices/protect-critical-stacks/): tier your stacks and keep a break-glass path.
- [Recovery and limits](/docs/ai/guides/best-practices/recovery-and-limits/): interrupted updates, state backups, and commands to keep from agents.
- [Support and incident workflows](/docs/ai/guides/best-practices/support-and-incident-workflows/): alerts, read-only investigation, drift, and handing off to a person.
- [Governance and audit](/docs/ai/guides/best-practices/governance-and-audit/): model providers, redaction limits, and what the audit log records.
