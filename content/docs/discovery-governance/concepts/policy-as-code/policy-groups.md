---
title: Policy groups
title_tag: "Policy Groups | Pulumi Policies"
h1: Policy groups
meta_desc: Learn how to organize and apply policy packs using policy groups to enforce compliance across stacks and cloud accounts.
menu:
  discovery-governance:
    name: Policy groups
    parent: dg-concepts-policy-as-code
    weight: 30
aliases:
  - /docs/insights/policy/preventative-vs-audit-policies/
  - /docs/insights/preventative-vs-audit-policies/
  - /docs/insights/policy/policy-packs/preventative-vs-audit-policies/
  - /docs/using-pulumi/crossguard/core-concepts/
  - /docs/insights/policy/policy-groups/
  - /docs/discovery-governance/policy/policy-groups/
  - /docs/support/faq/policies/
  - /docs/insights/policy/policy-as-code/faq/
  - /docs/insights/policy/faq/
  - /docs/iac/crossguard/faq/
  - /docs/guides/crossguard/faq/
  - /docs/using-pulumi/crossguard/faq/
  - /docs/iac/packages-and-automation/crossguard/faq/
  - /docs/iac/using-pulumi/crossguard/faq/
pulumi_cloud_feature: preventative-policies
---

Policy groups organize one or more policy packs and apply them to specific stacks or cloud accounts. They determine when and where policies are enforced across your organization. You can add stacks and accounts to a group individually, or add every stack or account with matching tags by using a [tag rule](#tag-rules).

## Types of policy groups

Pulumi Policies provides two types of policy groups, each designed for a different enforcement pattern:

- <a id="preventative-policy-groups"></a>**Preventative policy groups** apply to Pulumi stacks and run before any resource is deployed. They act as guardrails during `pulumi preview` and `pulumi up`, evaluating the resources your program declares and reporting violations in the same command the developer was already running. Because they run ahead of the deployment, a policy set to `mandatory` enforcement stops a non-compliant change before it reaches your cloud provider. They see only the resources Pulumi manages.

- <a id="audit-policy-groups"></a>**Audit policy groups** continuously monitor compliance for both Pulumi stacks and [cloud accounts](/docs/discovery-governance/concepts/discovery/cloud-accounts/). For stacks, they evaluate each stack's last deployed state as soon as the stack and a policy pack are in the group, without a new deployment, and again after each successful update. For cloud accounts, they scan on a schedule and cover every resource in the account, including resources created by hand, by another tool, or by a cloud service itself. Audit groups report violations rather than blocking them, which makes them the safest place to measure a new policy's impact before you enforce it anywhere.

At a glance:

| | Preventative | Audit |
|:-------------------------|:----------------------------------------|:-------------------------------------------------------------|
| **Applies to** | Pulumi stacks | Pulumi stacks and cloud accounts |
| **When it runs** | During `pulumi preview` and `pulumi up` | When a stack joins the group, on stack updates, and on a schedule for cloud accounts |
| **What it sees** | Resources Pulumi manages | Stack state, plus every resource in a connected cloud account |
| **Blocks deployments** | Yes, with `mandatory` enforcement | No, findings are reported for you to act on |

For guidance on which type to use, how to set enforcement levels, and how to roll policies out across an organization, see [Best practices](#best-practices).

### Changing a policy group's type

A policy group's type is set when you create it and can't be changed. To switch a policy group from one type to the other, replace it:

1. Create a policy group of the type you want.
1. Add the same stacks, accounts, tag rules, and policy packs to it, including each pack's configuration.
1. [Delete the old policy group](#deleting-a-policy-group).

Create the replacement before you delete the old group, so that your stacks stay covered throughout.

The [default policy groups](#default-policy-groups) can't be deleted, so they can't be replaced this way.

## Deleting a policy group

Deleting a policy group also deletes its policy findings, both open and closed, along with their history. A finding may be kept if another policy group applies the same policy to the same stack or account, in which case it moves to that group. If you need a record of a group's findings, save it before you delete the group.

## Tag rules

A tag rule adds every stack or cloud account with matching tags to a policy group, and keeps its membership current as tags change. For example, a rule matching `env: prod` adds each new production stack to your production policy group automatically.

To add a tag rule, open the policy group in the Pulumi Cloud console and select **Match by tags**.

## Default policy groups

Every organization has two policy groups that Pulumi creates and maintains for you, one of each type:

| Policy group | Type | Joins automatically |
|:--------------------------------|:----------------|:-------------------------------------------|
| `default-policy-group` | Preventative | Every stack in the organization |
| `default-accounts-policy-group` | Audit | Every cloud account connected to Discovery |

New stacks and newly connected cloud accounts join the matching default group as they are created. You can remove a stack or account from its default group at any time, the same way you would with any other policy group. Because `default-accounts-policy-group` is an audit group, you can also add stacks to it, though none are added automatically.

In the Pulumi Cloud console, the Policy Groups tab lists both default groups with a badge marking them as defaults. From the CLI, [`pulumi policy enable`](/docs/iac/cli/commands/pulumi_policy_enable/) and [`pulumi policy disable`](/docs/iac/cli/commands/pulumi_policy_disable/) act on the default policy group when you omit `--policy-group`.

### Adding policy packs to the default preventative group

{{% notes type="warning" %}}
Be careful when changing the default policy group. `default-policy-group` is a preventative group that contains every stack in your organization. A policy pack added there takes effect on the next `pulumi preview` or `pulumi up` for every stack, and any policy set to `mandatory` starts blocking deployments immediately. There is no gradual rollout, and you cannot soften the impact afterward by converting the group to an audit group. The pack's runtime also becomes a requirement for everyone: because Pulumi's pre-built policy packs all run on Node.js, adding one means every machine that runs Pulumi needs Node.js installed.
{{% /notes %}}

To roll out a new policy pack safely, add it to a purpose-built audit policy group first, review the findings, then move it to `default-policy-group` once you understand its impact. See [Best practices](#best-practices).

Adding a policy pack to `default-policy-group` also makes that pack's [runtime](/docs/discovery-governance/concepts/policy-as-code/policy-packs/#runtime-requirements) a prerequisite for everyone who runs Pulumi against any stack in your organization. Pulumi's pre-built policy packs all run on Node.js, so enabling one for every stack means every developer machine and CI runner needs Node.js installed, whatever language the Pulumi programs themselves are written in.

### Managing the default policy groups programmatically

The default groups are fixed in identity and mutable only in membership. You can change what is in them; you cannot change what they are. These limits apply no matter how you make the change, including from the Pulumi Cloud console.

| Operation | [REST API](/docs/reference/cloud-rest-api/policy-groups/) | [Pulumi Cloud provider](/registry/packages/pulumiservice/) |
|:-----------------------------|:--------------------------------------------|:---------------------------------------------------------------------------------------------------------------|
| Add or remove stacks | Yes: [`addStack` and `removeStack`](/docs/reference/cloud-rest-api/policy-groups/#patch-apiorgsorgnamepolicygroupspolicygroup) | Yes: [`PolicyGroupStackAttachment`](/registry/packages/pulumiservice/api-docs/api/policygroupstackattachment/) |
| Add or remove cloud accounts | Yes: [`addInsightsAccount` and `removeInsightsAccount`](/docs/reference/cloud-rest-api/policy-groups/#patch-apiorgsorgnamepolicygroupspolicygroup) | Yes: [`PolicyGroupInsightsAccountAttachment`](/registry/packages/pulumiservice/api-docs/api/policygroupinsightsaccountattachment/) |
| Add or remove policy packs | Yes: [`addPolicyPack` and `removePolicyPack`](/docs/reference/cloud-rest-api/policy-groups/#patch-apiorgsorgnamepolicygroupspolicygroup) | No |
| Rename the group | No | No |
| Change the group's type, for example from audit to preventative | No: [an update request](/docs/reference/cloud-rest-api/policy-groups/#patch-apiorgsorgnamepolicygroupspolicygroup) has no field for it | No |
| Delete the group | No: [`DELETE`](/docs/reference/cloud-rest-api/policy-groups/#delete-apiorgsorgnamepolicygroupspolicygroup) rejects a default group | No |

With the REST API, a single [`PATCH`](/docs/reference/cloud-rest-api/policy-groups/#patch-apiorgsorgnamepolicygroupspolicygroup) request adds or removes stacks, accounts, and policy packs, one membership per `add*` or `remove*` field. To apply several changes at once, [`PATCH .../batch`](/docs/reference/cloud-rest-api/policy-groups/#patch-apiorgsorgnamepolicygroupspolicygroupbatch) accepts an array of the same request bodies.

With Pulumi IaC, each attachment resource manages a single membership, so you can declare one against a default group without taking ownership of the group itself. The provider has no resource for attaching a policy pack to an existing policy group, so policy pack membership on a default group has to be managed from the console, the CLI, or the REST API. The provider also cannot rename a default group or change its type: both properties force a replacement on the `PolicyGroup` resource, and replacing a group means deleting it first, which Pulumi Cloud rejects for a default group.

Because `default-policy-group` cannot be deleted, renamed, or converted to an audit group, what you change to stop it from blocking deployments is its policy packs: remove them, disable them with [`pulumi policy disable`](/docs/iac/cli/commands/pulumi_policy_disable/), or set their policies to advisory.

{{% notes type="warning" %}}
Do not manage a default policy group with the [`PolicyGroup`](/registry/packages/pulumiservice/api-docs/policygroup/) resource. That resource owns the group's lifecycle, so `pulumi destroy` attempts to delete it, and its `policyPacks` property replaces the group's entire list of policy packs. Use the attachment resources to manage membership instead.
{{% /notes %}}

## Enforcement levels

Policies within policy groups can have different enforcement levels:

- **Advisory:** Issues warnings but allows deployments to proceed. Useful for testing new policies or providing informational guidance.
- **Mandatory:** Blocks deployments when violations are detected. Use for critical security, compliance, or cost policies.

## How policy groups are applied

### Local policy packs

The Pulumi CLI always runs the policy packs that Pulumi Cloud enforces on a stack.
If you also pass a policy pack with `--policy-pack`, the CLI runs it in addition to the enforced packs.
A mandatory violation from any of them stops the update.

### Stacks and accounts in more than one group

When a stack or cloud account belongs to several policy groups, Pulumi Cloud combines the policy packs from all of them and runs each pack once per update.
If the groups require different versions of the same pack, only the newest version runs.
For example, if `production-stacks` requires version 2 of `aws-policies` and `platform-stacks` requires version 4, a stack in both groups runs only version 4.
If the groups require the same version with different configuration, the most recently modified configuration applies.

To see which policy groups a stack belongs to and which policy packs a preview or update will run, open the stack's **Settings** tab in Pulumi Cloud.

### Import and refresh

Policy packs don't run during `pulumi stack import`, which changes the state file without changing any resources.
`pulumi refresh` also changes no resources: it records their current state, including any settings that violate a policy.
In both cases, the next update brings the resources back in line with your program, and that update succeeds only if the program complies with the required policy packs.

### Existing resources that fall out of compliance

When you add a policy pack that existing resources violate, the effect depends on the group type.
In a preventative group, the stack's next preview or update fails until you fix the resources, though you can still destroy the stack.
If a resource can't be fixed right away, a [policy exception](/docs/discovery-governance/concepts/policy-as-code/policy-exceptions/) can exempt it, with a recorded reason, so the stack can be updated again.
In an audit group, the violations are reported as findings and nothing is blocked.

## Run audit policy groups on customer-managed runners

{{< pulumi-cloud "customer-managed-runners" "named" />}}

Audit policy groups run their evaluations on Pulumi-managed runners by default. To evaluate policies inside your own infrastructure, select a [customer-managed runner](/docs/administration/concepts/customer-managed-runners/) pool for the audit policy group. If the group has no pool set, it uses the organization default pool, and then the Pulumi hosted pool.

Only audit policy groups run on a runner pool. Preventative policy groups run inside `pulumi preview` and `pulumi up` wherever the CLI runs.

For setup steps, see [Run scans and policy evaluations on customer-managed runners](/docs/discovery-governance/operations/customer-managed-runners/).

## Managing policy groups at scale with ESC

<a id="esc-environments"></a>Once you have more than a handful of policy groups, keeping their configuration in sync becomes the hard part. Policy packs in a policy group can reference [Pulumi ESC](/docs/esc/) environments, which lets you define that configuration once and share it across every group that needs it, instead of editing each group separately.

When you attach an ESC environment to a policy pack, values from the environment's [`policyConfig`](/docs/esc/concepts/outputs/#policyconfig) and [`environmentVariables`](/docs/esc/concepts/outputs/#environmentvariables) are available to the policy pack at runtime. Updating the environment updates every policy group that references it.

Environment references support [versioning and tagging](/docs/esc/concepts/versioning/), so a configuration change does not have to reach every group at once. Pin a reference to a specific revision or tag, such as `my-env@stable` or `my-env@v1`, to control when the change takes effect. This pairs well with tiered policy groups: point production at a pinned tag and lower environments at the moving one, so changes are exercised before they reach the stacks that matter most.

## Best practices

### Choosing a policy group type

<a id="when-to-use-each-type"></a>Prefer preventative policy groups wherever you can. Catching a problem before the resource is provisioned is the cheapest possible outcome: nothing is created, nothing has to be remediated, and no insecure resource ever exists, even briefly. The developer also sees the violation in the `pulumi preview` or `pulumi up` they were already running, rather than in a report someone reads days later.

Audit policy groups are the right choice in three situations:

- **Your infrastructure isn't all managed by Pulumi.** Preventative policies only see resources that Pulumi manages, so if people in your organization still make changes by hand in the cloud console with any regularity, or use other infrastructure tools, an audit group is the only way to evaluate those resources at all.

- **You are adopting policy for the first time.** An audit group gives you a full catalog of what is already non-compliant before you decide what to enforce. That is a far better starting point than turning on preventative policies and discovering the same backlog one blocked deployment at a time.

- **The teams hitting the policy may not be able to act on it.** A preventative policy is only useful if the person it blocks knows what to do next. Blocking a deployment on a violation a team lacks the context to resolve produces confusion and workarounds rather than compliance.

### Choosing an enforcement level

Match the [enforcement level](#enforcement-levels) to what the environment actually requires, rather than applying the same strictness everywhere.

In development, test, and other lower environments, advisory enforcement is usually the better default. The warnings still tell developers what the standards are, but nobody is blocked from trying something out. Strict controls in these environments are often unnecessary and sometimes counterproductive, since discouraging experimentation costs more than the risk it removes.

Reserve mandatory enforcement for environments that genuinely need strong controls: those holding sensitive data, serving production traffic, or falling within the scope of an audit. There, the cost of a violation reaching the environment is high enough to justify stopping the deployment.

Because enforcement levels are set per policy pack, and per policy within a pack, the usual way to express this is with a separate policy group for each environment tier: one group covering lower-environment stacks where the packs are advisory, and another covering production stacks where the critical packs are mandatory. Give each group a [tag rule](#tag-rules) on an environment tag, such as `env`, so new stacks land in the right tier as soon as they're tagged.

### Adopting policy across an organization

With [policy exceptions](/docs/discovery-governance/concepts/policy-as-code/policy-exceptions/), a policy can be mandatory before every existing violation is fixed: a team that hits a violation it can't fix yet requests an exception with a reason instead of being blocked. A rollout can move to mandatory enforcement early:

1. **Measure first if you need to.** If you're unsure what a policy pack would flag, add it to an audit group that covers your cloud accounts and stacks. Nothing is blocked, and after the first scan you have an inventory of existing violations to share with teams before enforcing anything.

1. **Make policies mandatory within a preventive policy group.** Teams that encounter a violation they can't yet fix create an exception that records why, with an expiry for violations they plan to fix.

1. **Choose how exceptions are granted.** With **No approval**, developers create their own exceptions and continue deploying. Every exception is still recorded and can be removed at any time. Its violations will be blocked again starting with the next update. This suits policies expected to need many exceptions. With **Approval required**, each exception waits for a reviewer, which suits sensitive policies or those expected to need few exceptions. You can switch between the two at any time.

## Next steps

- [Create and configure policy groups](/docs/discovery-governance/get-started/enforce-policy-as-code/)
- [View and manage policy findings](/docs/discovery-governance/operations/policy-findings/)
- [Check policy pack runtime requirements](/docs/discovery-governance/concepts/policy-as-code/policy-packs/#runtime-requirements)
- [Write custom policy packs](/docs/discovery-governance/guides/write-a-policy-pack/)
