---
title_tag: Using Any Terraform Provider
meta_desc: Learn how to use any Terraform or OpenTofu provider in a Pulumi program, including providers that have no pre-built Pulumi package.
title: Any Terraform Provider
h1: Using any Terraform provider
menu:
    iac:
        name: Any Terraform Provider
        parent: iac-concepts-providers
        weight: 5
aliases:
  - /docs/iac/get-started/terraform/terraform-providers/
  - /docs/iac/using-pulumi/pulumi-packages/terraform-provider/
---

{{% notes type="warning" %}}

**Security warning:** Due to a security incident [reported by HashiCorp](https://discuss.hashicorp.com/t/hcsec-2026-64-security-update-regarding-hashicorp-ci-systems/78844), users of this feature are advised to pin any HashiCorp-based Terraform provider to a version released **before Dec 5, 2026**, and pause any automatic upgrades, until HashiCorp says the issue is remediated.

{{% /notes %}}

You can use any [Terraform](https://registry.terraform.io) or [OpenTofu](https://search.opentofu.org) provider directly in your Pulumi programs. Between them, those ecosystems cover thousands of providers spanning clouds, SaaS platforms, on-premises systems, and internal tooling, and the Any Terraform Provider feature makes them available to Pulumi.

Reach for it when:

- **No Pulumi provider exists for the service you need, but a Terraform or OpenTofu provider does.** This is the most common case, and it covers the long tail of SaaS and infrastructure vendors.
- **Your organization maintains its own Terraform provider.** You can point Pulumi at a provider binary on disk, so internal providers work the same way published ones do.
- **You need a provider version that the Pulumi Registry doesn't publish**, such as an older release you're pinned to or a newer one that isn't available in the Pulumi Registry yet.

## Language support

The Any Terraform Provider feature works with every Pulumi language. In every language except Pulumi HCL, `pulumi package add` is how you add a provider; what differs is whether you also get a generated SDK.

In TypeScript, Python, Go, .NET, and Java, `pulumi package add` generates a typed SDK for the provider in your project, so you get autocompletion, type checking, and inline documentation in your editor, the same as with a provider published to the [Pulumi Registry](/registry/).

In YAML there's no SDK to generate. `pulumi package add` records the package in your `Pulumi.yaml`, and you reference its resources by their schema token, which takes the form `<package-name>:<module>:<Resource>`.

{{% notes type="info" %}}
[Pulumi HCL](/docs/iac/languages-sdks/hcl/) doesn't need `pulumi package add` at all. Terraform and OpenTofu providers resolve from the OpenTofu registry and are bridged automatically, the same way they are in OpenTofu. Declare a provider in a `required_providers` block if you want to pin its source and version, then run `pulumi install`.
{{% /notes %}}

## Adding a Terraform provider

Use the [`pulumi package add`](/docs/iac/cli/commands/pulumi_package_add/) command:

```bash
pulumi package add terraform-provider [<registry>/]<author>/<name> [version]
```

Pulumi resolves providers from the [OpenTofu registry](https://search.opentofu.org) by default. That registry is API-compatible with the Terraform registry and mirrors its providers, so in practice a provider published to either one is available. You can also give a fully qualified reference to any server that implements the Terraform registry API.

### Basic example

To add the HashiCorp `random` provider:

```bash
pulumi package add terraform-provider hashicorp/random
```

Along with making the provider available to your program, this adds an entry to your `Pulumi.yaml`:

```yaml
packages:
  random:
    source: terraform-provider
    version: 1.4.0
    parameters:
      - hashicorp/random
```

### Specifying a version

If you don't specify a version, Pulumi uses the latest one available from the registry. Pin the version instead so that everyone on your team and every CI run gets the same provider:

```bash
pulumi package add terraform-provider hashicorp/random 3.7.1
```

The pinned version is recorded in `Pulumi.yaml` alongside the provider name:

```yaml
packages:
  random:
    source: terraform-provider
    version: 1.4.0  # Version of the terraform-provider package
    parameters:
      - hashicorp/random
      - 3.7.1  # Version of the hashicorp/random Terraform provider
```

Two versions appear here because two things are versioned independently: `version` is the version of Pulumi's `terraform-provider` package, and the second parameter is the version of the Terraform provider it wraps. Pin both for fully reproducible builds.

### Using a provider binary on disk

For a custom or internal provider that isn't published to a registry, pass the path to its binary:

```bash
pulumi package add terraform-provider /path/to/my/terraform-provider-binary
```

## Walkthrough

This walkthrough adds the Honeycomb Terraform provider to a new Pulumi project. [Honeycomb](https://www.honeycomb.io/) is an observability platform whose provider is available to Pulumi through this feature.

### Step 1: Create a new Pulumi project

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" / >}}

{{% choosable language typescript %}}

```bash
pulumi new typescript
```

{{% /choosable %}}

{{% choosable language python %}}

```bash
pulumi new python
```

{{% /choosable %}}

{{% choosable language go %}}

```bash
pulumi new go
```

{{% /choosable %}}

{{% choosable language csharp %}}

```bash
pulumi new csharp
```

{{% /choosable %}}

{{% choosable language java %}}

```bash
pulumi new java
```

{{% /choosable %}}

{{% choosable language yaml %}}

```bash
pulumi new yaml
```

{{% /choosable %}}

{{% choosable language hcl %}}

Create a directory with a `Pulumi.yaml` that selects the HCL runtime:

```yaml
name: honeycomb-example
runtime: hcl
description: Using the Honeycomb Terraform provider with Pulumi
```

Pulumi HCL takes providers from a `required_providers` block rather than from `pulumi package add`, so skip step 2 and go straight to step 3.

{{% /choosable %}}

### Step 2: Add the Terraform provider

```bash
pulumi package add terraform-provider honeycombio/honeycombio
```

This downloads the provider and records it in your `Pulumi.yaml`. In every language except YAML, it also generates a typed SDK in your project's `sdks` directory, and in TypeScript and Python it links the SDK for you. Go, .NET, and Java need one more step, shown in step 3. Pulumi HCL skips this step.

### Step 3: Use the provider in your code

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" / >}}

{{% choosable language typescript %}}

```typescript
import * as pulumi from "@pulumi/pulumi";
import * as honeycombio from "@pulumi/honeycombio";

const marker = new honeycombio.Marker("deployment-marker", {
    message: "Deployed via Pulumi",
    dataset: "my-dataset"
});

export const markerId = marker.id;
```

{{% /choosable %}}

{{% choosable language python %}}

```python
import pulumi
import pulumi_honeycombio as honeycombio

marker = honeycombio.Marker(
    "deployment-marker",
    message="Deployed via Pulumi",
    dataset="my-dataset"
)

pulumi.export("marker_id", marker.id)
```

{{% /choosable %}}

{{% choosable language go %}}

```go
package main

import (
    "github.com/pulumi/pulumi-terraform-provider/sdks/go/honeycombio/honeycombio"
    "github.com/pulumi/pulumi/sdk/v3/go/pulumi"
)

func main() {
    pulumi.Run(func(ctx *pulumi.Context) error {
        marker, err := honeycombio.NewMarker(ctx, "deployment-marker", &honeycombio.MarkerArgs{
            Message: pulumi.String("Deployed via Pulumi"),
            Dataset: pulumi.String("my-dataset"),
        })
        if err != nil {
            return err
        }

        ctx.Export("markerId", marker.ID())
        return nil
    })
}
```

Before you deploy, run `go mod tidy`. `pulumi package add` adds a `replace` directive for the SDK to `go.mod`, but not the `require` entry your import needs:

```bash
go mod tidy
```

{{% /choosable %}}

{{% choosable language csharp %}}

```csharp
using System.Collections.Generic;
using Pulumi;
using Pulumi.Honeycombio;

return await Deployment.RunAsync(() =>
{
    var marker = new Marker("deployment-marker", new MarkerArgs
    {
        Message = "Deployed via Pulumi",
        Dataset = "my-dataset"
    });

    return new Dictionary<string, object?>
    {
        ["markerId"] = marker.Id
    };
});
```

Before you deploy, add the `DefaultItemExcludes` line that `pulumi package add` prints to a `<PropertyGroup>` in your `.csproj`, so the SDK's source files aren't compiled into your program:

```xml
<DefaultItemExcludes>$(DefaultItemExcludes);sdks/**/*.cs</DefaultItemExcludes>
```

{{% /choosable %}}

{{% choosable language java %}}

```java
package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.honeycombio.Marker;
import com.pulumi.honeycombio.MarkerArgs;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        var marker = new Marker("deployment-marker", MarkerArgs.builder()
            .message("Deployed via Pulumi")
            .dataset("my-dataset")
            .build());

        ctx.export("markerId", marker.id());
    }
}
```

Before you deploy, follow the steps `pulumi package add` prints to link the SDK: copy its sources into your project's `src` directory and add its dependencies to your `pom.xml`.

{{% /choosable %}}

{{% choosable language yaml %}}

```yaml
name: honeycomb-example
runtime: yaml
description: Using the Honeycomb Terraform provider with Pulumi
resources:
  marker:
    type: honeycombio:Marker
    properties:
      message: Deployed via Pulumi
      dataset: my-dataset
outputs:
  markerId: ${marker.id}
packages:
  honeycombio:
    source: terraform-provider
    version: 1.4.0
    parameters:
      - honeycombio/honeycombio
```

{{% /choosable %}}

{{% choosable language hcl %}}

Name the provider's source in a `required_providers` block, then run `pulumi install`:

```hcl
terraform {
  required_providers {
    honeycombio = {
      source = "honeycombio/honeycombio"
    }
  }
}

resource "honeycombio_marker" "deployment_marker" {
  message = "Deployed via Pulumi"
  dataset = "my-dataset"
}

output "marker_id" {
  value = honeycombio_marker.deployment_marker.id
}
```

{{% /choosable %}}

### Step 4: Deploy your infrastructure

```bash
pulumi up
```

## Configuring the provider

Terraform providers name their configuration fields in snake_case, such as `oauth_client_id`. Pulumi renders provider configuration keys in camelCase instead, so the same field becomes `oauthClientId`.

Provider configuration keys always use the camelCase form, no matter which language your program is written in:

```bash
pulumi config set tailscale:oauthClientId <value>
```

The same is true everywhere provider configuration is set, including [`pulumi config set`](/docs/iac/cli/commands/pulumi_config_set/), [Pulumi ESC](/docs/esc/), and the Automation API's `setConfig`.

{{% notes type="warning" %}}
A snake_case configuration key such as `tailscale:oauth_client_id` isn't recognized, and is silently ignored. Always use the camelCase form.
{{% /notes %}}

Resource inputs and outputs are a separate matter. They're written the way your language writes names, exactly as they are for any other Pulumi provider: `clientId` in TypeScript, Go, .NET, and Java, and `client_id` in Python. See [Inputs & outputs](/docs/iac/concepts/inputs-outputs/) for more.

To look up a name, read the provider's own documentation in the [OpenTofu](https://search.opentofu.org) or [Terraform](https://registry.terraform.io) registry. Its fields are listed in snake_case, and the Pulumi configuration key is the camelCase form of the same name. To see a provider's exact configuration keys, run [`pulumi package get-schema`](/docs/iac/cli/commands/pulumi_package_get-schema/) and inspect `config.variables`.

## Working with your team

Commit your `Pulumi.yaml` to source control. It records the provider and its version, which is all a teammate or a CI job needs to reproduce your setup. In Pulumi HCL, the provider is named in your `.tf` files instead, so commit those along with the `sdks/<provider>/hcl.sdk.json` descriptor that `pulumi install` writes for each provider.

When someone clones the repository, they run [`pulumi install`](/docs/iac/cli/commands/pulumi_install/):

```bash
pulumi install
```

This installs whatever is missing: the Terraform provider binary, and the generated SDK if the SDK directory isn't checked in. Provider binaries are cached in a shared location outside your project directory, so each one is downloaded only once per machine.

Whether to check the generated SDK directory into source control is a tradeoff. See [Local SDKs](/docs/iac/guides/building-extending/packages/local-sdks/) for that decision, along with guidance on upgrading a provider and on team workflow.

To share a provider across many projects or teams, you can instead generate its SDK once and publish it to your language's package registry, so other projects install it with their package manager and skip `pulumi package add`. See [Pre-publishing SDKs](/docs/iac/guides/building-extending/packages/pre-publishing-sdks/).

## Providers in the Pulumi Registry

Many of the more popular providers Pulumi makes available this way are also listed in the [Pulumi Registry](/registry/), so you can search for them, read their documentation, and get installation instructions in the same place you'd look for any other Pulumi provider. When you search the Registry, these providers carry a badge identifying them as Any Terraform Provider packages. The [Honeycomb provider](/registry/packages/honeycombio/) is one example.

If the provider you need isn't in the Pulumi Registry, search the [OpenTofu registry](https://search.opentofu.org) and add it with [`pulumi package add`](#adding-a-terraform-provider).

## Best practices

1. **Use a Pulumi provider when one exists**: A provider published in the Pulumi Registry is maintained, documented, and versioned for Pulumi, so prefer it over adding the Terraform provider directly.
1. **Pin provider versions**: Specify a version when you add a provider so that every teammate and CI job gets the same provider. In Pulumi HCL, set `version` in the provider's `required_providers` entry.
1. **Document provider usage**: Record which Terraform providers your team uses and why, so they can be revisited when a Pulumi provider becomes available.
1. **Watch for upstream changes**: Track the provider's releases for breaking changes before you upgrade.

## Learn more

- [Pulumi Registry: Terraform Provider](/registry/packages/terraform-provider/) - Installation and configuration guide
- [Resource providers](/docs/iac/concepts/providers/) - How providers work in Pulumi
- [Pulumi packages](/docs/iac/concepts/packages/) - Pulumi's package system
- [Local SDKs](/docs/iac/guides/building-extending/packages/local-sdks/) - Working with locally generated SDKs
- [Terraform & OpenTofu integration](/docs/integrations/terraform/) - Every way Pulumi works with Terraform and OpenTofu
- [`pulumi package add`](/docs/iac/cli/commands/pulumi_package_add/) - Command reference
- [`pulumi install`](/docs/iac/cli/commands/pulumi_install/) - Command reference
