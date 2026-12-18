---
title_tag: "HCL | Languages & SDKs"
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

Pulumi supports writing your infrastructure as code in HCL. Pulumi's HCL support is a language plugin that runs programs written in [Terraform](https://developer.hashicorp.com/terraform)'s HCL syntax on the Pulumi engine:

- **No need to rewrite**: your existing `.tf` files, [`module` blocks](/docs/iac/languages-sdks/hcl/hcl-language-reference/#modules), and [`.tfvars` files](/docs/iac/languages-sdks/hcl/hcl-language-reference/#setting-variable-values) run as a Pulumi program, usually with few or no changes, and the HCL your team and coding agents already write carries over.
- **Pulumi's engine and platform**: state management, encrypted secrets, [Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/), and [Pulumi ESC](/docs/esc/) work the same way they do for every other Pulumi language.
- **Providers from both ecosystems**: use any provider in the OpenTofu registry, or a native Pulumi provider from the [Pulumi Registry](/registry/).
- **Components for every language**: package an HCL module as a [component](/docs/iac/languages-sdks/hcl/hcl-component-reference/) that programs in any Pulumi language can use.

Pulumi's HCL support is open source and under active development in the [pulumi/pulumi-hcl](https://github.com/pulumi/pulumi-hcl) repository.

## Prerequisites

All you need to use HCL with Pulumi is the [Pulumi CLI](/docs/install/), version 3.256.0 or later. The CLI downloads the HCL language and converter plugins automatically the first time you run an HCL project.

## Example

Pulumi runs the same `.tf` files you would write for Terraform or OpenTofu. A project consists of a `Pulumi.yaml` with `runtime: hcl` and one or more `.tf` files in the project directory. Variable values load from `terraform.tfvars` and `*.auto.tfvars` files, stack configuration, and `TF_VAR_` environment variables, just as you'd expect.

`Pulumi.yaml`:

```yaml
name: simple-hcl
runtime: hcl
description: A simple HCL project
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

Further examples are available in the [pulumi/pulumi-hcl repository](https://github.com/pulumi/pulumi-hcl/tree/master/examples). The specification for HCL programs is in the [HCL language reference](/docs/iac/languages-sdks/hcl/hcl-language-reference/).

## Templates

The quickest way to bootstrap a new HCL project is with a starter [template](/docs/iac/guides/building-extending/creating-templates/) for your cloud of choice:

- `pulumi new hcl`: creates a minimal, cloud-agnostic HCL project
- `pulumi new aws-hcl`: creates a minimal AWS project
- `pulumi new azure-hcl`: creates a minimal Azure project
- `pulumi new gcp-hcl`: creates a minimal Google Cloud project
- `pulumi new kubernetes-hcl`: creates a minimal Kubernetes project

Architecture templates for containers, serverless functions, static websites, virtual machines, and Kubernetes clusters are also available in HCL in the [Dev Center](/dev/browse/?tag=hcl). You can also run `pulumi new` with no arguments to choose a template interactively. See the [`pulumi new`](/docs/iac/cli/commands/pulumi_new/) docs for details.

## Bring an existing Terraform project

To run an existing Terraform project on Pulumi, work in the folder that holds its `.tf` files:

1. Add a `Pulumi.yaml` next to them:

    ```yaml
    name: my-project
    runtime: hcl
    ```

1. If the `terraform` block has a `cloud` block, remove it. Pulumi manages state itself and treats a `cloud` block as an error.
1. Create a stack with `pulumi stack init`, then run `pulumi install` to fetch the providers.
1. Import the resources your Terraform state already tracks, so Pulumi adopts them instead of creating new ones:

    ```bash
    $ pulumi import --from hcl terraform.tfstate
    ```

    This imports every managed resource in the state file, including resources inside the modules your program declares. Resources in a module your program doesn't declare are skipped with a warning; [import those individually](/docs/iac/guides/migration/import/) before you deploy.

1. Run `pulumi preview` to check what Pulumi would change, then `pulumi up`.

The [migration guide](/docs/iac/guides/migration/migrating-to-pulumi/from-terraform/#keep-your-code-in-hcl) covers the import step in more detail, and [Terraform & OpenTofu](/docs/integrations/terraform/) lists everything else Pulumi offers Terraform users, including using Pulumi Cloud as a Terraform state backend.

## Components

A Pulumi [component](/docs/iac/concepts/components/) groups related resources behind a single set of inputs and outputs, much like a Terraform module. The difference is that a component can be used by a program written in any Pulumi language, not only HCL.

To turn a Terraform module, or any directory of `.tf` files, into a component, add a `PulumiPlugin.yaml` file next to the `.tf` files. You write this file yourself. It tells Pulumi that the directory is a package other programs can install, and that it runs on HCL:

```yaml
name: my-networking
runtime: hcl
```

The module's `variable` blocks become the component's inputs, and its `output` blocks become its outputs. A program then adds the package with `pulumi package add` and uses the component like any other resource. See the [HCL component reference](/docs/iac/languages-sdks/hcl/hcl-component-reference/) for naming the component, versioning the package, and a full example.

HCL programs can also use components written in other Pulumi languages, such as `awsx_ec2_vpc` from the `awsx` package. Declare the package with a `pulumi/` source and use the component as a `resource` block:

```hcl
terraform {
  required_providers {
    awsx = {
      source  = "pulumi/awsx"
      version = "3.0.0"
    }
  }
}

resource "awsx_ec2_vpc" "vpc" {
  subnet_specs {
    type      = "Public"
    cidr_mask = 22
  }

  subnet_specs {
    type      = "Private"
    cidr_mask = 20
  }
}

output "vpc_id" {
  value = awsx_ec2_vpc.vpc.vpc_id
}
```

See [Consuming a component](/docs/iac/concepts/components/?language=hcl#example-consuming-a-component) for the full example.

## Using Pulumi Cloud from HCL

HCL projects are ordinary Pulumi projects, so Pulumi Cloud features that work at the stack level apply to them unchanged:

- **State and secrets**: stacks store state in [Pulumi Cloud or a DIY backend](/docs/iac/concepts/state-and-backends/), and `sensitive` variables are stored as encrypted [secrets](/docs/iac/concepts/secrets/).
- **Configuration and ESC**: stack configuration, including values imported from [Pulumi ESC environments](/docs/esc/guides/pulumi-iac/adopt-esc-for-config-and-secrets/), is exposed to the program as `variable` values.
- **Policies**: [Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/) written in TypeScript, Python, or OPA apply to HCL programs like any other.
- **Pulumi Cloud features** like deployment settings, schedules, webhooks, and teams can be managed with HCL using the [Pulumi Cloud provider](/registry/packages/pulumiservice/).

## Pulumi features not available in HCL

A few Pulumi features only exist in general-purpose language SDKs, so they're unavailable in HCL programs:

| Area | In HCL | What to do instead |
|---|---|---|
| [Resource hooks](/docs/iac/concepts/resources/options/hooks/) and [transforms](/docs/iac/concepts/resources/options/transforms/) | Not supported. The [`pulumi` block](/docs/iac/languages-sdks/hcl/hcl-language-reference/#resource-options) doesn't accept them. | Use another Pulumi language for the stack, or apply the logic in a component written in one. |
| Mock-based [unit tests](/docs/iac/guides/testing/unit/) | Not available. | Use [integration tests](/docs/iac/guides/testing/integration/) against a deployed stack. |
| Authoring [policy packs](/docs/discovery-governance/concepts/policy-as-code/policy-packs/), [dynamic providers](/docs/iac/concepts/providers/dynamic-providers/), and programs driven by the [Automation API](/docs/iac/concepts/automation-api/) | Not available. These are features of the language SDKs. | Write those parts in TypeScript, Python, or another general-purpose language; policies still apply to HCL programs. |

If your project outgrows these limits, you can use [`pulumi convert --from hcl`](/docs/integrations/terraform/convert-hcl/) to translate it to another Pulumi language.

## Pulumi programming model

The Pulumi programming model defines the core concepts you will use when creating infrastructure as code programs using Pulumi. [Concepts](/docs/iac/concepts/) describes these concepts with examples available in all supported languages.

To learn how the Pulumi programming model is implemented for HCL, refer to the [HCL language reference](/docs/iac/languages-sdks/hcl/hcl-language-reference/). Its [Pulumi concepts in HCL](/docs/iac/languages-sdks/hcl/hcl-language-reference/#pulumi-concepts-in-hcl) table shows how concepts such as get functions, `apply`, and stack references look in HCL.

## Terraform compatibility

Pulumi aims to run valid Terraform configurations without changes. Resources, data sources, variables, locals, outputs, modules, expressions, and most built-in functions work as documented by HashiCorp. A small number of behaviors differ:

- `backend`, `provider_meta`, `required_version`, and `experiments` in the `terraform` block are accepted but ignored with a warning — Pulumi manages state independently. A `cloud` block is an error.
- Terraform state files are not read or written. Bring existing resources into Pulumi with `pulumi import --from hcl <statefile>` rather than reusing a Terraform state file.
- Provisioner `connection` blocks support SSH only; WinRM is not supported.

For the full list of differences and unsupported features, see the [Terraform compatibility section](/docs/iac/languages-sdks/hcl/hcl-language-reference/#terraform-compatibility) of the reference.

## HCL packages

By default, providers resolve against the [OpenTofu registry](https://opentofu.org/registry/) and are bridged into Pulumi automatically, just as they are in OpenTofu. Pin a source and version with a `terraform` `required_providers` block when you need to.

The [Pulumi Registry](/registry/) also houses hundreds of native Pulumi packages. Consume one instead of the bridged Terraform provider by declaring its source with the `pulumi/` namespace (for example, `pulumi/kubernetes`) in a `required_providers` block. Pulumi-sourced packages take an exact version such as `6.0.0` rather than a version constraint.
