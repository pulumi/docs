---
title_tag: Pulumi Delivery Terraform workspaces
meta_desc: Promote a Terraform or OpenTofu configuration through Pulumi Delivery stages with a TerraformWorkspace, which runs a remote-execution workspace in Pulumi Cloud.
title: Terraform workspaces
h1: Terraform workspaces
menu:
  delivery:
    name: Terraform workspaces
    parent: delivery-concepts
    weight: 35
aliases: []
---

A `TerraformWorkspace` runs Terraform in a stage. It targets a Terraform workspace that Pulumi Cloud runs with [remote execution](/docs/integrations/terraform/remote-execution/), so a pipeline can promote one commit of a Terraform or OpenTofu configuration through its stages alongside your stacks and jobs.

`TerraformWorkspace` needs version 0.5.0 or later of the Delivery SDK.

## Before you start

A `TerraformWorkspace` updates a workspace that already exists. It doesn't create one. For each workspace a pipeline targets:

1. Store the state of the workspace in Pulumi Cloud. See [Terraform state backend](/docs/integrations/terraform/state-backend/).
1. Create the workspace before the first run, for example with `terraform workspace new dev` in a configuration whose `cloud` block points at Pulumi Cloud. The workspace must be in the pipeline's organization.
1. Make sure the workspace uses remote execution, which means its `terraform:execution-mode` [stack tag](/docs/iac/concepts/stacks/#stack-tags) is `remote`. Workspaces created through the Terraform or OpenTofu CLI use remote execution by default. A run on a workspace with local execution fails with an error that asks you to enable remote execution. See [Control execution mode](/docs/integrations/terraform/remote-execution/#control-execution-mode).
1. Give the workspace cloud credentials, as described in [Credentials and secrets](#credentials-and-secrets).

## Adding a workspace to a stage

A `TerraformWorkspace` names its `stage`, the target `workspace`, the `source` to check out, and the `workingDirectory` that Terraform runs in. This pipeline applies one commit of a Terraform configuration to the `dev` workspace, then waits for an approval before it applies the same commit to the `prod` workspace:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
import * as delivery from "@pulumi/delivery";

const repo = new delivery.GitHubSource("repo", {
    repository: "acme/shop-infra",
    branch: "main",
});

const pipeline = new delivery.Pipeline("shop-infra");

const dev = new delivery.Stage("dev", { pipeline });
const devInfra = new delivery.TerraformWorkspace("dev-infra", {
    stage: dev,
    workspace: "shop-infra_dev",
    source: repo,
    workingDirectory: "terraform",
    variables: { env: "dev", retention_days: "14" },
});

const prod = new delivery.Stage("prod", {
    pipeline,
    from: [dev],
    when: delivery.approval({ approvers: ["platform-leads"] }),
});
new delivery.TerraformWorkspace("prod-infra", {
    stage: prod,
    workspace: "shop-infra_prod",
    source: repo,
    workingDirectory: "terraform",
    variables: { env: "prod" },
});
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import pulumi_delivery as delivery

repo = delivery.GitHubSource("repo", repository="acme/shop-infra", branch="main")

pipeline = delivery.Pipeline("shop-infra")

dev = delivery.Stage("dev", pipeline=pipeline)
dev_infra = delivery.TerraformWorkspace(
    "dev-infra",
    stage=dev,
    workspace="shop-infra_dev",
    source=repo,
    working_directory="terraform",
    variables={"env": "dev", "retention_days": "14"},
)

prod = delivery.Stage(
    "prod",
    pipeline=pipeline,
    from_=[dev],
    when=delivery.RuleArgs(kind="approval", approvers=["platform-leads"]),
)
delivery.TerraformWorkspace(
    "prod-infra",
    stage=prod,
    workspace="shop-infra_prod",
    source=repo,
    working_directory="terraform",
    variables={"env": "prod"},
)
```

{{% /choosable %}}
{{% choosable language go %}}

```go
package main

import (
	"github.com/pulumi/pulumi-delivery/sdk/go/delivery"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		repo, err := delivery.NewGitHubSource(ctx, "repo", &delivery.GitHubSourceArgs{
			Repository: pulumi.String("acme/shop-infra"),
			Branch:     pulumi.String("main"),
		})
		if err != nil {
			return err
		}

		pipeline, err := delivery.NewPipeline(ctx, "shop-infra", nil)
		if err != nil {
			return err
		}

		dev, err := delivery.NewStage(ctx, "dev", &delivery.StageArgs{Pipeline: pipeline})
		if err != nil {
			return err
		}
		_, err = delivery.NewTerraformWorkspace(ctx, "dev-infra", &delivery.TerraformWorkspaceArgs{
			Stage:            dev,
			Workspace:        pulumi.String("shop-infra_dev"),
			Source:           repo,
			WorkingDirectory: pulumi.String("terraform"),
			Variables:        pulumi.StringMap{"env": pulumi.String("dev"), "retention_days": pulumi.String("14")},
		})
		if err != nil {
			return err
		}

		prod, err := delivery.NewStage(ctx, "prod", &delivery.StageArgs{
			Pipeline: pipeline,
			From:     delivery.StageArray{dev},
			When: delivery.RuleArgs{
				Kind:      pulumi.String("approval"),
				Approvers: pulumi.StringArray{pulumi.String("platform-leads")},
			},
		})
		if err != nil {
			return err
		}
		_, err = delivery.NewTerraformWorkspace(ctx, "prod-infra", &delivery.TerraformWorkspaceArgs{
			Stage:            prod,
			Workspace:        pulumi.String("shop-infra_prod"),
			Source:           repo,
			WorkingDirectory: pulumi.String("terraform"),
			Variables:        pulumi.StringMap{"env": pulumi.String("prod")},
		})
		return err
	})
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
using Pulumi;
using Pulumi.Delivery;
using Pulumi.Delivery.Inputs;

return await Deployment.RunAsync(() =>
{
    var repo = new GitHubSource("repo", new GitHubSourceArgs
    {
        Repository = "acme/shop-infra",
        Branch = "main",
    });

    var pipeline = new Pipeline("shop-infra");

    var dev = new Stage("dev", new StageArgs { Pipeline = pipeline });
    var devInfra = new TerraformWorkspace("dev-infra", new TerraformWorkspaceArgs
    {
        Stage = dev,
        Workspace = "shop-infra_dev",
        Source = repo,
        WorkingDirectory = "terraform",
        Variables = { ["env"] = "dev", ["retention_days"] = "14" },
    });

    var prod = new Stage("prod", new StageArgs
    {
        Pipeline = pipeline,
        From = { dev },
        When = new RuleArgs { Kind = "approval", Approvers = { "platform-leads" } },
    });
    new TerraformWorkspace("prod-infra", new TerraformWorkspaceArgs
    {
        Stage = prod,
        Workspace = "shop-infra_prod",
        Source = repo,
        WorkingDirectory = "terraform",
        Variables = { ["env"] = "prod" },
    });
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java
package myproject;

import com.pulumi.Pulumi;
import com.pulumi.delivery.*;
import com.pulumi.delivery.inputs.*;
import java.util.Map;

public class App {
    public static void main(String[] args) {
        Pulumi.run(ctx -> {
            var repo = new GitHubSource("repo", GitHubSourceArgs.builder()
                .repository("acme/shop-infra")
                .branch("main")
                .build());

            var pipeline = new Pipeline("shop-infra");

            var dev = new Stage("dev", StageArgs.builder().pipeline(pipeline).build());
            var devInfra = new TerraformWorkspace("dev-infra", TerraformWorkspaceArgs.builder()
                .stage(dev)
                .workspace("shop-infra_dev")
                .source(repo)
                .workingDirectory("terraform")
                .variables(Map.of("env", "dev", "retention_days", "14"))
                .build());

            var prod = new Stage("prod", StageArgs.builder()
                .pipeline(pipeline)
                .from(dev)
                .when(RuleArgs.builder()
                    .kind("approval")
                    .approvers("platform-leads")
                    .build())
                .build());
            new TerraformWorkspace("prod-infra", TerraformWorkspaceArgs.builder()
                .stage(prod)
                .workspace("shop-infra_prod")
                .source(repo)
                .workingDirectory("terraform")
                .variables(Map.of("env", "prod"))
                .build());
        });
    }
}
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
name: shop-infra-delivery
runtime: yaml

resources:
  repo:
    type: delivery:GitHubSource
    properties:
      repository: acme/shop-infra
      branch: main
  shopInfra:
    type: delivery:Pipeline

  dev:
    type: delivery:Stage
    properties:
      pipeline: ${shopInfra}
  devInfra:
    type: delivery:TerraformWorkspace
    properties:
      stage: ${dev}
      workspace: shop-infra_dev
      source: ${repo}
      workingDirectory: terraform
      variables:
        env: dev
        retention_days: "14"

  prod:
    type: delivery:Stage
    properties:
      pipeline: ${shopInfra}
      from:
        - ${dev}
      when:
        kind: approval
        approvers:
          - platform-leads
  prodInfra:
    type: delivery:TerraformWorkspace
    properties:
      stage: ${prod}
      workspace: shop-infra_prod
      source: ${repo}
      workingDirectory: terraform
      variables:
        env: prod
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
terraform {
  required_providers {
    delivery = {
      source = "pulumi/delivery"
    }
  }
}

resource "delivery_git_hub_source" "repo" {
  repository = "acme/shop-infra"
  branch     = "main"
}

resource "delivery_pipeline" "shop_infra" {}

resource "delivery_stage" "dev" {
  pipeline = delivery_pipeline.shop_infra
}

resource "delivery_terraform_workspace" "dev_infra" {
  stage             = delivery_stage.dev
  workspace         = "shop-infra_dev"
  source            = delivery_git_hub_source.repo
  working_directory = "terraform"
  variables = {
    env            = "dev"
    retention_days = "14"
  }
}

resource "delivery_stage" "prod" {
  pipeline = delivery_pipeline.shop_infra
  from     = [delivery_stage.dev]
  when = {
    kind      = "approval"
    approvers = ["platform-leads"]
  }
}

resource "delivery_terraform_workspace" "prod_infra" {
  stage             = delivery_stage.prod
  workspace         = "shop-infra_prod"
  source            = delivery_git_hub_source.repo
  working_directory = "terraform"
  variables = {
    env = "prod"
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

### The workspace name

`workspace` is the name of the workspace as the Terraform CLI writes it in a `cloud` block: `<project>_<stack>`, without the organization. For example, `shop-infra_dev` is the `dev` stack of the `shop-infra` project in Pulumi Cloud. A value that isn't in that form, such as `acme/shop-infra_dev` or `shop-infra/dev`, is rejected when the pipeline program runs.

Declare a Terraform workspace only as a `TerraformWorkspace`. If you list one as an entry in a `Stacks` resource instead, Delivery refuses it with an error that tells you to declare it as a `delivery.TerraformWorkspace` member.

### Source and working directory

Delivery checks out the commit the run pinned for `source` and runs Terraform in `workingDirectory`, a path relative to the repository root. The [VCS settings](/docs/integrations/terraform/remote-execution/#automate-with-vcs-triggers) of the workspace itself aren't used, so the pipeline decides which commit each stage applies, whatever branch or directory the workspace is configured to watch.

## Variables

`variables` sets Terraform input variables for the run. Each value is a plain string, so write numbers and booleans as strings, such as `"14"` or `"true"`, and Terraform converts them to the type the variable declares.

Delivery writes the variables to a file named `zzz-run-variables.auto.tfvars.json` in the working directory. Terraform loads `.auto.tfvars` files in alphabetical order, and later files win, so a value set in `variables` overrides the same variable in a `.tfvars` file committed to the repository. Delivery adds the file only to the run's copy of the configuration, so nothing is committed to your repository.

`variables` can't hold secrets: a secret value is rejected when the pipeline is registered. Keep secrets in the ESC environment linked to the workspace instead, as the next section describes.

## Credentials and secrets

A `TerraformWorkspace` has no `environment` property. The run gets its credentials and secrets from the [Pulumi ESC (Environments, Secrets, and Configuration)](/docs/esc/) environment linked to the workspace, which Pulumi Cloud creates with the same name as the workspace. To give the run cloud credentials, [import](/docs/esc/concepts/imports/) an environment that provides them into the linked environment and expose them as environment variables. See [Provide credentials with ESC](/docs/integrations/terraform/remote-execution/#provide-credentials-with-esc).

To run as a service principal or team other than the stage's identity, set `servicePrincipal`. See [Identity](/docs/delivery/concepts/identity/).

## Outputs

The `outputs` property holds the root module's outputs after the run, keyed by output name. If one output is secret, the whole `outputs` map is tracked as a secret.

A later resource in the same stage, or in a later stage, can read them. This `Stacks` entry passes a table name from the `dev` workspace to a Pulumi stack's config. Because the entry uses an output of `devInfra`, it waits until the Terraform run finishes:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
new delivery.Stacks("dev-app", {
    stage: dev,
    stacks: {
        app: {
            stack: "shop-app/dev",
            source: repo,
            directory: "app",
            config: { tableName: devInfra.outputs.apply(o => String(o["table_name"])) },
        },
    },
});
```

{{% /choosable %}}
{{% choosable language python %}}

```python
delivery.Stacks(
    "dev-app",
    stage=dev,
    stacks={
        "app": {
            "stack": "shop-app/dev",
            "source": repo,
            "directory": "app",
            "config": {"tableName": dev_infra.outputs.apply(lambda o: str(o["table_name"]))},
        },
    },
)
```

{{% /choosable %}}
{{% choosable language go %}}

```go
_, err = delivery.NewStacks(ctx, "dev-app", &delivery.StacksArgs{
	Stage: dev,
	Stacks: delivery.StacksEntryMap{
		"app": delivery.StacksEntryArgs{
			Stack:     pulumi.String("shop-app/dev"),
			Source:    repo,
			Directory: pulumi.String("app"),
			Config: pulumi.StringMap{
				"tableName": devInfra.Outputs.ApplyT(func(o map[string]interface{}) string {
					return fmt.Sprint(o["table_name"])
				}).(pulumi.StringOutput),
			},
		},
	},
})
if err != nil {
	return err
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
new Stacks("dev-app", new StacksArgs
{
    Stage = dev,
    Stacks =
    {
        ["app"] = new StacksEntryArgs
        {
            Stack = "shop-app/dev",
            Source = repo,
            Directory = "app",
            Config = { ["tableName"] = devInfra.Outputs.Apply(o => o["table_name"].ToString()!) },
        },
    },
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java
new Stacks("dev-app", StacksArgs.builder()
    .stage(dev)
    .stacks(Map.of("app", StacksEntryArgs.builder()
        .stack("shop-app/dev")
        .source(repo)
        .directory("app")
        .config(devInfra.outputs().applyValue(o -> Map.of(
            "tableName", String.valueOf(o.get("table_name")))))
        .build()))
    .build());
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
resources:
  devApp:
    type: delivery:Stacks
    properties:
      stage: ${dev}
      stacks:
        app:
          stack: shop-app/dev
          source: ${repo}
          directory: app
          config:
            tableName: ${devInfra.outputs["table_name"]}
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
resource "delivery_stacks" "dev_app" {
  stage = delivery_stage.dev
  stacks = {
    app = {
      stack     = "shop-app/dev"
      source    = delivery_git_hub_source.repo
      directory = "app"
      config = {
        tableName = delivery_terraform_workspace.dev_infra.outputs["table_name"]
      }
    }
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

## Timeout

`timeout` sets the maximum time of the Terraform run. It's a duration such as `30m` or `1h30m`, from 5 minutes to 24 hours in whole seconds, and the default is 2 hours.

The timeout covers the whole run, including the time it spends queued. Pulumi Cloud [runs one apply at a time](/docs/integrations/terraform/remote-execution/#run-serialization) on each workspace, so a run that waits behind another run on the same workspace uses up part of its timeout before it starts.

## Limitations

`TerraformWorkspace` is part of the Pulumi Delivery public preview, and two things work differently from stacks today. Gates don't preview Terraform workspaces: an approval gate on a stage with a `TerraformWorkspace` shows that Terraform members are not previewed yet, so approvers don't see the Terraform plan. And once a stage's gate passes, each Terraform run plans and applies without stopping to confirm the plan. To check a change before it reaches a workspace, review the run of an earlier stage that applied the same commit.

## Next steps

- Learn how stages run and how gates control promotion in [Stages and gates](/docs/delivery/concepts/stages-and-gates/).
- Update Pulumi stacks and run commands in the same stages with [Stacks and jobs](/docs/delivery/concepts/stacks-and-jobs/).
- Read how Pulumi Cloud runs Terraform in [Remote execution for Terraform and OpenTofu](/docs/integrations/terraform/remote-execution/).
