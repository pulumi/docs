---
title_tag: "Pulumi vs. Terraform"
authors: ["joe-duffy"]
meta_desc: "Pulumi runs on Python, TypeScript, Go, .NET, and Java instead of Terraform's HCL. Compare state management and migration paths for Terraform alternatives."
title: Terraform
h1: Pulumi vs. Terraform
faq_schema: true
include_floqer: true
menu:
    iac:
        name: Terraform
        parent: iac-comparisons
        weight: 10
        identifier: iac-comparisons-terraform
aliases:
- /docs/reference/vs/terraform/
- /docs/intro/vs/terraform/
- /docs/concepts/vs/terraform/
- /docs/iac/concepts/vs/terraform/
- /docs/iac/comparisons/terraform/terminology/
- /docs/intro/vs/terraform/terminology/
- /docs/concepts/vs/terraform/terminology/
- /docs/iac/concepts/vs/terraform/terminology/
---

Pulumi and Terraform are both infrastructure as code tools for provisioning and managing cloud resources declaratively. The core difference is how much choice you get: Pulumi runs programs written in general-purpose languages ({{< pulumi-languages "general-purpose" >}}), as well as YAML and [HCL](/docs/iac/languages-sdks/hcl/), while [HashiCorp Terraform](https://developer.hashicorp.com/terraform) uses [HCL](https://developer.hashicorp.com/terraform/language) exclusively. A general-purpose language is the recommended path, because it brings the testing frameworks, package managers, IDE tooling, and AI coding agents that already understand your code. If you're coming from HCL and haven't written much general-purpose code, [Language Essentials](/docs/iac/guides/basics/language-essentials/) covers the small set of constructs you need. HCL is also a supported language inside Pulumi, so an existing HCL codebase is not a reason to rule Pulumi out.

This page covers what each tool is, a feature-by-feature comparison, real-world results from teams that have adopted Pulumi, the most important differences in detail, the available paths for adopting Pulumi alongside or instead of Terraform, and a [mapping of Terraform terms and commands to their Pulumi equivalents](#terraform-terms-and-command-equivalents). For example, a Terraform workspace corresponds to a Pulumi [stack](/docs/iac/concepts/stacks/), an isolated, independently configurable instance of a Pulumi program. If you're also weighing AWS CDK, see [Pulumi vs. AWS CDK](/docs/iac/comparisons/aws-cdk/).

{{< link-cards >}}
{{< link-card title="Get started with Pulumi" href="/up/" icon="rocket-launch" wide="true" >}}Install the Pulumi CLI and deploy a first project in the language and cloud you choose. HCL is one of the language options.{{< /link-card >}}
{{< /link-cards >}}

## What is Pulumi?

{{< what-is-pulumi >}}

## What is Terraform?

Terraform is an infrastructure as code tool created by HashiCorp (acquired by IBM in February 2025). Programs are written in [HashiCorp Configuration Language (HCL)](https://developer.hashicorp.com/terraform/language), a domain-specific language. Terraform supports many cloud and SaaS providers through its [provider ecosystem](https://registry.terraform.io/browse/providers). The Terraform CLI is distributed under the [Business Source License 1.1](https://github.com/hashicorp/terraform/blob/main/LICENSE), and HashiCorp also offers [HCP Terraform](https://developer.hashicorp.com/terraform/cloud-docs) (formerly Terraform Cloud) and Terraform Enterprise as commercial products for managed state, remote runs, policy, and team workflows. For how Terraform's own Kubernetes provider holds up in practice, see our [practical guide to Terraform and Kubernetes](/blog/terraform-kubernetes/).

## Detailed comparison

| Feature | Pulumi | Terraform |
| --- | --- | --- |
| Language support | {{< pulumi-languages links="true" >}}. General-purpose languages bring familiar syntax for loops, conditionals, and abstractions, plus their own test frameworks, package managers, and IDE tooling; choosing HCL inside Pulumi keeps your existing `.tf` syntax and gains Pulumi's engine, state, secrets, and policy, but gives up those language-native ecosystems | HashiCorp Configuration Language (HCL), a configuration-focused DSL with its own syntax for control flow and dynamic blocks |
| Cloud and service support | [Pulumi Registry](/registry/) of bridged, native, and parameterized provider packages, plus dynamic providers defined inline in a program (see [types of providers](/docs/iac/concepts/providers/#types-of-providers)); schema-generated native providers include [Kubernetes](/registry/packages/kubernetes/), [Azure Native](/registry/packages/azure-native/), and [AWS Cloud Control](/registry/packages/aws-native/); [any Terraform provider](/docs/iac/concepts/providers/any-terraform-provider/) can be adapted into a Pulumi provider | HashiCorp- and community-maintained providers in the [Terraform Registry](https://registry.terraform.io/) |
| Transpiled to another format? | No — programs run directly in their host language | No — HCL is interpreted directly by the Terraform CLI |
| State management | [Managed by Pulumi Cloud by default](/docs/iac/concepts/state-and-backends/); DIY backends include S3, Azure Blob Storage, Google Cloud Storage, local files, and others; Pulumi Cloud can also act as the [state backend for Terraform and OpenTofu](/docs/integrations/terraform/state-backend/) | Local files by default; remote backends include S3, Azure Blob Storage, Google Cloud Storage, Consul, and HCP Terraform's [managed state](https://developer.hashicorp.com/terraform/cloud-docs/workspaces/state) |
| Secrets management | [Encrypted in transit and at rest](/docs/iac/concepts/secrets/) by default in the state file, with per-stack encryption keys; pluggable KMS providers (AWS KMS, Azure Key Vault, Google Cloud KMS, HashiCorp Vault) | [Sensitive values](https://developer.hashicorp.com/terraform/language/values/variables#sensitive-input-variables) are not encrypted in the state file; HCP Terraform encrypts state at rest, and Vault integration is a separate product |
| Testing | [Unit tests](/docs/iac/guides/testing/unit/) in the language's own test frameworks (such as Jest, pytest, or Go's `testing` package) with mocked resource calls, plus [integration tests](/docs/iac/guides/testing/integration/) against deployed stacks | [`terraform test`](https://developer.hashicorp.com/terraform/language/tests) runs HCL test files (`.tftest.hcl`) against `plan` or `apply` results, with optional mock providers; Terratest, a third-party Go library, is common for integration tests |
| Execution model | Local CLI, programmatic via [Automation API](/docs/iac/concepts/automation-api/), or remote runs in [Pulumi Cloud Deployments](/docs/deployments/) | Local CLI or remote runs in HCP Terraform / Terraform Enterprise |
| Rollback on failed operation | Failed updates leave the stack in a partially updated state; later `pulumi up` runs reconcile toward the desired state, and you can roll forward by reverting program code | Failed applies leave the workspace in a partially applied state; later `terraform apply` runs reconcile toward the desired state, and you can roll forward by reverting program code |
| Programmatic API for tools and platforms | [Automation API](/docs/iac/concepts/automation-api/) — a programmatic SDK for building custom CLIs, internal developer platforms, and services that stand up ephemeral environments without shelling out to the Pulumi CLI | No embeddable engine SDK; HashiCorp's [`terraform-exec`](https://github.com/hashicorp/terraform-exec) Go library drives Terraform programmatically by wrapping the CLI |
| Modularity and reuse | [Component Resources](/docs/iac/concepts/components/) authored in any supported language; [Pulumi Packages](/docs/iac/concepts/packages/) let a component written in one language be consumed from any Pulumi language; language-native package managers (npm, PyPI, NuGet, Maven, Go modules); the [Pulumi Registry](/registry/) for publicly available packages; plus existing [Terraform modules](/docs/integrations/terraform/modules/) consumed directly and [hosted in Pulumi Cloud's registry](/docs/integrations/terraform/module-registry/) | [Terraform modules](https://developer.hashicorp.com/terraform/language/modules) (HCL) and the [Terraform Registry](https://registry.terraform.io/) for public modules |
| Import existing resources | [`pulumi import`](/docs/iac/guides/migration/import/), which generates code in your language, and the [`import` resource option](/docs/iac/concepts/resources/options/import/), which adopts resources declared in code you write | [`terraform import`](https://developer.hashicorp.com/terraform/cli/commands/import) and [`import` blocks](https://developer.hashicorp.com/terraform/language/import); HCL must be hand-authored, though `terraform plan -generate-config-out` can emit a draft |
| Policy as code | [Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/) — open source, with rules written in Python, TypeScript, or Open Policy Agent Rego; Pulumi Cloud paid editions add centralized policy management, and the Enterprise edition adds [Pulumi-maintained policy packs](/docs/discovery-governance/guides/pre-built-policy-packs/) for compliance frameworks like CIS, HITRUST, NIST, and PCI DSS | [Sentinel](https://developer.hashicorp.com/sentinel) (proprietary, HCP Terraform / Enterprise only) and Open Policy Agent |
| Open source | Yes — [Apache License 2.0](https://github.com/pulumi/pulumi/blob/master/LICENSE) | No — [Business Source License 1.1](https://github.com/hashicorp/terraform/blob/main/LICENSE) |
| Commercial option | [Pulumi Cloud](/docs/iac/guides/basics/pulumi-cloud-vs-oss/) | HCP Terraform / Terraform Enterprise |

## Real-world results

These figures come from Pulumi's own published customer case studies, not independent third-party benchmarks. Terraform has a comparably large base of production users, and its longer incumbency in the IaC market means a larger catalog of community modules and provider maturity exists today than for any single alternative, Pulumi included.

* **[Starburst](/customers/starburst/)** replaced Terraform with Pulumi for its multi-region Kubernetes deployments and cut deployment time from two weeks to about three hours — a 112x improvement — by replacing hand-maintained HCL glue scripts with [Automation API](/docs/iac/concepts/automation-api/)-driven orchestration written in Java.
* **[Wiz](/customers/wiz/)** uses Pulumi's Automation API to manage over one million cloud resources across thousands of Kubernetes clusters worldwide, handling hundreds of thousands of infrastructure updates daily.
* **[BMW](/customers/bmw/)**'s Software Factory manages 20,000+ cloud resources with Python-based infrastructure code integrated into its existing CI/CD workflows.

## Key differences

### Language support and the authoring experience

Terraform configurations are written in HCL, a domain-specific language designed for configuration. HCL is compact and declarative, and it constrains abstraction by design: there are no classes, limited runtime logic, and reuse comes through the module system. Pulumi supports HCL as one of its languages, so the same `.tf` syntax can run on Pulumi's engine — but a general-purpose language is Pulumi's recommended path, where authors get loops, conditionals, classes, package management, IDE features (autocomplete, type checking, refactoring, go-to-definition), and the testing frameworks that already exist in those ecosystems. That matters for AI coding agents too: they have seen far more Python, TypeScript, and Go than HCL, so they tend to generate, refactor, and test general-purpose code more confidently. Pulumi also supports [YAML](/docs/iac/languages-sdks/yaml/) for users who prefer a markup format, and [HCL](/docs/iac/languages-sdks/hcl/) for teams that want to keep HCL while moving onto Pulumi's engine and platform.

### Testing

Pulumi programs are ordinary code, so they're tested with the frameworks already used for application code in that language, such as Jest, pytest, Go's `testing` package, or xUnit. [Unit tests](/docs/iac/guides/testing/unit/) mock the Pulumi engine's resource calls, so they run in memory without cloud credentials, and [integration tests](/docs/iac/guides/testing/integration/) deploy real stacks and assert on the results. Terraform's built-in framework, [`terraform test`](https://developer.hashicorp.com/terraform/language/tests), runs test files written in HCL (`.tftest.hcl`) that execute `plan` or `apply` and check assertions against the results; tests can use [mock providers](https://developer.hashicorp.com/terraform/language/tests/mocking) to run without real infrastructure. Terratest, a third-party Go library, is also widely used for integration testing Terraform configurations.

### Provider and cloud coverage

Both tools have large provider ecosystems. Pulumi can use any provider published in the [Pulumi Registry](/registry/), and it can adapt any existing Terraform provider into a Pulumi provider. See [types of providers](/docs/iac/concepts/providers/#types-of-providers) for the difference between bridged, native, parameterized, and dynamic providers. Pulumi also maintains [native providers](/blog/pulumiup-native-providers/) for [Kubernetes](/registry/packages/kubernetes/), [Azure Native](/registry/packages/azure-native/), and [AWS Cloud Control](/registry/packages/aws-native/) that are generated directly from each platform's API schema, so new resources and API versions land without waiting for a hand-authored provider release.

### Execution and orchestration

Both tools provide a CLI and a managed remote-run service: Pulumi Cloud Deployments for Pulumi, and HCP Terraform for Terraform. Pulumi can also be driven from inside another program through the [Automation API](#automation-api).

### State management and Terraform state

Pulumi Cloud manages state by default — encrypted in transit and at rest, versioned checkpoints, automatic state locking, and role-based access control — and DIY backends (Amazon S3, Azure Blob Storage, Google Cloud Storage, local files) are supported for teams that want to own the storage.

Pulumi Cloud can also serve as the [state backend for Terraform and OpenTofu](/docs/integrations/terraform/state-backend/). It implements Terraform's remote backend API, so a team points the Terraform CLI at Pulumi Cloud with a standard `backend "remote"` block and keeps its existing HCL and day-to-day workflow unchanged. In return they get encrypted state, update history, automatic state locking, RBAC, audit policies, and a unified view of Terraform-managed resources alongside Pulumi-managed ones in [Resource Search](/docs/discovery-governance/guides/search-resources/). Root module outputs surface as Pulumi [stack outputs](/docs/iac/concepts/stacks/#stackreferences), so other stacks can consume them without extra credentials. This makes Pulumi Cloud a governance and visibility plane you can adopt on its own merits, not only a stepping stone to converting code.

### Secrets handling

Pulumi treats secrets as a first-class primitive. Values marked as secrets are encrypted in transit and at rest in the state file, values derived from secrets are automatically marked as secrets too, and each stack has its own encryption key. The default encryption provider can be replaced with [AWS KMS, Azure Key Vault, Google Cloud KMS, or HashiCorp Vault](/docs/iac/concepts/secrets/secrets-providers/#available-secrets-providers). Terraform does not encrypt sensitive values in its state file; the recommended approach is to integrate with HashiCorp Vault, which is a separate product. HCP Terraform encrypts state at rest, but values inside that state are still readable to anyone with access to the workspace.

### Policy as code

[Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/) is open source and free. Policies can be written in Python, TypeScript, or Open Policy Agent Rego, and Pulumi Cloud adds centralized management, policy groups, and enforcement across stacks. The Pulumi Cloud Enterprise edition also includes [Pulumi-maintained policy packs](/docs/discovery-governance/guides/pre-built-policy-packs/) for common compliance frameworks (CIS, HITRUST, NIST, and PCI DSS) so teams don't have to author and maintain those rules themselves. Terraform's first-party policy framework, [Sentinel](https://developer.hashicorp.com/sentinel), is proprietary and only available in HCP Terraform and Terraform Enterprise. HCP Terraform and Terraform Enterprise also support Open Policy Agent policies natively, and open source Terraform can use OPA through external tooling.

### Modularity and reuse

Pulumi's [Component Resources](/docs/iac/concepts/components/) are runtime objects with explicit parent/child relationships, so a component and the resources inside it form a coherent unit in plan output, deletion, and state. Components can be authored in one language and consumed from any other supported language by publishing them as a [Pulumi Package](/docs/iac/concepts/packages/). Terraform modules are static HCL units that organize source code, with module instances appearing flat in state.

### Automation API

The [Automation API](/docs/iac/concepts/automation-api/) is a programmatic SDK that lets a host application drive `up`, `preview`, and `destroy` without shelling out to the CLI. Practical uses include shipping a CLI that wraps Pulumi, embedding stack creation in a SaaS product, building an internal developer platform that provisions environments per team or per branch, generating ephemeral preview environments from CI, and orchestrating cross-cloud deployments where each step runs as part of a larger workflow. Terraform is invoked through its CLI (or HCP Terraform's remote runs) and does not provide an equivalent embeddable SDK.

## When to choose Pulumi vs. Terraform

**Choose Pulumi when** you:

1. Want the freedom to use any language for managing your infrastructure, from general-purpose languages like TypeScript, Python, Go, C#, and Java (along with their testing frameworks, package managers, IDE tooling, and ecosystems) to config languages like YAML and HCL.
1. Need an embeddable SDK ([Automation API](/docs/iac/concepts/automation-api/)) to drive deployments from a host application (internal developer platforms, SaaS products, or ephemeral preview environments per pull request).
1. Want built-in secrets encryption, pluggable KMS providers, and per-stack encryption keys without bolting on a separate service.
1. Need open source policy as code ([Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/) under Apache 2.0, with rules in Python, TypeScript, or Open Policy Agent Rego) rather than a proprietary framework gated behind a commercial tier.
1. Prefer an Apache 2.0-licensed core ([Pulumi CLI and SDKs](https://github.com/pulumi/pulumi/blob/master/LICENSE)) over Terraform's [Business Source License 1.1](https://github.com/hashicorp/terraform/blob/main/LICENSE).
1. Want a managed state and governance plane — encrypted state, update history, locking, RBAC, audit policies, and resource search — even for infrastructure you keep running with the Terraform or OpenTofu CLI, using [Pulumi Cloud as a Terraform state backend](/docs/integrations/terraform/state-backend/).

**Choose Terraform when** you:

1. Want HashiCorp's ecosystem end to end — the Terraform Registry, HCP Terraform's managed service, and the tooling and team practices built around them. (An existing HCL codebase by itself is not a reason to rule out Pulumi: Pulumi [runs HCL](/docs/iac/languages-sdks/hcl/), consumes Terraform providers and modules, and can [host Terraform state](/docs/integrations/terraform/state-backend/).)
1. Depend on HCP Terraform–specific features such as [Sentinel](https://developer.hashicorp.com/sentinel) policies, run tasks, or no-code provisioning that are tightly coupled to HashiCorp's managed service.
1. Want to standardize on a single tool when your scope is limited to providers that already exist in the Terraform Registry and you don't need an embeddable SDK or cross-language module sharing.

The two can also coexist; see [Adoption](#adoption-coexistence-conversion-and-import).

## Adoption: coexistence, conversion, and import

You can adopt Pulumi alongside or in place of Terraform through several common paths, and you can combine them:

1. **Use Terraform alongside Pulumi.** Pulumi programs can [reference an existing Terraform state file](/docs/iac/guides/migration/migrating-to-pulumi/from-terraform/#referencing-terraform-state) (local or remote) and read outputs from it, which lets you keep some infrastructure in Terraform while you incrementally adopt Pulumi for new work.
1. **Use Pulumi Cloud as a Terraform state backend.** [Pulumi Cloud can operate as a Terraform backend](/docs/integrations/terraform/state-backend/) for teams that want encrypted state, update history, state locking, RBAC, and audit policies while continuing to run Terraform or OpenTofu day-to-day. Stacks created through the CLI also [run their plans and applies on Pulumi Cloud](/docs/integrations/terraform/remote-execution/) by default, with VCS-triggered applies pausing for manual approval and preventative policies evaluated against the plan.
1. **Keep maintaining your existing HCL.** Pulumi's [HCL support](/docs/iac/languages-sdks/hcl/) takes your current `.tf` files as-is with `runtime: hcl`, so an existing HCL codebase moves onto Pulumi's engine and platform without a rewrite. You can keep writing HCL, or convert later if your team wants another language.
1. **Use existing Terraform providers from Pulumi.** The [Terraform bridge](/docs/iac/concepts/providers/any-terraform-provider/) lets Pulumi adapt any Terraform provider, so you can manage resources from a Terraform-only ecosystem in a Pulumi program. Many providers in the Pulumi Registry are built this way.
1. **Consume Terraform modules from Pulumi.** Pulumi can [use existing Terraform modules directly](/docs/integrations/terraform/modules/) from a Pulumi program, so investments in module ecosystems (community modules, internal modules) carry forward. Pulumi Cloud's registry can also [host your private Terraform modules](/docs/integrations/terraform/module-registry/) through a publish API that is wire-compatible with HCP Terraform's, so existing publish pipelines migrate by repointing the host.
1. **Convert HCL to another Pulumi language.** [`pulumi convert --from terraform`](/docs/iac/guides/migration/migrating-to-pulumi/from-terraform/#converting-terraform-hcl-to-pulumi) translates Terraform HCL into a Pulumi program in TypeScript, Python, Go, C#, Java, or YAML, preserving names, modules, and structure where possible.
1. **Import existing resources.** [`pulumi import`](/docs/iac/guides/migration/import/) brings already-provisioned cloud resources under Pulumi management and generates the corresponding code in your chosen language. The [`import` resource option](/docs/iac/concepts/resources/options/import/) also brings existing resources under management, but adopts resources declared in code you write rather than generating it.

For a complete walkthrough including bulk conversion and state migration, see [Migrating from Terraform to Pulumi](/docs/iac/guides/migration/migrating-to-pulumi/from-terraform/).

## Frequently asked questions

### Does Pulumi use Terraform?

No. Pulumi has its own deployment engine, which plans and runs every update, and Pulumi manages its own state.
Some Pulumi providers are bridged: they wrap an existing Terraform provider to reuse its resource schemas and the code that creates, reads, updates, and deletes resources.
Native providers, such as [Azure Native](/registry/packages/azure-native/) and [Kubernetes](/registry/packages/kubernetes/), are generated from the cloud provider's own API schema and don't use Terraform code at all.
See [types of providers](/docs/iac/concepts/providers/#types-of-providers) for details.

### Can Pulumi use existing Terraform providers?

Yes. The [any-Terraform-provider](/docs/iac/concepts/providers/any-terraform-provider/) feature lets Pulumi adapt any provider published in the Terraform Registry into a Pulumi provider, so resources from a Terraform-only ecosystem can be managed from a Pulumi program. Many providers in the [Pulumi Registry](/registry/) are built this way — see [types of providers](/docs/iac/concepts/providers/#types-of-providers) for the differences between bridged, native, parameterized, and dynamic providers.

### Can Pulumi consume existing Terraform modules?

Yes. Pulumi can [use existing Terraform modules directly](/docs/integrations/terraform/modules/) from a Pulumi program, so investments in community and internal HCL modules carry forward as you adopt Pulumi. Pulumi Cloud can also [host your private Terraform modules](/docs/integrations/terraform/module-registry/) through an HCP-compatible publish API.

### How do I migrate from Terraform to Pulumi?

You have four options that can be combined: run your existing `.tf` files as-is in [HCL](/docs/iac/languages-sdks/hcl/) on Pulumi, convert HCL to another language with [`pulumi convert --from terraform`](/docs/iac/guides/migration/migrating-to-pulumi/from-terraform/#converting-terraform-hcl-to-pulumi), bring already-provisioned resources under Pulumi management with [`pulumi import`](/docs/iac/guides/migration/import/) (including `pulumi import --from hcl` to bulk-import from a Terraform state file), or run both tools side by side and reference [existing Terraform state](/docs/iac/guides/migration/migrating-to-pulumi/from-terraform/#referencing-terraform-state) from Pulumi until you're ready to cut over. See the [migration guide](/docs/iac/guides/migration/migrating-to-pulumi/from-terraform/) for a full walkthrough.

### Is Pulumi free and open source like Terraform used to be?

The Pulumi CLI and SDKs are open source under [Apache 2.0](https://github.com/pulumi/pulumi/blob/master/LICENSE) and free to use. [Pulumi Cloud](/docs/iac/guides/basics/pulumi-cloud-vs-oss/) includes managed state in its Free edition. Paid editions add multi-user collaboration, RBAC, audit logs, and policy management. Note that Terraform is no longer open source: since version 1.6 it has been distributed under the [Business Source License 1.1](https://github.com/hashicorp/terraform/blob/main/LICENSE). [OpenTofu](/docs/iac/comparisons/opentofu/) is the MPL-2.0 open source fork maintained by the Linux Foundation.

### Does Pulumi support remote state and state locking like Terraform?

Yes. By default, [Pulumi Cloud manages state](/docs/iac/concepts/state-and-backends/) with state locking, history, and access control. DIY backends include Amazon S3, Azure Blob Storage, Google Cloud Storage, and local files, and state locking is enabled by default on all DIY backends.

### Can I keep using Terraform but store state in Pulumi Cloud?

Yes. [Pulumi Cloud as a Terraform state backend](/docs/integrations/terraform/state-backend/) stores Terraform state with encryption, update history, state locking, RBAC, and audit policies for teams that want a managed state experience while continuing to run Terraform or OpenTofu day-to-day. Stacks created through the CLI also [run plans and applies on Pulumi Cloud](/docs/integrations/terraform/remote-execution/) by default, with VCS-triggered applies pausing for manual approval.

### Can I write Pulumi programs in HCL?

Yes. [HCL](/docs/iac/languages-sdks/hcl/) is a supported language: a project with `runtime: hcl` in its `Pulumi.yaml` and ordinary `.tf` files runs on Pulumi's engine, which handles state, secrets, and deployments. Pulumi aims to run valid Terraform configurations without changes, with a [short list of documented exceptions](/docs/iac/languages-sdks/hcl/#terraform-compatibility): `backend` and `required_version` in the `terraform` block are accepted but ignored because Pulumi manages state itself, and a `cloud` block is an error, so remove it before running an HCP Terraform configuration on Pulumi. Teams that want language-native testing, package management, and stronger AI-agent support should still prefer a general-purpose language: {{< pulumi-languages "general-purpose" >}}.

### How does Pulumi handle drift detection?

[`pulumi refresh`](/docs/iac/cli/commands/pulumi_refresh/) compares the state file to the actual state in the cloud and reports differences, and `pulumi preview --diff` shows what would change on the next update. Pulumi Cloud commercial plans add [scheduled drift detection and remediation](/docs/deployments/concepts/drift/) that runs on a configurable cadence and can auto-remediate.

## Terraform terms and command equivalents

If you're already familiar with Terraform, many concepts and CLI commands have direct Pulumi equivalents.

### Terminology

| Terraform | Pulumi |
| --------- | ------ |
| Workspace | [Stack](/docs/iac/concepts/stacks/) |
| Variables | [Stack Config](/docs/iac/concepts/config/) |
| Directory | [Project](/docs/iac/concepts/projects/) |
| Module | [Component](/docs/iac/concepts/components/) |
| Resource | [Resource](/docs/iac/concepts/resources/) |
| Interpolation | [Interpolation](/docs/iac/concepts/inputs-outputs/all/#using-string-interpolation) |
| Run | [Up](/docs/iac/cli/commands/pulumi_up/) |
| Output Values | [Outputs](/docs/iac/concepts/inputs-outputs/) |
| State | [State](/docs/iac/concepts/state-and-backends/) |
| State Version | [Update Events](/docs/reference/cloud-rest-api/) |
| Backend | [Backend](/docs/iac/concepts/state-and-backends/) |
| Deposed | [Pending Operations](/docs/iac/operations/troubleshooting/interrupted-updates/) |

### Commands

| Terraform | Pulumi |
| --------- | ------ |
| `init` | `pulumi new` |
| `validate` | Validation is performed with the inherent syntax checking and testing frameworks in the supported programming languages |
| `plan` | `pulumi preview` |
| `apply` | `pulumi up` |
| `destroy` | `pulumi destroy` |
| `console` | Pulumi commands can be evaluated in a standard programming language shell |
| `fmt` | Standard programming language linting tools checks for format and style |
| `force-unlock` | `pulumi cancel` |
| `get` | Reusable modules are directly imported as a library in the programming language |
| `graph` | `pulumi stack graph` |
| `import` | `pulumi import -f resources.json` |
| `login` | `pulumi login` |
| `logout` | `pulumi logout` |
| `output` | `pulumi stack output` |
| `providers` | `pulumi plugin` |
| `refresh` | `pulumi refresh` |
| `show` | `pulumi stack` |
| `state` | `pulumi state` |
| `version` | `pulumi version` |
| `workspace` | `pulumi stack` |

## Next steps

* [Get started with Pulumi](/up/)
* [HCL: run your Terraform code on Pulumi](/docs/iac/languages-sdks/hcl/)
* [Using Pulumi Cloud as a Terraform state backend](/docs/integrations/terraform/state-backend/)
* [Pulumi vs. Terraform Cloud (HCP Terraform)](/docs/iac/comparisons/terraform-cloud/)
* [Pulumi vs. OpenTofu](/docs/iac/comparisons/opentofu/)
* [OpenTofu vs. Terraform](/topics/infrastructure-as-code/opentofu-vs-terraform/)
