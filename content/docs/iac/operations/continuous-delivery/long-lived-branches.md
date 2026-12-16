---
title_tag: "Promoting Changes with Long-Lived Branches | CI/CD"
meta_desc: Promote Pulumi changes through dev, staging, and prod with one branch per environment, preview every environment, and move to trunk-based development.
title: Long-lived branches
h1: Promoting changes with long-lived branches
menu:
    iac:
        name: Long-lived branches
        parent: iac-operations-cicd
        weight: 5
---

Some teams keep a long-lived branch for each environment, such as `main`, `staging`, and `prod`, and promote a change by merging it from one branch to the next. This guide covers how to map those branches to Pulumi stacks, how to preview a pull request against every environment, how GitHub Actions, Pulumi Deployments, and Pulumi Delivery each fit this model, and how to move to [trunk-based development](/docs/iac/operations/continuous-delivery/#the-trunk-based-development-workflow) without losing your gates.

## Map branches to stacks

Give each environment its own [stack](/docs/iac/concepts/stacks/) of the same project, and have each branch deploy only its own stack. Use your repository's default branch, such as `main`, for the first environment, and add a branch for each environment after it:

| Branch | Stack | Deploys when |
| --- | --- | --- |
| `main` | `dev` | A pull request merges into `main` |
| `staging` | `staging` | `main` merges into `staging` |
| `prod` | `prod` | `staging` merges into `prod` |

Because feature work merges into the default branch, pull requests target `main` without anyone changing the base branch, and promotion is the only step that touches the other branches. If you don't need a staging environment, leave out the `staging` branch and promote from `main` straight to `prod`.

Differences between environments, such as instance sizes or replica counts, belong in each stack's [configuration](/docs/iac/concepts/config/), not in branch-specific code. The code on each branch should differ only by the changes that haven't been promoted to it yet.

If you deploy with Pulumi Deployments, manage each stack's [deployment settings](/docs/deployments/concepts/settings/) in code with the [`pulumiservice.DeploymentSettings`](/registry/packages/pulumiservice/api-docs/deploymentsettings/) resource rather than in the Pulumi Cloud console. The branch-to-stack mapping is then reviewed like any other change, and running `pulumi up --refresh` on that program reverts a setting someone changed by hand:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
import * as pulumi from "@pulumi/pulumi";
import * as pulumiservice from "@pulumi/pulumiservice";

const environments = [
    { stack: "dev", branch: "main" },
    { stack: "staging", branch: "staging" },
    { stack: "prod", branch: "prod" },
];

for (const { stack, branch } of environments) {
    new pulumiservice.DeploymentSettings(stack, {
        organization: pulumi.getOrganization(),
        project: "infra",
        stack: stack,
        sourceContext: { git: { branch: branch, repoDir: "infra" } },
        vcs: {
            provider: "github",
            repository: "acme/infra",
            paths: ["infra/**"],
            previewPullRequests: true,
            deployCommits: true,
        },
    });
}
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import pulumi
import pulumi_pulumiservice as pulumiservice

environments = [
    {"stack": "dev", "branch": "main"},
    {"stack": "staging", "branch": "staging"},
    {"stack": "prod", "branch": "prod"},
]

for env in environments:
    pulumiservice.DeploymentSettings(
        env["stack"],
        organization=pulumi.get_organization(),
        project="infra",
        stack=env["stack"],
        source_context={"git": {"branch": env["branch"], "repo_dir": "infra"}},
        vcs={
            "provider": "github",
            "repository": "acme/infra",
            "paths": ["infra/**"],
            "preview_pull_requests": True,
            "deploy_commits": True,
        },
    )
```

{{% /choosable %}}
{{% choosable language go %}}

```go
package main

import (
	"github.com/pulumi/pulumi-pulumiservice/sdk/go/pulumiservice"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		environments := []struct{ Stack, Branch string }{
			{"dev", "main"},
			{"staging", "staging"},
			{"prod", "prod"},
		}

		for _, env := range environments {
			_, err := pulumiservice.NewDeploymentSettings(ctx, env.Stack, &pulumiservice.DeploymentSettingsArgs{
				Organization: pulumi.String(ctx.Organization()),
				Project:      pulumi.String("infra"),
				Stack:        pulumi.String(env.Stack),
				SourceContext: &pulumiservice.DeploymentSettingsSourceContextArgs{
					Git: &pulumiservice.DeploymentSettingsGitSourceArgs{
						Branch:  pulumi.String(env.Branch),
						RepoDir: pulumi.String("infra"),
					},
				},
				Vcs: &pulumiservice.DeploymentSettingsVcsArgs{
					Provider:            pulumi.String("github"),
					Repository:          pulumi.String("acme/infra"),
					Paths:               pulumi.StringArray{pulumi.String("infra/**")},
					PreviewPullRequests: pulumi.Bool(true),
					DeployCommits:       pulumi.Bool(true),
				},
			})
			if err != nil {
				return err
			}
		}
		return nil
	})
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
using Pulumi;
using Pulumi.PulumiService;
using Pulumi.PulumiService.Inputs;

return await Deployment.RunAsync(() =>
{
    var environments = new[]
    {
        (Stack: "dev", Branch: "main"),
        (Stack: "staging", Branch: "staging"),
        (Stack: "prod", Branch: "prod"),
    };

    foreach (var env in environments)
    {
        new DeploymentSettings(env.Stack, new DeploymentSettingsArgs
        {
            Organization = Deployment.Instance.OrganizationName,
            Project = "infra",
            Stack = env.Stack,
            SourceContext = new DeploymentSettingsSourceContextArgs
            {
                Git = new DeploymentSettingsGitSourceArgs { Branch = env.Branch, RepoDir = "infra" },
            },
            Vcs = new DeploymentSettingsVcsArgs
            {
                Provider = "github",
                Repository = "acme/infra",
                Paths = { "infra/**" },
                PreviewPullRequests = true,
                DeployCommits = true,
            },
        });
    }
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java
package myproject;

import com.pulumi.Pulumi;
import com.pulumi.pulumiservice.DeploymentSettings;
import com.pulumi.pulumiservice.DeploymentSettingsArgs;
import com.pulumi.pulumiservice.inputs.DeploymentSettingsGitSourceArgs;
import com.pulumi.pulumiservice.inputs.DeploymentSettingsSourceContextArgs;
import com.pulumi.pulumiservice.inputs.DeploymentSettingsVcsArgs;
import java.util.Map;

public class App {
    public static void main(String[] args) {
        Pulumi.run(ctx -> {
            var environments = Map.of(
                "dev", "main",
                "staging", "staging",
                "prod", "prod");

            environments.forEach((stack, branch) -> {
                new DeploymentSettings(stack, DeploymentSettingsArgs.builder()
                    .organization(ctx.organizationName())
                    .project("infra")
                    .stack(stack)
                    .sourceContext(DeploymentSettingsSourceContextArgs.builder()
                        .git(DeploymentSettingsGitSourceArgs.builder()
                            .branch(branch)
                            .repoDir("infra")
                            .build())
                        .build())
                    .vcs(DeploymentSettingsVcsArgs.builder()
                        .provider("github")
                        .repository("acme/infra")
                        .paths("infra/**")
                        .previewPullRequests(true)
                        .deployCommits(true)
                        .build())
                    .build());
            });
        });
    }
}
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
name: deployment-settings
runtime: yaml
resources:
  dev:
    type: pulumiservice:DeploymentSettings
    properties:
      organization: ${pulumi.organization}
      project: infra
      stack: dev
      sourceContext:
        git:
          branch: main
          repoDir: infra
      vcs:
        provider: github
        repository: acme/infra
        paths: ["infra/**"]
        previewPullRequests: true
        deployCommits: true
  staging:
    type: pulumiservice:DeploymentSettings
    properties:
      organization: ${pulumi.organization}
      project: infra
      stack: staging
      sourceContext:
        git:
          branch: staging
          repoDir: infra
      vcs:
        provider: github
        repository: acme/infra
        paths: ["infra/**"]
        previewPullRequests: true
        deployCommits: true
  prod:
    type: pulumiservice:DeploymentSettings
    properties:
      organization: ${pulumi.organization}
      project: infra
      stack: prod
      sourceContext:
        git:
          branch: prod
          repoDir: infra
      vcs:
        provider: github
        repository: acme/infra
        paths: ["infra/**"]
        previewPullRequests: true
        deployCommits: true
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
terraform {
  required_providers {
    pulumiservice = {
      source = "pulumi/pulumiservice"
    }
  }
}

locals {
  environments = {
    dev     = "main"
    staging = "staging"
    prod    = "prod"
  }
}

resource "pulumiservice_deployment_settings" "env" {
  for_each = local.environments

  organization = pulumi.organization
  project      = "infra"
  stack        = each.key

  source_context = {
    git = {
      branch   = each.value
      repo_dir = "infra"
    }
  }

  vcs = {
    provider              = "github"
    repository            = "acme/infra"
    paths                 = ["infra/**"]
    preview_pull_requests = true
    deploy_commits        = true
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

## Keep long-lived branches healthy

Long-lived branches stay useful only while each one is the branch before it minus the changes that haven't been promoted yet. A few habits keep them that way:

- **Keep every stack's configuration file on every branch, and change it on `main`.** Pulumi reads a stack's configuration from the branch being previewed or deployed, so a preview of `prod` from a pull request into `main` uses `main`'s copy of `Pulumi.prod.yaml`. Change configuration on `main` and promote it like code, rather than only on the environment's own branch, so every branch's copy agrees.
- **Promote in one direction only.** Changes move from `main` to `staging` to `prod`. Merging `prod` back into `staging` and `main` is the only exception, and only to bring a hotfix back.
- **Merge hotfixes back the same day.** A fix applied directly to `prod` that never reaches `main` and `staging` is missing from `dev` and `staging`, every preview of `prod` from `main` shows the fix being undone, and a later change to the same lines conflicts at promotion time.
- **Keep feature branches short-lived.** Branch from `main`, merge back into `main`, and delete the branch. A long-running feature branch drifts from every environment, and its previews get harder to read.

## Preview every environment on a pull request

A pull request into `main` is normally previewed only against the `dev` stack, but reviewers often want to know what the change will do in staging and production as well. You can preview the pull request against every stack. Read those previews carefully, because they don't all mean the same thing.

Each preview runs the pull request's code against that environment's current state. For `dev`, that's the change under review. For any later environment, the preview also includes everything already merged into `main` that hasn't been promoted to that environment yet. A preview against `prod` answers "what would production look like if this code reached it," not "what does this pull request change in production."

This is the same effect described in [Previewing infrastructure changes](/docs/iac/operations/continuous-delivery/#previewing-infrastructure-changes), applied across environments: the further an environment is behind `main`, the more its preview shows that isn't part of the pull request.

## Tool by tool

### GitHub Actions

In [GitHub Actions](/docs/iac/operations/continuous-delivery/github-actions/), a matrix job previews a pull request against every stack, whichever branch the pull request targets. Each preview posts its own comment on the pull request: The workflow authenticates with OIDC instead of a stored token, so set that up first, as described in [Authentication](#authentication).

```yaml
name: Preview all environments
on:
  pull_request:
    paths: ["infra/**"]
permissions:
  contents: read
  id-token: write
  pull-requests: write
jobs:
  preview:
    strategy:
      fail-fast: false
      matrix:
        stack: [dev, staging, prod]
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7
      - uses: pulumi/auth-actions@v2
        with:
          organization: acme
          requested-token-type: urn:pulumi:token-type:access_token:organization
      - uses: pulumi/actions@v7
        with:
          command: preview
          stack-name: acme/infra/${{ matrix.stack }}
          work-dir: infra
          comment-on-pr: true
          edit-pr-comment: true
```

Deploy with a workflow that runs on pushes to `main`, `staging`, and `prod` and picks the stack from the branch name, so a merge into `staging` updates only the `staging` stack.

### Pulumi Deployments

[Pulumi Deployments](/docs/deployments/) previews a pull request only on stacks whose [configured branch](/docs/deployments/concepts/settings/source/) is the pull request's base branch. A pull request into `main` is previewed on the `dev` stack and nothing else.

To preview the other environments, run a preview on Pulumi Deployments for each remaining stack from your CI system, pinned to the pull request's head commit:

```bash
pulumi deployment run preview \
    --stack acme/infra/staging \
    --git-commit "$PR_HEAD_SHA" \
    --suppress-stream-logs=false
```

After you [move to trunk-based development](#moving-to-trunk-based-development), every stack tracks `main`, so Pulumi Deployments previews a pull request into `main` on every stack without any extra workflow. See [Promote with tags in Pulumi Deployments](#promote-with-tags-in-pulumi-deployments) for the settings.

### Pulumi Delivery

[Pulumi Delivery](/docs/delivery/) doesn't integrate with pull requests. A Delivery pipeline starts after a change merges: its [source](/docs/delivery/concepts/sources-and-triggers/) pins the run to one commit, and that same commit moves through each stage, such as `dev`, then `staging`, then an approval [gate](/docs/delivery/concepts/stages-and-gates/), then `prod`.

Delivery fits trunk-based development rather than long-lived branches: the pipeline, not a branch, decides where a release goes next. To preview pull requests against the stacks a pipeline deploys, run previews from your CI system, as in the [GitHub Actions example](#github-actions).

## Shared components

When environments share [components](/docs/iac/concepts/components/) published as a package, pin each environment to a released version of the package. Don't reference a branch or a moving tag such as `latest`: the same code then deploys different component code depending on when it runs, and a preview no longer predicts what an update will do.

Roll out a new component version the same way you promote any other change: upgrade `dev` first, then promote the version bump to `staging` and `prod`.

## Authentication

Rather than storing a Pulumi access token in your CI system, exchange the CI job's OIDC token for a short-lived Pulumi token. In GitHub Actions, register GitHub as an [OIDC issuer](/docs/administration/guides/oidc-issuers/github/) in Pulumi Cloud and use [`pulumi/auth-actions`](https://github.com/pulumi/auth-actions), as in the examples above.

Have the issuer policy issue an [organization token](/docs/administration/concepts/oidc-issuers/#token-types) with a [custom role](/docs/administration/concepts/rbac/roles/#custom-roles) that grants only what the pipeline needs. For example, a [tag-based rule](/docs/administration/concepts/rbac/roles/#tag-based-abac-rules) can allow previews and updates only on stacks tagged for this repository, so the token can't touch anything else in your organization. See [Least privilege in CI/CD with OIDC](/docs/administration/guides/least-privilege/#cicd-with-oidc).

Write the issuer policy's `sub` condition with your repository's [subject claim prefix](/docs/administration/guides/oidc-issuers/github/#find-your-subject-claim-prefix). Newer repositories use GitHub's immutable format, `repo:<owner>@<owner-id>/<repo>@<repo-id>`, so a policy written as `repo:<owner>/<repo>:*` doesn't match, and the token exchange fails with a `401` error that doesn't say why.

## Moving to trunk-based development

Because `main` already deploys `dev`, moving to trunk-based development means replacing the `staging` and `prod` branches with an explicit promotion step. You keep the checks each promotion gives you today:

| With long-lived branches | With trunk-based development |
| --- | --- |
| A pull request into `main` is reviewed and previewed | A pull request into `main` is reviewed and previewed on every stack |
| Merging into `main` deploys `dev` | Merging into `main` deploys `dev` |
| A `main` to `staging` pull request promotes to staging | A tag, a manual workflow, or a Delivery stage promotes to staging |
| A `staging` to `prod` pull request, with its approval, promotes to production | A tag, a protected environment, or a Delivery approval gate promotes to production |

1. Bring the branches level. Promote everything on `main` through to `prod`, and merge any hotfixes back, so all three branches point at the same code.
1. Point the `staging` and `prod` stacks at `main`. With Pulumi Deployments, change `sourceContext.git.branch` in your deployment settings program. With GitHub Actions, run the `staging` and `prod` deployments from `main`.
1. Replace each promotion pull request with an explicit promotion step: a git tag with [tag filters](#promote-with-tags-in-pulumi-deployments) in Pulumi Deployments, a manually started workflow or a protected environment in GitHub Actions, or a stage and gate in a Pulumi Delivery pipeline.
1. Preview every stack on pull requests into `main`.
1. Stop merging into `staging` and `prod`, then delete those branches once nothing deploys from them.

### Promote with tags in Pulumi Deployments

With trunk-based development, every stack's configured branch is `main`, so Pulumi Deployments previews a pull request into `main` on every stack without an extra workflow. To promote, deploy `dev` on every merge and deploy the later environments when a matching git tag is pushed, using [tag filtering](/docs/deployments/concepts/settings/tag-filtering/):

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
import * as pulumi from "@pulumi/pulumi";
import * as pulumiservice from "@pulumi/pulumiservice";

for (const stack of ["dev", "staging", "prod"]) {
    const onTag = stack !== "dev";
    new pulumiservice.DeploymentSettings(stack, {
        organization: pulumi.getOrganization(),
        project: "infra",
        stack: stack,
        sourceContext: { git: { branch: "main", repoDir: "infra" } },
        vcs: {
            provider: "github",
            repository: "acme/infra",
            paths: ["infra/**"],
            previewPullRequests: true,
            deployCommits: !onTag,
            deployTags: onTag,
            tagFilters: onTag ? [`${stack}-*`] : undefined,
        },
    });
}
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import pulumi
import pulumi_pulumiservice as pulumiservice

for stack in ["dev", "staging", "prod"]:
    on_tag = stack != "dev"
    pulumiservice.DeploymentSettings(
        stack,
        organization=pulumi.get_organization(),
        project="infra",
        stack=stack,
        source_context={"git": {"branch": "main", "repo_dir": "infra"}},
        vcs={
            "provider": "github",
            "repository": "acme/infra",
            "paths": ["infra/**"],
            "preview_pull_requests": True,
            "deploy_commits": not on_tag,
            "deploy_tags": on_tag,
            "tag_filters": [f"{stack}-*"] if on_tag else None,
        },
    )
```

{{% /choosable %}}
{{% choosable language go %}}

```go
package main

import (
	"github.com/pulumi/pulumi-pulumiservice/sdk/go/pulumiservice"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		for _, stack := range []string{"dev", "staging", "prod"} {
			onTag := stack != "dev"
			var tagFilters pulumi.StringArray
			if onTag {
				tagFilters = pulumi.StringArray{pulumi.String(stack + "-*")}
			}
			_, err := pulumiservice.NewDeploymentSettings(ctx, stack, &pulumiservice.DeploymentSettingsArgs{
				Organization: pulumi.String(ctx.Organization()),
				Project:      pulumi.String("infra"),
				Stack:        pulumi.String(stack),
				SourceContext: &pulumiservice.DeploymentSettingsSourceContextArgs{
					Git: &pulumiservice.DeploymentSettingsGitSourceArgs{
						Branch:  pulumi.String("main"),
						RepoDir: pulumi.String("infra"),
					},
				},
				Vcs: &pulumiservice.DeploymentSettingsVcsArgs{
					Provider:            pulumi.String("github"),
					Repository:          pulumi.String("acme/infra"),
					Paths:               pulumi.StringArray{pulumi.String("infra/**")},
					PreviewPullRequests: pulumi.Bool(true),
					DeployCommits:       pulumi.Bool(!onTag),
					DeployTags:          pulumi.Bool(onTag),
					TagFilters:          tagFilters,
				},
			})
			if err != nil {
				return err
			}
		}
		return nil
	})
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
using Pulumi;
using Pulumi.PulumiService;
using Pulumi.PulumiService.Inputs;

return await Deployment.RunAsync(() =>
{
    foreach (var stack in new[] { "dev", "staging", "prod" })
    {
        var onTag = stack != "dev";
        var vcs = new DeploymentSettingsVcsArgs
        {
            Provider = "github",
            Repository = "acme/infra",
            Paths = { "infra/**" },
            PreviewPullRequests = true,
            DeployCommits = !onTag,
            DeployTags = onTag,
        };
        if (onTag)
        {
            vcs.TagFilters = new[] { $"{stack}-*" };
        }

        new DeploymentSettings(stack, new DeploymentSettingsArgs
        {
            Organization = Deployment.Instance.OrganizationName,
            Project = "infra",
            Stack = stack,
            SourceContext = new DeploymentSettingsSourceContextArgs
            {
                Git = new DeploymentSettingsGitSourceArgs { Branch = "main", RepoDir = "infra" },
            },
            Vcs = vcs,
        });
    }
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java
package myproject;

import com.pulumi.Pulumi;
import com.pulumi.pulumiservice.DeploymentSettings;
import com.pulumi.pulumiservice.DeploymentSettingsArgs;
import com.pulumi.pulumiservice.inputs.DeploymentSettingsGitSourceArgs;
import com.pulumi.pulumiservice.inputs.DeploymentSettingsSourceContextArgs;
import com.pulumi.pulumiservice.inputs.DeploymentSettingsVcsArgs;
import java.util.List;

public class App {
    public static void main(String[] args) {
        Pulumi.run(ctx -> {
            for (var stack : List.of("dev", "staging", "prod")) {
                var onTag = !stack.equals("dev");
                var vcs = DeploymentSettingsVcsArgs.builder()
                    .provider("github")
                    .repository("acme/infra")
                    .paths("infra/**")
                    .previewPullRequests(true)
                    .deployCommits(!onTag)
                    .deployTags(onTag);
                if (onTag) {
                    vcs.tagFilters(stack + "-*");
                }

                new DeploymentSettings(stack, DeploymentSettingsArgs.builder()
                    .organization(ctx.organizationName())
                    .project("infra")
                    .stack(stack)
                    .sourceContext(DeploymentSettingsSourceContextArgs.builder()
                        .git(DeploymentSettingsGitSourceArgs.builder()
                            .branch("main")
                            .repoDir("infra")
                            .build())
                        .build())
                    .vcs(vcs.build())
                    .build());
            }
        });
    }
}
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
name: deployment-settings
runtime: yaml
resources:
  dev:
    type: pulumiservice:DeploymentSettings
    properties:
      organization: ${pulumi.organization}
      project: infra
      stack: dev
      sourceContext:
        git:
          branch: main
          repoDir: infra
      vcs:
        provider: github
        repository: acme/infra
        paths: ["infra/**"]
        previewPullRequests: true
        deployCommits: true
  staging:
    type: pulumiservice:DeploymentSettings
    properties:
      organization: ${pulumi.organization}
      project: infra
      stack: staging
      sourceContext:
        git:
          branch: main
          repoDir: infra
      vcs:
        provider: github
        repository: acme/infra
        paths: ["infra/**"]
        previewPullRequests: true
        deployCommits: false
        deployTags: true
        tagFilters: ["staging-*"]
  prod:
    type: pulumiservice:DeploymentSettings
    properties:
      organization: ${pulumi.organization}
      project: infra
      stack: prod
      sourceContext:
        git:
          branch: main
          repoDir: infra
      vcs:
        provider: github
        repository: acme/infra
        paths: ["infra/**"]
        previewPullRequests: true
        deployCommits: false
        deployTags: true
        tagFilters: ["prod-*"]
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
terraform {
  required_providers {
    pulumiservice = {
      source = "pulumi/pulumiservice"
    }
  }
}

resource "pulumiservice_deployment_settings" "env" {
  for_each = toset(["dev", "staging", "prod"])

  organization = pulumi.organization
  project      = "infra"
  stack        = each.key

  source_context = {
    git = {
      branch   = "main"
      repo_dir = "infra"
    }
  }

  vcs = {
    provider              = "github"
    repository            = "acme/infra"
    paths                 = ["infra/**"]
    preview_pull_requests = true
    deploy_commits        = each.key == "dev"
    deploy_tags           = each.key != "dev"
    tag_filters           = each.key == "dev" ? null : ["${each.key}-*"]
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

Pushing a tag such as `staging-2026-12-15` deploys the tagged commit to `staging`, and a `prod-*` tag on the same commit then deploys it to production.
