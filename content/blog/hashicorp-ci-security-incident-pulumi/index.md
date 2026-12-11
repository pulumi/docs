---
title: "What the HashiCorp CI incident means for Pulumi users"
date: 2026-12-07
updated: 2026-12-10
draft: false
meta_desc: "HashiCorp's HCSEC-2026-64 doesn't affect Pulumi providers. If you use Any Terraform Provider or Pulumi HCL, pin to known-good versions."
feature_image: feature.png
authors:
    - christian-nunciato
tags:
    - security
    - terraform
    - hcl
category: product
schema_type: auto

social:
    twitter: |
        On Dec 7, HashiCorp published a security bulletin (HCSEC-2026-64) about malicious activity in its CI systems. Pulumi-maintained providers aren't affected.

        Using Any Terraform Provider or Pulumi HCL? Pin to versions published before Dec 5. Details:
    linkedin: |
        On December 7, HashiCorp published a security bulletin (HCSEC-2026-64) about malicious activity it detected in its CI systems on December 5.

        Here's what it means for Pulumi users:

        - If you use official Pulumi providers like aws, azure, gcp, and cloudflare, you're not affected, so there's nothing you need to do.
        - If you use Any Terraform Provider or Pulumi HCL, pin your Terraform providers to versions published before December 5, and hold off on automated upgrades until HashiCorp gives the all-clear.

        Read the full post for details and guidance, including examples of how to pin:
    bluesky: |
        On Dec 7, HashiCorp published a security bulletin (HCSEC-2026-64) about malicious activity in its CI systems. Pulumi-maintained providers aren't affected.

        Using Any Terraform Provider or Pulumi HCL? Pin to versions published before Dec 5. Details and guidance:
---

On December 7, HashiCorp published [security bulletin HCSEC-2026-64](https://discuss.hashicorp.com/t/hcsec-2026-64-security-update-regarding-hashicorp-ci-systems/78844) about malicious activity it detected in its CI systems on December 5. The ongoing investigation covers credentials used to build, sign, and publish HashiCorp software, including several widely used Terraform providers. HashiCorp states it hasn't yet found evidence of a compromised release, but as a precaution, it's recommending that all Terraform users pin their Terraform provider versions and hold off on automated upgrades while it rotates credentials.

<!--more-->

Since many people use Pulumi alongside Terraform or have recently migrated from it, we wanted to share a quick rundown of how this news may or may not affect Pulumi users.

## Summary

- If you use official Pulumi providers like [`aws`](/registry/packages/aws/) and [`gcp`](/registry/packages/gcp/), including those bridged from Terraform providers, you're unaffected, so there's nothing you need to do.
- If you use the [Any Terraform Provider](/docs/iac/concepts/providers/any-terraform-provider/) to wrap a Terraform provider published by HashiCorp, you're advised to follow HashiCorp's guidance and [pin that provider's version](/docs/iac/concepts/providers/any-terraform-provider/#specifying-a-version). Terraform providers published by others aren't affected by this incident.
- If you use [Pulumi HCL](/docs/iac/languages-sdks/hcl/) with providers published by HashiCorp, you should follow the same guidance and [pin those providers](/docs/iac/languages-sdks/hcl/hcl-language-reference/#required-providers) to their exact versions.

Otherwise, you're unaffected. Read on for details.

## Bridged Terraform providers are unaffected

Pulumi's [_bridged_ Terraform providers](/docs/iac/concepts/providers/#types-of-providers) — i.e., those built on the upstream Terraform provider's source code, like `aws`, `gcp`, and `cloudflare` — are compiled and published by us, through our own release pipelines, without the use of HashiCorp release workflows, binaries, or signing keys. These providers are unaffected, so users of these providers need not take any action. As an added precaution, we're also holding off on pulling in any new upstream changes for these providers until HashiCorp issues an update on this incident.

To check whether a provider is bridged from Terraform, view it in the Pulumi Registry. Bridged providers (e.g., [here for `aws`](/registry/packages/aws/api-docs/s3/bucket/#package-details)) contain a note that identifies and links to the Terraform provider they're based on:

> **Note**: This Pulumi package is based on the [`aws` Terraform Provider](https://github.com/hashicorp/terraform-provider-aws).

Users of the Pulumi ESC [Vault secrets provider](/docs/esc/providers/secrets/vault-secrets/) are also unaffected.

## If you use the Any Terraform Provider package

To support the many Terraform providers that don't yet have bridged Pulumi providers of their own, Pulumi can also wrap Terraform providers using the [Any Terraform Provider](/docs/iac/concepts/providers/any-terraform-provider/) package.

A package built this way has two parts: the `terraform-provider` package itself, which Pulumi builds and publishes, and the Terraform provider binary it downloads and runs (from the OpenTofu registry by default).
The `terraform-provider` package is unaffected.
Whether you need to act depends on who publishes the Terraform provider you're wrapping:

- **Providers published by HashiCorp**, those with a `hashicorp/` source like `hashicorp/dns`, are potentially exposed to this incident. Pulumi validates the SHA checksum and GPG signature of every provider it downloads, but HashiCorp's investigation includes the credentials it uses to sign its releases, so pin these providers to a version published before December 5, 2026.
- **Providers published by anyone else** aren't signed with HashiCorp's credentials, so this incident doesn't affect them. Pinning their versions is still good practice: without a pinned version, `pulumi package add` and `pulumi install` fetch the latest release.

To pin a provider, use the `packages` section of `Pulumi.yaml` to set the Terraform provider's version to an exact version:

```yaml
packages:
  dns:
    source: terraform-provider
    version: 1.5.1
    parameters:
      - hashicorp/dns
      - 3.6.2
```

You can also pass the target version when you add the provider with `pulumi package add`:

```bash
pulumi package add terraform-provider hashicorp/dns 3.6.2
```

See the [Any Terraform Provider](/docs/iac/concepts/providers/any-terraform-provider/) documentation for details.

## If you use Pulumi HCL with HashiCorp providers

In a [Pulumi HCL](/docs/iac/languages-sdks/hcl/) program, providers with HashiCorp sources, like `hashicorp/aws`, resolve to the upstream Terraform provider and are bridged when you run [`pulumi install`](/docs/iac/cli/commands/pulumi_install/), so the same guidance applies here as well. We recommend using an exact version in the [`required_providers`](/docs/iac/languages-sdks/hcl/hcl-language-reference/#required-providers) block rather than a range like `>= 6.0` or `~> 6.0` — for example:

```hcl
terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "6.75.0"
    }
  }
}
```

HCL programs that use first-class Pulumi providers — i.e., those prefixed with `pulumi/*` — are unaffected.

## Steps we're taking to help

As mentioned, we're holding off on pulling upstream Terraform provider changes into our bridged providers until HashiCorp issues further guidance, and we've [pinned the version of Terraform](https://github.com/pulumi/pulumi-terraform-bridge/pull/3743) that our bridge tooling uses as well. We'll update this post as HashiCorp's investigation continues.

If you have questions, please reach out in the [Pulumi Community Slack](https://slack.pulumi.com/) or contact [Pulumi Support](https://support.pulumi.com/).

## Resources

- [HCSEC-2026-64: Security update regarding HashiCorp CI systems](https://discuss.hashicorp.com/t/hcsec-2026-64-security-update-regarding-hashicorp-ci-systems/78844)
- [Any Terraform Provider](/docs/iac/concepts/providers/any-terraform-provider/), and [how to specify a version](/docs/iac/concepts/providers/any-terraform-provider/#specifying-a-version)
- [Pulumi HCL](/docs/iac/languages-sdks/hcl/), and the [`required_providers` reference](/docs/iac/languages-sdks/hcl/hcl-language-reference/#required-providers)
- CLI reference: [`pulumi package add`](/docs/iac/cli/commands/pulumi_package_add/) and [`pulumi install`](/docs/iac/cli/commands/pulumi_install/)
- [Pulumi Registry](/registry/)
