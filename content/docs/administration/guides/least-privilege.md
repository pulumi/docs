---
title_tag: "Least Privilege on the Pulumi Cloud Platform"
meta_desc: Apply least-privilege access across Pulumi IaC, ESC, automation, and AI agents, from cloud credentials to Pulumi Cloud RBAC and service principals.
title: Least Privilege on the Pulumi Cloud Platform
h1: Least privilege on the Pulumi Cloud Platform
menu:
    administration:
        name: Least Privilege
        parent: administration-guides
        weight: 100
        identifier: administration-guides-least-privilege
aliases:
- /docs/iac/operations/iac-least-privileges/
- /docs/iac/using-pulumi/iac-least-privileges/
- /docs/iac/guides/basics/iac-least-privileges/
- /docs/administration/security-compliance/least-privilege/
---

Least privilege means giving every person, pipeline, agent, and program only the access it needs, and no more.
With Pulumi Cloud as your backend, that access takes two related forms:

- The **cloud provider credentials** your Pulumi programs use to create and change real infrastructure in AWS, Azure, Google Cloud, and elsewhere.
- **Access to Pulumi Cloud itself**, governed by [role-based access control (RBAC)](/docs/administration/concepts/rbac/), which decides who can read state, run updates, and decrypt secrets.

Over-broad cloud credentials can damage running infrastructure, and over-broad Pulumi Cloud access can expose secrets or delete stacks and their state.
This guide works through both, in each place where you make access decisions: your infrastructure code, Pulumi Cloud RBAC, your secrets and configuration in [Pulumi ESC](/docs/esc/), your automation, and the AI agents that work on your infrastructure.

## How a Pulumi program gets its privileges

A Pulumi program is ordinary application code.
It runs on whatever machine invokes it, whether that's a developer's laptop, a CI runner, or an agent's sandbox, and it acts with whatever credentials that machine can reach.
Anything the code and those credentials permit, the program can do, including reading the secrets and configuration it loads at runtime.
None of this is specific to Pulumi; it holds for every infrastructure as code tool.

This has two practical consequences:

1. Whoever can run a program can use the cloud credentials that run has access to. Controlling who runs programs, and where, matters as much as controlling the credentials themselves.
1. Whoever can run a program against an ESC environment can cause its secrets and dynamic credentials to be resolved. The sensitive boundary isn't read access to a stack. It's the ability to open an environment or run an update.

## Prefer short-lived credentials

One principle runs through everything below: wherever you can, use short-lived credentials issued on demand instead of long-lived keys or tokens stored on disk.
Each kind of access has its own mechanism:

- For cloud provider credentials, [ESC login providers](/docs/esc/providers/login/) can exchange an OIDC token for temporary cloud credentials.
- For access to Pulumi Cloud from automation, [OIDC issuers](/docs/administration/guides/oidc-issuers/) let a pipeline authenticate without a stored Pulumi token, and [Pulumi Delivery](#pulumi-delivery) gives each stack update a token that's revoked when the update finishes.

### Enforce a maximum token lifetime

Where you still use stored [access tokens](/docs/administration/concepts/access-tokens/), have an organization admin set an [access token expiry policy](/docs/administration/concepts/access-tokens/#access-token-expiry-policy). Every organization should have one.
Under a policy, personal, organization, and team tokens must have an expiration date within the policy's maximum lifetime, or Pulumi Cloud rejects their requests to your organization.
A token that never expires, or that was created with a longer lifetime, stops working as soon as the policy is saved, so select **Preview affected tokens** before you save to see which organization and team tokens would stop working.
The policy doesn't apply to console sessions or to tokens issued through OIDC token exchange, which are already short-lived.

## Cloud provider credentials

### Broad credentials are often unavoidable

Most Pulumi programs need broad cloud credentials to do their job, as do most infrastructure as code tools that execute locally, such as Terraform and OpenTofu.
A program that stands up a complete workload creates, updates, and deletes resources across many services, so the credentials it runs with tend to be wide-ranging within a target account or subscription.

You can scope cloud IAM more tightly, so a given principal deploys only certain resource types into certain environments.
That's a legitimate way to reduce risk, but it comes at a cost: more IAM to maintain, and often awkward program design.
You may lose the ability to have one Pulumi program deploy a workload end to end, for example.
Tighten cloud IAM where the risk justifies the effort, rather than as a blanket policy.

### Not everyone needs full access everywhere

The right split depends on how your teams work, but a good starting point is to separate who can change production from who can only look at it:

1. Give engineers read-only access to production cloud accounts for troubleshooting and inspection.
1. Route write access to production through automation, such as Pulumi Deployments, Pulumi Delivery, or your own CI/CD, rather than individual laptops.
1. Keep any direct, elevated production access behind an audited break-glass process.

These are suggestions, not hard rules.
Some teams run comfortably with more open access in low-risk accounts, and others lock things down further.

### Plan an escalation path for incidents

Routing production changes through code and pipelines is the goal, but during a major outage it isn't always fast enough.
A pipeline can be slow, blocked on review, or broken by the same outage, and responders may need to change resources directly in the cloud console.
Plan for that ahead of time, so the escalation path is narrow and audited instead of an improvised grant of administrator access:

1. Give the on-call group an ESC environment that issues elevated, short-lived production credentials, and grant Environment Open on it to that group only. Optionally, require [approval to open](/docs/esc/concepts/approvals/) it, with enough on-call approvers that it can't stall a response.
1. Name each cloud session after the person who opened it, so that your cloud provider's audit trail shows who made each change. For example, set `sessionName: break-glass-${context.pulumi.user.login}` in an `aws-login` environment.
1. Afterwards, bring the changes back into code. Run [`pulumi refresh`](/docs/iac/cli/commands/pulumi_refresh/) or [drift detection](/docs/deployments/concepts/drift/) to find what changed, then update the program to match, [import](/docs/iac/guides/migration/import/) resources that were created by hand, or run `pulumi up` to revert the changes.

Interpolate `context.pulumi.user.login` only in environments that people open.
When a team token or service principal opens an environment, its login contains a colon, which AWS doesn't allow in a session name, so the login fails.
For deployments, use the templated session names that [Deployments OIDC](/docs/deployments/guides/oidc/aws/#session-name) supports instead.

### Connect Discovery accounts read-only

When you connect cloud accounts to [Pulumi Discovery](/docs/discovery-governance/concepts/discovery/cloud-accounts/), the default access level, **Build & Manage**, gives Pulumi Cloud write access to each account (`AdministratorAccess` in AWS, **Contributor** in Azure, or **Editor** in Google Cloud) so that Neo, infrastructure as code, and Deployments can use it.
Scanning and policy evaluation need only read access.
Choose **Discovery & Policy** for accounts where you only want inventory and policy findings, and raise individual accounts later if you need to.
See [Choose an access level](/docs/discovery-governance/guides/connect-cloud-accounts/#choose-an-access-level).
The wizard stores each account's OIDC login configuration in an ESC environment, so whoever can open that environment gets the account's access level.

## Least privilege in Pulumi programs

The credentials a program receives decide what it can do, but how you write and connect programs decides how far those credentials reach.

### Give each stack a scoped deploy role through ESC

Instead of storing cloud keys, give each stack an ESC environment that issues short-lived credentials for a role scoped to that stack's job.
With the [`aws-login`](/docs/esc/providers/login/aws-login/) provider, the environment exchanges an OIDC token from Pulumi Cloud for temporary credentials for an IAM role.
Setting `subjectAttributes` puts the environment's name in the token's subject, so the role's trust policy can accept only that environment.

For example, a `myapp/prod` environment that issues credentials for a production deploy role:

```yaml
values:
  aws:
    login:
      fn::open::aws-login:
        oidc:
          duration: 1h
          roleArn: arn:aws:iam::111111111111:role/myapp-prod-deploy
          sessionName: pulumi-myapp-prod
          subjectAttributes:
            - currentEnvironment.name
  environmentVariables:
    AWS_ACCESS_KEY_ID: ${aws.login.accessKeyId}
    AWS_SECRET_ACCESS_KEY: ${aws.login.secretAccessKey}
    AWS_SESSION_TOKEN: ${aws.login.sessionToken}
```

The role's trust policy then matches only that environment in your organization (here, `acme`):

```json
"Condition": {
  "StringEquals": {
    "api.pulumi.com/oidc:aud": "aws:acme",
    "api.pulumi.com/oidc:sub": "pulumi:environments:pulumi.organization.login:acme:currentEnvironment.name:myapp/prod"
  }
}
```

The stack imports the environment in its stack configuration file, for example `Pulumi.prod.yaml`:

```yaml
environment:
  - myapp/prod
```

A development stack imports a development environment that assumes a different role, so a development update can't reach production even if someone runs it with production in mind.
Attach to each role only the permissions its stack deploys, for example the services one application uses in one account.
For the full setup, see [Configuring OIDC for AWS](/docs/esc/guides/configuring-oidc/aws/); the same pattern works for [Azure](/docs/esc/guides/configuring-oidc/azure/) and [Google Cloud](/docs/esc/guides/configuring-oidc/gcp/).

### Use explicit providers for separate accounts

When one program deploys into more than one account, subscription, or project, give each its own [explicit provider](/docs/iac/concepts/providers/#explicit-provider-configuration) with its own, separately scoped credentials, rather than one set of credentials that reaches them all.
For example, an application stack that also manages records in a shared DNS account can assume a role there that can change only those records:

```typescript
const dns = new aws.Provider("dns", {
    assumeRoles: [{ roleArn: "arn:aws:iam::222222222222:role/myapp-dns-records" }],
});

const record = new aws.route53.Record("app", {
    zoneId: zone.zoneId,
    name: "app.example.com",
    type: "CNAME",
    ttl: 300,
    records: [loadBalancer.dnsName],
}, {
    provider: dns,
});
```

The stack's own credentials then need permission to assume that one role in the DNS account, not broad access to it.

### Keep stack references and ESC imports narrow

[Stack references](/docs/iac/concepts/stacks/#stackreferences) and [ESC imports](/docs/esc/concepts/imports/) are how one stack or environment reaches another, and Pulumi Cloud checks each of them against the identity running the update, not the stack or environment that declares them:

- **A stack reference** needs `stack:read` and `stack:export` on the referenced stack, plus `stack:decrypt` if it reads secret outputs. The built-in Stack Read permission set includes all three.
- **An ESC import** needs Environment Open on the imported environment, as well as on the environment that imports it. Opening an environment that imports a production database environment opens that one too.

Every reference and import a program declares is access its updater has to hold.
Reference only the stacks a program needs outputs from, and export from them only the values other stacks need.
Prefer a small, shared environment that holds only the values several stacks need over importing a broad environment for one value.
For an identity that only reads another stack's non-secret outputs, a [custom permission set](/docs/administration/concepts/rbac/permission-sets/#custom-permission-sets) with `stack:read` and `stack:export` is enough, and keeps it from decrypting the referenced stack's secrets.

### Add policy as code as a guardrail

Credentials decide what a program *can* do; [policy as code](/docs/discovery-governance/concepts/policy-as-code/) decides what it *may* deploy.
Policies run during previews and updates and can block a change before it reaches your cloud, for example a public storage bucket or an IAM policy with a wildcard action.
That catches mistakes that broad credentials would otherwise allow, without the cost of encoding every rule in cloud IAM.
Use policies alongside scoped credentials, not instead of them: a policy checks the program's resources, not every call the credentials could make.

## Least privilege in Pulumi Cloud

Pulumi Cloud [RBAC](/docs/administration/concepts/rbac/) decides who can view and change stacks, environments, and cloud accounts, and who can decrypt their secrets.

### Start from restrictive defaults

Two organization settings decide what people and automation get without being granted anything:

- **The [default role](/docs/administration/concepts/rbac/default-roles/)**, which members follow unless an admin assigns them another one. Set it to `Reader` or `Builder`, so people start with read access, or with access to what they create, and receive more through [teams](/docs/administration/concepts/rbac/teams/), roles, or [access on individual stacks and environments](/docs/administration/concepts/rbac/entities/#entity-access) when they need it.
- **The [permission mode](/docs/administration/concepts/rbac/permission-modes/)**. In the restricted mode, deployments run as a service principal or team, every organization token has a role, and team tokens get only their team's access. New organizations start in it. If your organization is in the permissive mode, plan the switch.
- **The [access token expiry policy](#enforce-a-maximum-token-lifetime)**. Set one in every organization, so that no stored token works indefinitely.
- **The [organization-wide token settings](/docs/administration/concepts/access-tokens/#organization-wide-role-settings)**. Two of them apply to everyone who administers a stack: whether stack admins can delete stacks, and whether they can transfer stacks to another organization. Turn them off if stack admins shouldn't be able to do either. In the permissive mode, these settings also give team tokens access to every stack, environment, and cloud account, so set those permissions to None.

Whoever creates a stack or environment, whether a person, a token, or a service principal, also gets admin on it automatically, through a [creator grant](/docs/administration/concepts/rbac/#creator-grants) that no role or setting removes.
Members with a role that can create stacks administer everything they create; see [Hand off ownership of stacks automation creates](#hand-off-ownership-of-stacks-automation-creates) for automation.

The Essentials edition uses admins, entity access, and Admin, Write, and Read permissions instead of roles; see [Access in the Essentials edition](/docs/administration/concepts/rbac/#essentials).

### Decide who can decrypt secrets

The built-in stack [permission sets](/docs/administration/concepts/rbac/permission-sets/) are designed for people and automation that work with a stack, so each of them, including Stack Read, includes [`stack:decrypt`](/docs/administration/reference/rbac-scopes/stacks/) and can read every secret in the stack's configuration and state.
For an identity that needs to inspect a stack but not its secrets, such as an auditor or a reporting script, build a custom permission set without `stack:decrypt`.
To keep Pulumi Cloud itself from decrypting a stack's secrets, use a [client-side secrets provider](/docs/iac/concepts/secrets/secrets-providers/#who-can-decrypt-stack-secrets).

ESC works differently: **Environment Read** shows an environment's definition without its secrets, and **Environment Open** decrypts them. See [Least privilege in Pulumi ESC](#least-privilege-in-pulumi-esc).

### Grant access through roles and teams

{{< pulumi-cloud "rbac" />}}

Grant elevated access through roles and [teams](/docs/administration/concepts/rbac/teams/), rather than to individuals.
A role combines [permission sets](/docs/administration/concepts/rbac/permission-sets/) on stacks, environments, and cloud accounts with an organization-wide access level.
The stack permission sets are:

- **Stack Read**: read stacks and their secrets, and run previews.
- **Stack Write**: also update stack configuration and run updates.
- **Stack Admin**: also delete, rename, and transfer stacks, and change who can access them.

Organize people into teams and give each team the least access its work requires.
A team can hold roles and be granted access to specific stacks and environments, and its members get the union of their own role and their teams' roles.
You can grant a team access to a stack when you create it:

```bash
pulumi stack new --teams YourTeamName
```

That gives the named team permission to read and update the new stack.

### Build custom roles from scopes

{{< pulumi-cloud "custom-roles" />}}

When the built-in roles are too broad, create a [custom role](/docs/administration/concepts/rbac/roles/#custom-roles).
A custom role grants permission sets on individual stacks, environments, and cloud accounts, on all of them, or on those whose tags match a condition, plus an organization access level.
For finer control, build [custom permission sets](/docs/administration/concepts/rbac/permission-sets/#custom-permission-sets) from individual [scopes](/docs/administration/concepts/rbac/scopes/), such as a stack permission set that can read state but not decrypt it.

[Tag-based rules](/docs/administration/concepts/rbac/roles/#tag-based-abac-rules) grant access to every stack, environment, or cloud account whose tags match, for example all stacks tagged `team: platform`, without listing each one.
Like every grant in Pulumi Cloud, they only add access: a tag rule doesn't confine a principal to the resources that match it, because access the principal holds through another grant, such as a [creator grant](#hand-off-ownership-of-stacks-automation-creates), still applies.
Anyone who can change a stack's tags can also bring it under a tag rule, so control who can update tags on sensitive stacks.

### Match access to the environment

Let the sensitivity of an environment set how much direct access people have:

- In development and test, let engineers run `pulumi up` directly. Fast local iteration is where that access earns its keep.
- In production and other sensitive environments, keep direct execution to a minimum, send changes through pull request review, and run updates in automation. The sections below cover how.

## Service principals

A [service principal](/docs/administration/concepts/rbac/service-principals/) is a non-human identity in Pulumi Cloud, with its own roles and entity access.
Whatever runs as it acts with exactly that access, no matter who or what started it.
Unlike a member, a service principal never follows the organization's default role, so one with no role reaches only what it's granted on individual stacks and environments.
That makes it the natural identity for least-privilege automation: start with no role and grant only what the work needs.

Pulumi Cloud has three kinds:

| Kind | Created by | Use it for |
|---|---|---|
| User-defined | You | A stack's deployments, a Delivery pipeline whose access you want to manage yourself, or other automation that needs a fixed, narrow identity |
| Delivery pipeline | Pulumi Cloud, for each [Pulumi Delivery](/docs/delivery/) pipeline that names no identity of its own | The pipeline's stack updates and jobs. Delivery grants it access to the pipeline's stacks. |
| Pulumi Agent | Pulumi Cloud, for each custom [Pulumi Agent](/docs/ai/agents/) | The agent's tasks, with the role you choose in the agent's settings |

Choose an identity for automation by what it should be able to reach:

- **A service principal** when the work needs its own identity, independent of any person or team. Deployments, Delivery pipelines, and agents run as one.
- **A [team](/docs/administration/concepts/rbac/teams/)**, through a team access token or by running deployments or a pipeline as the team, when the work should have exactly the team's access and change with it.
- **An [organization access token](/docs/administration/concepts/access-tokens/#creating-an-organization-access-token)** with a narrow role, for automation outside Pulumi Cloud, such as a reporting script. Prefer [OIDC token exchange](/docs/administration/guides/oidc-issuers/) to a stored token where the automation can present an OIDC token.
- **A personal access token** almost never for automation: it acts as the person, with their access in every organization they belong to, and stops working when they leave.

## Least privilege in Pulumi ESC

[Pulumi ESC](/docs/esc/) holds secrets and configuration, and it can mint short-lived cloud credentials on demand.
The action that matters most for an environment is opening it, since that's what resolves its secrets and credentials.
Treat ESC access on its own terms rather than folding it into stack access.

Grant environment access with [environment permission sets](/docs/administration/concepts/rbac/permission-sets/#environment-permission-sets):

- **Environment Read**: read the definition, but not the secrets or credentials.
- **Environment Open**: also decrypt its secrets and retrieve dynamic credentials.
- **Environment Write**: also update the environment.
- **Environment Admin**: full control, including deletion and access management.

When you grant a team environment access, Pulumi Cloud labels these Environment reader, opener, editor, and admin.
The [teams reference](/docs/administration/concepts/rbac/teams/) has the full mapping.

A few practices keep ESC access tight:

1. Reserve Environment Open on production environments for automation and a small set of trusted people, since it's the permission that exposes live secrets.
1. Choose a [default role](/docs/administration/concepts/rbac/default-roles/) that doesn't let every member open every environment, and grant Open or Write deliberately.
1. Use [dynamic login credentials](/docs/esc/providers/login/) so that opening an environment hands back short-lived credentials instead of stored secrets.
1. Require [approval to open](/docs/esc/concepts/approvals/) environments whose secrets need review before each use.

### Scope the roles an environment can assume

When ESC logs in to a cloud provider over OIDC, the cloud IAM role's trust policy decides which environments may assume it.
By default that trust policy is broad, so any environment in your organization can assume the role.
A custom subject claim tightens it, as in [Give each stack a scoped deploy role through ESC](#give-each-stack-a-scoped-deploy-role-through-esc).
With the `subjectAttributes` property, you can shape ESC's OIDC subject so a role's trust policy matches only a specific environment, and optionally a specific user.
A production database role, for instance, can be assumable only from your `production` environment, so a lower environment can't borrow it even if someone can open that environment.

### Segment environments around your secret stores

The same idea applies when ESC reads from a cloud's managed secret store, such as AWS Secrets Manager or Parameter Store, Azure Key Vault, or Google Secret Manager.
ESC assumes a role over OIDC to read those values, and reusing one broad, general-purpose role for the job is tempting.
Prefer a role scoped to only the secrets that environment needs.

For example, an environment that imports a handful of values from [AWS Secrets Manager](/docs/esc/providers/secrets/aws-secrets/) should assume a role whose policy allows reading only those secret paths, not a role with full Secrets Manager or account access.
Splitting secrets across separate environments, each with its own narrowly scoped role, stops one environment from becoming a path to credentials it was never meant to reach.

## Least privilege in automation

For production and other sensitive environments, keep execution off individual machines and run updates through automation instead.
That confines broad cloud credentials to an auditable place and puts every change behind review.

Pulumi Cloud offers two kinds of automation, and you can also run Pulumi in your own CI/CD:

| | Runs | Identity in Pulumi Cloud |
|---|---|---|
| [Pulumi Deployments](/docs/deployments/concepts/) | One stack's operations, in response to a git push, a schedule, or the REST API | The service principal or team the stack's deployment settings select |
| [Pulumi Delivery](/docs/delivery/) | A release pipeline, written as a Pulumi program, that promotes changes across many stacks through stages and gates | The pipeline's service principal or team, or another one per stage, job, or stack |
| Your own CI/CD | Whatever your pipeline runs | A token from OIDC token exchange, or a stored access token |

### Pulumi Deployments

Run each stack's deployments as a [service principal](#service-principals) that has no organization-wide role, Stack Write on the stack, and access to only the stack references and environments the program uses.
Every run then has the same narrow permissions, whether a person, a git push, or a schedule starts it.
See [Run as](/docs/deployments/concepts/settings/pulumi-cloud-role/) and [deployment permissions](/docs/deployments/operations/permissions/).
For cloud credentials, pair this with an [ESC login environment](#give-each-stack-a-scoped-deploy-role-through-esc) or [Deployments OIDC](/docs/deployments/guides/oidc/), so the runner assumes a scoped cloud role rather than carrying stored keys.

Deployments on Pulumi-hosted runners run on Pulumi's infrastructure.
To keep execution, and the credentials it uses, inside your own network, use [customer-managed runners](/docs/administration/guides/customer-managed-runners/).
Runners in a Kubernetes cluster can fetch their pool tokens through [OIDC](/docs/administration/guides/customer-managed-runners/#leveraging-openid-authentication) from the cluster's service account tokens, on [Amazon EKS](/docs/administration/guides/oidc-issuers/kubernetes-eks/) or [Google Kubernetes Engine](/docs/administration/guides/oidc-issuers/kubernetes-gke/), instead of storing a long-lived pool token.

### Pulumi Delivery

Every Delivery pipeline runs as an identity, and each stack update and job acts with that identity's permissions, not those of whoever starts the run, approves a gate, or pushes a commit.
By default, Delivery generates a service principal for each pipeline, with no role, and grants it Stack Write on the pipeline stack and the stacks it updates, and Stack Read on the pipeline stacks of upstream pipelines.
Grant it the rest yourself: Environment Open on the environments those stacks import, and Stack Read on the stacks they reference.
In the Free edition, pipelines run as the organization's only member, its admin.

Run a pipeline as [your own service principal or a team](/docs/delivery/concepts/identity/) when you want to decide its access yourself, or when several pipelines should share an identity.
When parts of a pipeline need different access, name another identity on a stage, a job, or a stack, so that only the production stage can deploy production, for example.

Two more points matter for least privilege:

- **Each stack update gets a temporary token.** It acts as the run's identity, can't create other tokens or approve runs, and is revoked when the update finishes. There's no stored Pulumi token to protect.
- **The pipeline program's branch is part of the access boundary.** Anyone who can update the pipeline stack can start runs as its identities, and anyone who can push to the branch that holds the pipeline program can change what those runs deploy. Protect that branch as you would the stacks the pipeline can reach.

For cloud credentials, give each stage's stacks an ESC environment that issues short-lived credentials. See [Cloud credentials for each stage](/docs/delivery/guides/cloud-credentials/).

### CI/CD with OIDC

If you run your own CI/CD, prefer OIDC token exchange over a stored Pulumi token.
Your pipeline presents an OIDC token from its platform, and Pulumi Cloud exchanges it for a short-lived access token.
Any service that can issue OIDC tokens can be registered as a trusted [OIDC issuer](/docs/administration/guides/oidc-issuers/):

- On [GitHub Actions](/docs/administration/guides/oidc-issuers/github/), the `pulumi/auth-actions` action performs the exchange and can request a team-scoped token, so the run acts within a single team's permissions.
- On [GitLab CI](/docs/administration/guides/oidc-issuers/gitlab/), and any other platform that can mint an OIDC token, `pulumi login --oidc-token` performs the same exchange directly through the CLI.
- In a Kubernetes cluster on [Amazon EKS](/docs/administration/guides/oidc-issuers/kubernetes-eks/) or [Google Kubernetes Engine](/docs/administration/guides/oidc-issuers/kubernetes-gke/), workloads exchange their service account tokens the same way.

Scope these tokens as narrowly as the work allows.
Give each OIDC policy for organization tokens a narrow role, or request a team token so the run gets only the team's access.

For an [organization token](/docs/administration/concepts/oidc-issuers/#token-types), give the issuer policy a [custom role](/docs/administration/concepts/rbac/roles/#custom-roles) rather than a broad built-in one, and limit that role to the stacks the pipeline deploys. A [tag-based rule](/docs/administration/concepts/rbac/roles/#tag-based-abac-rules) does this without listing stacks one by one: for example, grant Stack Write on stacks tagged `ci=<repository>`, so the token can preview and update those stacks and nothing else. Custom roles require the Pro or Enterprise edition.

### Long-lived access tokens

Where OIDC isn't an option, you can fall back to a stored [Pulumi access token](/docs/administration/concepts/access-tokens/).
This is the least preferable choice, because a long-lived token in a CI secret is exactly the standing credential OIDC is designed to remove.
If you must use one, prefer a team or organization token over a personal one, give it the shortest workable expiration, rotate it regularly, and [enforce a maximum lifetime](#enforce-a-maximum-token-lifetime) so no token outlives the policy.

### Hand off ownership of stacks automation creates

Whatever identity creates a stack receives an automatic [creator grant](/docs/administration/concepts/rbac/#creator-grants) of Stack Admin on it.
Every grant in Pulumi Cloud is additive, so no role, organization-wide setting, or tag-based rule takes it back.
For automation, the grant belongs to the identity the run authenticates as:

- An **organization token** creates stacks as the organization.
- A **team token**, including a team token from OIDC token exchange, creates stacks as the team's service principal, and the team also receives Stack Admin. Deleting the team removes those grants.
- A **deployment or agent** that runs as a service principal creates stacks as that service principal. Deleting a custom agent removes its service principal and its grants.

Delivery doesn't create the stacks it updates, so a pipeline's identity doesn't collect creator grants on them; whoever creates each target stack does.

Automation that creates stacks accumulates administrative access to every stack it has ever created, which is rarely what its role implies.
Keep that under control by making the hand-off part of the run: once the stack exists, [reassign its ownership](/docs/administration/concepts/rbac/#creator-grants) to a break-glass user.
Then the automation keeps only the access its role grants, and elevated standing access to the stack sits with the audited break-glass identity instead.

## Least privilege for AI agents

AI agents work on infrastructure with the same two kinds of access as people and pipelines: Pulumi Cloud access, and credentials for your cloud and other systems.
An agent can act faster and more often than a person, so scope both as tightly as you would for automation.

### Pulumi Agents

{{< pulumi-cloud "pulumi-agents" />}}

Each custom [Pulumi Agent](/docs/ai/agents/) runs as its own service principal, with the Pulumi Cloud role you select in its settings.
See [Permissions and approvals](/docs/ai/agents/permissions/) for the details of each control:

- **Choose its role.** The default, `Reader`, can read the organization's stacks, environments, and cloud accounts. Give the agent a broader role only for work that needs it, or a custom role that covers only the stacks and environments it works on.
- **Use read-only mode** for tasks that should investigate and propose changes without writing to Pulumi Cloud. Read-only mode doesn't restrict the credentials of connected tools.
- **Scope connected credentials.** The credentials you give an integration decide what the agent can do in that system, and instructions don't narrow them. Use a dedicated, read-only role where the agent shouldn't change anything, and supply credentials through ESC environments that the agent's role can open.
- **Pick an approval mode.** Manual and Balanced modes ask for confirmation before previews, updates, and other sensitive actions, but an approval doesn't grant access, and not every command or integration call asks for one. Rely on roles and credentials, not approvals, to block operations the agent must never perform.

Neo, the agent each user gets, uses the permissions of the person who starts the task, unless the task runs in read-only mode.

### Third-party coding agents

Coding agents such as Claude Code, Codex, Cursor, and GitHub Copilot run the Pulumi CLI, or call the [Pulumi MCP server](/docs/ai/guides/set-up-mcp-server/), on a developer's machine.
They act with whatever credentials that machine holds: the CLI's Pulumi login, cloud CLI sessions, environment variables, and any ESC environment the developer can open.
An agent running in a developer's terminal can do anything the developer can.

To narrow that:

- **Give the agent its own Pulumi token.** Rather than letting it use your personal login, create an [organization token](/docs/administration/concepts/access-tokens/#creating-an-organization-access-token) with a narrow role, such as `Reader` for an agent that investigates, and set it as `PULUMI_ACCESS_TOKEN` in the agent's environment. A separate token can be revoked without affecting your own access, and its actions appear in the [audit log](/docs/administration/concepts/audit-logs/) under the token's identity. Do the same for the MCP server; see [Choose a token](/docs/ai/guides/set-up-mcp-server/#choose-a-token).
- **Give it scoped cloud credentials.** Start the agent with read-only cloud credentials, or with credentials from an ESC environment that assumes a narrow role, for example with `pulumi env run`, rather than your administrator session.
- **Keep production changes in automation.** Let the agent run previews and open pull requests, and let Pulumi Deployments, Delivery, or your CI/CD apply the changes after review.

When no Pulumi credentials are available and `PULUMI_ENABLE_AUTOMATIC_AGENT_SIGNUP` is set, the CLI creates an ephemeral [agent account](/docs/administration/concepts/agent-accounts/) instead of using your organization.
That account is an individual account outside your organization, with no access to your stacks and environments, which suits experiments but not work on your organization's infrastructure.

## Audit and review access

{{< pulumi-cloud "audit-logs" "named" />}}

Least privilege drifts over time, so check it on a regular cadence:

1. Review [audit logs](/docs/administration/concepts/audit-logs/) for access and deployment activity. Service principals, including those of Delivery pipelines and Pulumi Agents, appear by name as the actor of what they do.
1. Watch ESC usage for environments being opened when you wouldn't expect it.
1. Revisit team, role, and service principal assignments periodically, and remove access no one is using, including the service principals of retired pipelines and agents.
1. Review the access tokens in use, and remove the ones no one needs.

## Summary

- **Cloud credentials:** accept that IaC often needs broad access, but don't give every principal that access in every environment. Favor read-only production for people, production writes through automation, and short-lived credentials over stored keys. Plan an audited escalation path for incidents, and connect Discovery accounts read-only unless you need more.
- **Programs:** give each stack a scoped deploy role through ESC, use explicit providers for separate accounts, keep stack references and ESC imports narrow, and add policy as code as a guardrail.
- **Pulumi Cloud:** keep the default role at `Reader` or `Builder`, keep the organization in the restricted permission mode, set an access token expiry policy, and grant more through roles, teams, and entity access. Give identities that shouldn't read secrets a permission set without `stack:decrypt`.
- **Service principals:** give automation its own identity with no role, and grant it only the stacks and environments it needs.
- **ESC:** treat Environment Open as the sensitive permission, scope the cloud roles an environment can assume, and segment environments around their secret stores.
- **Automation:** run production changes through Deployments, Delivery, or an OIDC-authenticated pipeline, enforce a maximum lifetime for the tokens you still store, and hand off ownership of the stacks automation creates.
- **AI agents:** give Pulumi Agents narrow roles and scoped connected credentials, and give coding agents their own token and cloud credentials instead of yours.
- **Audit:** review logs, grants, and tokens regularly.

## Learn more

- [Role-based access control](/docs/administration/concepts/rbac/): roles, permission sets, scopes, and how they combine.
- [RBAC scope reference](/docs/administration/reference/rbac-scopes/): every scope and the permission sets that include it.
- [Service principals](/docs/administration/concepts/rbac/service-principals/): create one and grant it access.
- [Permission modes](/docs/administration/concepts/rbac/permission-modes/): what changes when you switch to the restricted mode.
- [Access tokens](/docs/administration/concepts/access-tokens/): personal, organization, and team tokens, and the expiry policy.
- [OIDC issuers](/docs/administration/concepts/oidc-issuers/): how Pulumi Cloud exchanges OIDC tokens for access tokens.
- [Configuring OIDC for ESC](/docs/esc/guides/configuring-oidc/): issue short-lived cloud credentials from an environment.
- [Pipeline identity](/docs/delivery/concepts/identity/): what a Delivery pipeline runs as, and how to change it.
- [Permissions and approvals](/docs/ai/agents/permissions/): roles, credentials, and approval modes for Pulumi Agents.
- [Secrets providers](/docs/iac/concepts/secrets/secrets-providers/#who-can-decrypt-stack-secrets): who can decrypt stack secrets with each provider.
- [Audit logs](/docs/administration/concepts/audit-logs/): what Pulumi Cloud records, and how to export it.
