---
title_tag: "Pulumi HCL | Languages & SDKs"
meta_desc: Write Pulumi programs in HCL, including the .tf files, modules, and .tfvars you already have, with Pulumi state, secrets, policies, and components.
title: HCL
h1: Pulumi & HCL
menu:
    iac:
        name: HCL
        parent: iac-languages
        weight: 7
        identifier: iac-languages-hcl
    languages:
        identifier: hcl-language
        weight: 7

aliases:
- /docs/languages-sdks/hcl/
---

Pulumi supports writing your infrastructure as code in HCL. Pulumi HCL is a language plugin that runs programs written in [Terraform](https://developer.hashicorp.com/terraform)'s HCL syntax on the Pulumi engine:

- **No rewrite**: existing `.tf` files, [`module` blocks](/docs/iac/languages-sdks/hcl/hcl-language-reference/#modules), and [`.tfvars` files](/docs/iac/languages-sdks/hcl/hcl-language-reference/#setting-variable-values) run as a Pulumi program, usually with few or no changes, and the HCL your team and coding agents already write carries over.
- **Pulumi's engine and platform**: state management, encrypted secrets, [Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/), and [Pulumi ESC](/docs/esc/) work the same way they do for every other Pulumi language.
- **Providers from both ecosystems**: use any provider in the OpenTofu registry, or a native Pulumi provider from the [Pulumi Registry](/registry/).
- **Components for every language**: package an HCL module as a [component](/docs/iac/languages-sdks/hcl/hcl-component-reference/) that programs in TypeScript, Python, Go, .NET, Java, YAML, or HCL can use.

Pulumi HCL is developed in the [pulumi/pulumi-hcl](https://github.com/pulumi/pulumi-hcl) repository.

## Prerequisites

All you need to use Pulumi HCL is the [Pulumi CLI](/docs/install/), version 3.256.0 or later. The CLI downloads the HCL language and converter plugins automatically the first time you run an HCL project.

## Example

Pulumi HCL runs the same `.tf` files you would write for Terraform or OpenTofu. A project consists of a `Pulumi.yaml` with `runtime: hcl` and one or more `.tf` files in the project directory. Variable values load from `terraform.tfvars` and `*.auto.tfvars` files, stack configuration, and `TF_VAR_` environment variables, just as you'd expect.

`Pulumi.yaml`:

```yaml
name: simple-hcl
runtime: hcl
description: A simple Pulumi HCL project
```

`main.tf`:

```hcl
terraform {
  required_providers {
    random = {
      source  = "hashicorp/random"
      version = ">= 3.0.0"
    }
  }
}

variable "prefix" {
  type    = string
  default = "test"
}

resource "random_pet" "my_pet" {
  prefix = var.prefix
  length = 2
}

output "pet_name" {
  value = random_pet.my_pet.id
}
```

{{% notes type="info" %}}
Providers [resolve the same way as OpenTofu](/docs/iac/languages-sdks/hcl/hcl-language-reference/#required-providers): an unqualified source such as `random` (or a fully-qualified `hashicorp/random`) is looked up in the [OpenTofu registry](https://opentofu.org/registry/) and bridged into Pulumi automatically, so a provider that exists there needs no `required_providers` entry. Prefix a source with `pulumi/` (for example, `pulumi/aws`) to consume a native Pulumi provider instead. Packages that exist only in the Pulumi Registry, such as `command`, `eks`, `awsx`, `docker-build`, and `pulumiservice`, must be declared with a `pulumi/` source; see [Required providers](/docs/iac/languages-sdks/hcl/hcl-language-reference/#required-providers).
{{% /notes %}}

Run `pulumi install` to fetch the SDKs for the providers your program uses, then `pulumi up` to deploy:

```bash
$ pulumi install
$ pulumi up
```

Re-run `pulumi install` whenever you change the set of providers your program uses.

`pulumi install` writes descriptor files for each provider to `sdks/<provider>/hcl.sdk.json` in your project directory. You should check these files into version control along with the rest of your program, as they ensure teammates and CI processes resolve provider versions consistently.

Further examples are available in the [Pulumi HCL GitHub repository](https://github.com/pulumi/pulumi-hcl/tree/master/examples). The specification for Pulumi HCL programs is in the [Pulumi HCL reference](/docs/iac/languages-sdks/hcl/hcl-language-reference/).

## Templates

The fastest way to start a new project is a template. Each one initializes a Pulumi HCL project with starter resources for its cloud:

- `pulumi new hcl`: creates a minimal, cloud-agnostic Pulumi HCL project
- `pulumi new aws-hcl`: creates a starter AWS Pulumi HCL project
- `pulumi new azure-hcl`: creates a starter Azure Pulumi HCL project
- `pulumi new gcp-hcl`: creates a starter Google Cloud Pulumi HCL project
- `pulumi new kubernetes-hcl`: creates a starter Kubernetes Pulumi HCL project

Architecture templates for containers, serverless functions, static websites, virtual machines, and Kubernetes clusters are also available in HCL. Browse them in the [Dev Center](/dev/browse/?tag=hcl), or run `pulumi new` with no arguments to pick one interactively. See the [`pulumi new`](/docs/iac/cli/commands/pulumi_new/) docs for details.

## Bring an existing Terraform project

A directory of `.tf` files becomes a Pulumi HCL project when you add a `Pulumi.yaml` with `runtime: hcl` next to it. Run `pulumi install`, then bring the resources your Terraform state already tracks into your Pulumi stack with `pulumi import --from hcl`, so Pulumi adopts them instead of creating new ones. The [migration guide](/docs/iac/guides/migration/migrating-to-pulumi/from-terraform/#keep-your-code-in-hcl) walks through the import step, and [Terraform & OpenTofu](/docs/integrations/terraform/) lists everything else Pulumi offers Terraform users, including using Pulumi Cloud as a Terraform state backend.

## Components

Any directory of `.tf` files with a `PulumiPlugin.yaml` containing `runtime: hcl` is a Pulumi component that programs in any Pulumi language can consume through `pulumi package add`. See the [Pulumi HCL component reference](/docs/iac/languages-sdks/hcl/hcl-component-reference/).

An HCL program can also use components written in other Pulumi languages, such as `awsx_ec2_vpc` from the `awsx` package. Declare the package with a `pulumi/` source and use the component as a `resource` block; see the HCL example on [Components](/docs/iac/concepts/components/).

## Using Pulumi Cloud from HCL

Pulumi HCL projects are ordinary Pulumi projects, so Pulumi Cloud features that work at the stack level apply to them unchanged:

- **State and secrets**: stacks store state in [Pulumi Cloud or a DIY backend](/docs/iac/concepts/state-and-backends/), and `sensitive` variables are stored as encrypted [secrets](/docs/iac/concepts/secrets/).
- **Configuration and ESC**: stack configuration, including values imported from [Pulumi ESC environments](/docs/esc/guides/pulumi-iac/adopt-esc-for-config-and-secrets/), reaches the program as `variable` values.
- **Policies**: [Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/) written in TypeScript, Python, or OPA apply to HCL programs like any other.
- **Pulumi Cloud resources**: manage Pulumi Cloud itself, such as deployment settings, schedules, webhooks, and teams, from HCL with the [`pulumiservice` provider](/registry/packages/pulumiservice/).

## Pulumi features not available in HCL

A few Pulumi features live in the language SDKs, so Pulumi HCL doesn't offer them:

| Area | In Pulumi HCL | What to do instead |
|---|---|---|
| [Resource hooks](/docs/iac/concepts/resources/options/hooks/) and [transforms](/docs/iac/concepts/resources/options/transforms/) | Not supported. The [`pulumi` block](/docs/iac/languages-sdks/hcl/hcl-language-reference/#resource-options) doesn't accept them. | Use another Pulumi language for the stack, or apply the logic in a component written in one. |
| Mock-based [unit tests](/docs/iac/guides/testing/unit/) | Not available. | Use [integration tests](/docs/iac/guides/testing/integration/) against a deployed stack. |
| Authoring [policy packs](/docs/discovery-governance/concepts/policy-as-code/policy-packs/), [dynamic providers](/docs/iac/concepts/providers/dynamic-providers/), and programs driven by the [Automation API](/docs/iac/concepts/automation-api/) | Not available. These are features of the language SDKs. | Write those parts in TypeScript, Python, or another general-purpose language; policies still apply to HCL programs. |

If a project outgrows these limits, [`pulumi convert --from hcl`](/docs/integrations/terraform/convert-hcl/) translates it to another Pulumi language.

## Pulumi programming model

The Pulumi programming model defines the core concepts you will use when creating infrastructure as code programs using Pulumi. [Concepts](/docs/iac/concepts/) describes these concepts with examples available in all supported languages.

To learn how the Pulumi programming model is implemented for Pulumi HCL, refer to the [Pulumi HCL reference](/docs/iac/languages-sdks/hcl/hcl-language-reference/).

## Terraform compatibility

Pulumi HCL aims to run valid Terraform configurations without changes. Resources, data sources, variables, locals, outputs, modules, expressions, and most built-in functions work as documented by HashiCorp. A small number of behaviors differ:

- `backend`, `provider_meta`, `required_version`, and `experiments` in the `terraform` block are accepted but ignored with a warning — Pulumi manages state independently. A `cloud` block is an error.
- Terraform state files are not read or written. Bring existing resources into Pulumi with `pulumi import --from hcl <statefile>` rather than reusing a Terraform state file.
- Provisioner `connection` blocks support SSH only; WinRM is not supported.

For the full list of differences and unsupported features, see the [Terraform compatibility section](/docs/iac/languages-sdks/hcl/hcl-language-reference/#terraform-compatibility) of the reference.

## HCL packages

By default, providers resolve against the [OpenTofu registry](https://opentofu.org/registry/) and are bridged into Pulumi automatically, just as they are in OpenTofu. Pin a source and version with a `terraform` `required_providers` block when you need to.

The [Pulumi Registry](/registry/) also houses hundreds of native Pulumi packages. Consume one instead of the bridged Terraform provider by declaring its source with the `pulumi/` namespace (for example, `pulumi/kubernetes`) in a `required_providers` block. Pulumi-sourced packages take an exact version such as `6.0.0` rather than a version constraint.
