---
title_tag: Pulumi Delivery pipeline identity
meta_desc: Learn which identity a Pulumi Delivery pipeline, stage, job, or stack runs as, what it can access, and how to run it as your own service principal or a team.
title: Pipeline identity
h1: Pipeline identity
menu:
  delivery:
    name: Pipeline identity
    parent: delivery-concepts
    weight: 40
aliases: []
---

Every Pulumi Delivery pipeline runs as an identity in Pulumi Cloud. Each stack update, job, and pass of a run acts with the permissions of the identity it runs as, no matter who or what started the run. That's the pipeline's identity, unless a stage, a job, a stack in a `Stacks` resource, or a `TerraformWorkspace` [names another one](#running-a-stage-job-or-stack-as-another-identity). The person who starts a run, approves a gate, or pushes a commit doesn't lend the run their own access.

A pipeline runs as one of these:

| Identity | When | Access Delivery grants for you |
| --- | --- | --- |
| A [service principal that Delivery generates](#the-generated-service-principal) | The default, when the program names nothing | The pipeline stack, its target stacks, and its upstream pipelines |
| A [service principal you manage](#running-as-your-own-service-principal) | The `Pipeline` sets `servicePrincipal.userId` | The pipeline stack only |
| A [team](#running-as-a-team) | The `Pipeline` sets `servicePrincipal.teamName` | The pipeline stack only |
| The [organization's admin](#the-free-edition) | Organizations on the Free edition | None needed |

## The Free edition

An organization on the Free edition has a single member, its admin, so its pipelines run as that admin, with the access of the admin. There's nothing to set up: no service principal is created, there's no **Identities** tab, and the program can't set `servicePrincipal` on a pipeline, a stage, a job, or a stack.

Moving between editions changes what a pipeline runs as:

- **From Free to another edition.** A pipeline registered on the Free edition has no identity of its own yet. Register it again to give it one.
- **From another edition to Free.** Pipelines run as the organization's admin from then on, in place of the service principal or team they ran as before. Review what your pipelines deploy before you move.

## The generated service principal

When you register a pipeline whose program names no identity, Delivery creates a [service principal](/docs/administration/concepts/rbac/service-principals/) for it, named `Delivery <project> <stack>` after the pipeline stack. It has no role and doesn't follow your organization's default role, so it can reach only what it's granted.

Each time you register the pipeline, Delivery grants the service principal:

- Stack Write on the pipeline stack.
- Stack Write on every stack that a `Stacks` resource targets.
- Stack Read on the pipeline stack of every upstream pipeline that a `PipelineSource` reads.

These grants are made with the permissions of the person who registers, so that person must be able to change who has access to each of those stacks. Where they can't, registration warns and continues, and the pipeline fails at that stack until a stack admin grants the access or someone with enough access registers the pipeline again.

Delivery doesn't grant anything else. Grant these yourself:

- **ESC environments.** The service principal needs Environment Open on every environment that the pipeline stack and its target stacks import. See [cloud credentials](/docs/delivery/guides/cloud-credentials/#using-short-lived-credentials-with-pulumi-esc).
- **Stacks read through stack references.** Give the service principal Stack Read on each of them.
- **Target stacks added by a push.** A push updates the pipeline definition but doesn't grant access. Register the pipeline again, or grant Stack Write on the new target.

To grant access, open the stack's or environment's [access settings](/docs/administration/concepts/rbac/entities/#entity-access), select **Add Principal**, choose **Service Principal**, and pick the pipeline's service principal.

The generated service principal belongs to its pipeline. It appears on the organization's **Service Principals** tab with the type **Delivery pipeline**. You can't rename or delete it, and no other pipeline can run as it. Deleting the pipeline stack deletes it, along with its access.

## Running as your own service principal

To decide the pipeline's access yourself, create a [service principal](/docs/administration/concepts/rbac/service-principals/#creating-a-service-principal), give it the access the pipeline needs, and name it in the `Pipeline` resource. The value is the service principal's ID or its login (`service-principal:<ID>`), not its display name. To find the login, navigate to **Settings** > **Access management**, select the **Service Principals** tab, and open the service principal: the login is the last part of the page's address.

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
const pipeline = new delivery.Pipeline("shop", {
    servicePrincipal: { userId: "service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f" },
});
```

{{% /choosable %}}
{{% choosable language python %}}

```python
pipeline = delivery.Pipeline(
    "shop",
    service_principal={"user_id": "service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f"},
)
```

{{% /choosable %}}
{{% choosable language go %}}

```go
pipeline, err := delivery.NewPipeline(ctx, "shop", &delivery.PipelineArgs{
	ServicePrincipal: &delivery.PipelineServicePrincipalArgs{
		UserId: pulumi.String("service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f"),
	},
})
if err != nil {
	return err
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
var pipeline = new Pipeline("shop", new PipelineArgs
{
    ServicePrincipal = new PipelineServicePrincipalArgs
    {
        UserId = "service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f",
    },
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java
var pipeline = new Pipeline("shop", PipelineArgs.builder()
    .servicePrincipal(PipelineServicePrincipalArgs.builder()
        .userId("service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f")
        .build())
    .build());
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
resources:
  shop:
    type: delivery:Pipeline
    properties:
      servicePrincipal:
        userId: service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
resource "delivery_pipeline" "shop" {
  service_principal = {
    user_id = "service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f"
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

Then register the pipeline. Registration gives the service principal Stack Write on the pipeline stack and nothing else. Delivery doesn't grant a service principal you manage access to target stacks, upstream pipelines, or environments, so grant it:

- Stack Write on every target stack.
- Stack Read on the pipeline stack of every upstream pipeline.
- Environment Open on every environment those stacks import.

A stack update that the service principal can't reach fails and says which stack is missing the grant.

If the service principal is deleted, the pipeline's work fails until you name another identity and register again. The pipeline never falls back to another identity.

## Running as a team

{{< pulumi-cloud "teams" />}}

A pipeline can run as a [team](/docs/administration/concepts/rbac/teams/), with the team's roles and access. Name the team in the `Pipeline` resource:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
const pipeline = new delivery.Pipeline("shop", {
    servicePrincipal: { teamName: "platform" },
});
```

{{% /choosable %}}
{{% choosable language python %}}

```python
pipeline = delivery.Pipeline(
    "shop",
    service_principal={"team_name": "platform"},
)
```

{{% /choosable %}}
{{% choosable language go %}}

```go
pipeline, err := delivery.NewPipeline(ctx, "shop", &delivery.PipelineArgs{
	ServicePrincipal: &delivery.PipelineServicePrincipalArgs{
		TeamName: pulumi.String("platform"),
	},
})
if err != nil {
	return err
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
var pipeline = new Pipeline("shop", new PipelineArgs
{
    ServicePrincipal = new PipelineServicePrincipalArgs
    {
        TeamName = "platform",
    },
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java
var pipeline = new Pipeline("shop", PipelineArgs.builder()
    .servicePrincipal(PipelineServicePrincipalArgs.builder()
        .teamName("platform")
        .build())
    .build());
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
resources:
  shop:
    type: delivery:Pipeline
    properties:
      servicePrincipal:
        teamName: platform
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
resource "delivery_pipeline" "shop" {
  service_principal = {
    team_name = "platform"
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

Set `userId` or `teamName`, not both.

A pipeline, stage, job, or stack can't run as the [Everyone team](/docs/administration/concepts/rbac/teams/#the-everyone-team).

Registration gives the team write access to the pipeline stack, unless the team already has it. Delivery grants a team nothing else, because access given to a team reaches every member of the team. If the team doesn't already have it, give the team:

- Write access to every stack that a `Stacks` resource targets.
- Read access to the pipeline stack of every upstream pipeline that a `PipelineSource` reads.
- Environment Open on every environment those stacks import.

Grant these from each stack's or environment's [access settings](/docs/administration/concepts/rbac/entities/#entity-access), as you would for any team.

In an organization on the permissive [permission mode](/docs/administration/concepts/rbac/permission-modes/), a pipeline that runs as a team also gets the organization-wide default permissions, as [team access tokens](/docs/administration/concepts/access-tokens/#team-access-tokens) do. In a restricted organization, it gets only the team's roles and access.

If the team is deleted, the pipeline's work fails until you name another identity and register again.

## Running a stage, job, or stack as another identity

A `Stage`, a `Job`, a [`TerraformWorkspace`](/docs/delivery/concepts/terraform-workspaces/), and each stack in a `Stacks` resource take the same `servicePrincipal` input as a `Pipeline`, with `userId` for a service principal you manage or `teamName` for a team. Use it when parts of a pipeline need different access, for example a production stage that only a production team can deploy.

A stack update, job, or Terraform run uses the first identity it finds:

1. The identity that the `Job`, the `TerraformWorkspace`, or the stack's entry in its `Stacks` resource names.
1. The identity that its `Stage` names.
1. The identity of the pipeline.

In this example, the stacks and jobs of the `prod` stage run as the `platform-prod` team, except the `billing` stack and the `migrate` job, which run as service principals you manage:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
const prod = new delivery.Stage("prod", {
    pipeline,
    from: [staging],
    servicePrincipal: { teamName: "platform-prod" },
});

new delivery.Stacks("prod", {
    stage: prod,
    stacks: {
        api: { stack: "api/prod", source: repo, directory: "api" },
        billing: {
            stack: "billing/prod",
            source: repo,
            directory: "billing",
            servicePrincipal: { userId: "service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f" },
        },
    },
});

new delivery.Job("migrate", {
    stage: prod,
    source: repo,
    directory: "db",
    command: "sh migrate.sh",
    servicePrincipal: { userId: "service-principal:7a2d9e4b-1c6f-4e8a-b3d5-9f0c2a7e6b1d" },
});
```

{{% /choosable %}}
{{% choosable language python %}}

```python
prod = delivery.Stage(
    "prod",
    pipeline=pipeline,
    from_=[staging],
    service_principal={"team_name": "platform-prod"},
)

delivery.Stacks(
    "prod",
    stage=prod,
    stacks={
        "api": {"stack": "api/prod", "source": repo, "directory": "api"},
        "billing": {
            "stack": "billing/prod",
            "source": repo,
            "directory": "billing",
            "service_principal": {"user_id": "service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f"},
        },
    },
)

delivery.Job(
    "migrate",
    stage=prod,
    source=repo,
    directory="db",
    command="sh migrate.sh",
    service_principal={"user_id": "service-principal:7a2d9e4b-1c6f-4e8a-b3d5-9f0c2a7e6b1d"},
)
```

{{% /choosable %}}
{{% choosable language go %}}

```go
prod, err := delivery.NewStage(ctx, "prod", &delivery.StageArgs{
	Pipeline: pipeline,
	From:     delivery.StageArray{staging},
	ServicePrincipal: &delivery.PipelineServicePrincipalArgs{
		TeamName: pulumi.String("platform-prod"),
	},
})
if err != nil {
	return err
}

_, err = delivery.NewStacks(ctx, "prod", &delivery.StacksArgs{
	Stage: prod,
	Stacks: delivery.StacksEntryMap{
		"api": delivery.StacksEntryArgs{Stack: pulumi.String("api/prod"), Source: repo, Directory: pulumi.String("api")},
		"billing": delivery.StacksEntryArgs{
			Stack:     pulumi.String("billing/prod"),
			Source:    repo,
			Directory: pulumi.String("billing"),
			ServicePrincipal: &delivery.PipelineServicePrincipalArgs{
				UserId: pulumi.String("service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f"),
			},
		},
	},
})
if err != nil {
	return err
}

_, err = delivery.NewJob(ctx, "migrate", &delivery.JobArgs{
	Stage:     prod,
	Source:    repo,
	Directory: pulumi.String("db"),
	Command:   pulumi.String("sh migrate.sh"),
	ServicePrincipal: &delivery.PipelineServicePrincipalArgs{
		UserId: pulumi.String("service-principal:7a2d9e4b-1c6f-4e8a-b3d5-9f0c2a7e6b1d"),
	},
})
if err != nil {
	return err
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
var prod = new Stage("prod", new StageArgs
{
    Pipeline = pipeline,
    From = { staging },
    ServicePrincipal = new PipelineServicePrincipalArgs { TeamName = "platform-prod" },
});

new Stacks("prod", new StacksArgs
{
    Stage = prod,
    Stacks =
    {
        ["api"] = new StacksEntryArgs { Stack = "api/prod", Source = repo, Directory = "api" },
        ["billing"] = new StacksEntryArgs
        {
            Stack = "billing/prod",
            Source = repo,
            Directory = "billing",
            ServicePrincipal = new PipelineServicePrincipalArgs
            {
                UserId = "service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f",
            },
        },
    },
});

new Job("migrate", new JobArgs
{
    Stage = prod,
    Source = repo,
    Directory = "db",
    Command = "sh migrate.sh",
    ServicePrincipal = new PipelineServicePrincipalArgs { UserId = "service-principal:7a2d9e4b-1c6f-4e8a-b3d5-9f0c2a7e6b1d" },
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java
var prod = new Stage("prod", StageArgs.builder()
    .pipeline(pipeline)
    .from(staging)
    .servicePrincipal(PipelineServicePrincipalArgs.builder()
        .teamName("platform-prod")
        .build())
    .build());

new Stacks("prod", StacksArgs.builder()
    .stage(prod)
    .stacks(Map.of(
        "api", StacksEntryArgs.builder()
            .stack("api/prod")
            .source(repo)
            .directory("api")
            .build(),
        "billing", StacksEntryArgs.builder()
            .stack("billing/prod")
            .source(repo)
            .directory("billing")
            .servicePrincipal(PipelineServicePrincipalArgs.builder()
                .userId("service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f")
                .build())
            .build()))
    .build());

new Job("migrate", JobArgs.builder()
    .stage(prod)
    .source(repo)
    .directory("db")
    .command("sh migrate.sh")
    .servicePrincipal(PipelineServicePrincipalArgs.builder()
        .userId("service-principal:7a2d9e4b-1c6f-4e8a-b3d5-9f0c2a7e6b1d")
        .build())
    .build());
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
resources:
  prod:
    type: delivery:Stage
    properties:
      pipeline: ${shop}
      from:
        - ${staging}
      servicePrincipal:
        teamName: platform-prod
  prodStacks:
    type: delivery:Stacks
    properties:
      stage: ${prod}
      stacks:
        api:
          stack: api/prod
          source: ${repo}
          directory: api
        billing:
          stack: billing/prod
          source: ${repo}
          directory: billing
          servicePrincipal:
            userId: service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f
  migrate:
    type: delivery:Job
    properties:
      stage: ${prod}
      source: ${repo}
      directory: db
      command: sh migrate.sh
      servicePrincipal:
        userId: service-principal:7a2d9e4b-1c6f-4e8a-b3d5-9f0c2a7e6b1d
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
resource "delivery_stage" "prod" {
  pipeline = delivery_pipeline.shop
  from     = [delivery_stage.staging]
  service_principal = {
    team_name = "platform-prod"
  }
}

resource "delivery_stacks" "prod" {
  stage = delivery_stage.prod
  stacks = {
    api = { stack = "api/prod", source = delivery_git_hub_source.repo, directory = "api" }
    billing = {
      stack     = "billing/prod"
      source    = delivery_git_hub_source.repo
      directory = "billing"
      service_principal = {
        user_id = "service-principal:0b6f1c2e-5d3a-4f7b-9c1d-2e8a7b6c5d4f"
      }
    }
  }
}

resource "delivery_job" "migrate" {
  stage     = delivery_stage.prod
  source    = delivery_git_hub_source.repo
  directory = "db"
  command   = "sh migrate.sh"
  service_principal = {
    user_id = "service-principal:7a2d9e4b-1c6f-4e8a-b3d5-9f0c2a7e6b1d"
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

Set `userId` or `teamName`, not both.

When you register the pipeline, Delivery adds each service principal and team that a stage, job, or stack names to the pipeline's identities, with the [same checks](#who-can-choose-the-identity) as for the pipeline's own identity. It grants each of them the same access as it would grant the pipeline's identity: Stack Write on the pipeline stack and nothing else. Give each one access to the stacks, upstream pipelines, and environments that its stage, job, or stack uses, as you would for [a service principal you manage](#running-as-your-own-service-principal) or [a team](#running-as-a-team).

A push can move a stage, a job, or a stack to any identity that's already on the pipeline's **Identities** tab, or back to the pipeline's identity. A push that names any other identity fails to register, and the pipeline keeps its previous definition until someone with enough access registers it.

If an identity that a stage, job, or stack names is deleted, that work fails until you name another identity and register again. It never falls back to the identity of its stage or of the pipeline.

## Who can choose the identity

You set or change what a pipeline runs as by running `pulumi delivery register` yourself, and the checks below apply to you. A push can't do it: a pushed commit that changes the pipeline's identity, or that names a new identity on a stage, job, or stack, fails until someone registers the pipeline.

To add a service principal or a team to a pipeline, you need:

- Permission to change who has access to the pipeline stack (the `stack_access:update` scope, which Stack Admin includes).
- Every permission the service principal or team holds, on the same stacks and environments. You can't use a pipeline to reach something you can't reach yourself.
- For a team, permission to manage the team (the `team:update` scope).

Changing the identity of a pipeline that already has one, including back to the generated service principal, also requires permission to change who has access to the pipeline stack. So does registering a change to the identity of a stage, job, or stack, including back to the identity of the pipeline.

The pipeline's **Settings** > **Identities** tab lists the service principals and teams the pipeline has been registered with, and who added each one. Anyone who can update the pipeline stack can start runs as these identities, and anyone who can push to the branch that holds the pipeline program can change what those runs deploy. Protect that branch as you would the stacks the pipeline can reach.

## Credentials in stack updates and jobs

Each stack update and job gets a temporary `PULUMI_ACCESS_TOKEN` that acts as the identity it runs as, with that identity's permissions. The token is revoked when the stack update or job finishes. It can't create other access tokens, and it can't approve, cancel, or retry runs.

A target stack's own [deployment settings](/docs/deployments/concepts/settings/) play no part in a Delivery run, including its [**Run as**](/docs/deployments/concepts/settings/pulumi-cloud-role/) setting.

## Run stacks

Access to a [run stack](/docs/delivery/concepts/#runs) follows its pipeline stack: whoever can read or update the pipeline stack can read or update its run stacks, and access can't be granted on a run stack alone. Deleting the pipeline stack deletes its run stacks.

## Next steps

- Create a [service principal](/docs/administration/concepts/rbac/service-principals/) for a pipeline.
- Give each stage [cloud credentials](/docs/delivery/guides/cloud-credentials/).
- Grant access on a single stack or environment with [entity access](/docs/administration/concepts/rbac/entities/#entity-access).
