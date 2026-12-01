---
title: "Terraform Cloud alternatives in 2026"
date: 2026-12-01
draft: false
meta_desc: "Compare Terraform Cloud (HCP Terraform) alternatives for 2026: Pulumi Cloud, Spacelift, env zero, Scalr, and Atlantis on state, policy, and pricing."
authors:
    - pulumi-content-team
tags:
    - terraform
    - pulumi-cloud
    - infrastructure-as-code
    - platform-engineering
    - devops
category: general
faq_schema: true
related_posts:
    - best-terraform-alternatives
    - terraform-state-backend-pulumi-cloud
itemlist_name: "Terraform Cloud alternatives"
itemlist:
    - name: "Pulumi Cloud"
      url: "https://www.pulumi.com/docs/iac/concepts/pulumi-cloud/"
    - name: "Spacelift"
    - name: "env zero"
    - name: "Scalr"
    - name: "Atlantis"
---

Alternatives to Terraform Cloud, now named [HCP Terraform](https://developer.hashicorp.com/terraform/cloud-docs), include [Pulumi Cloud](/docs/iac/concepts/pulumi-cloud/), [Spacelift](https://spacelift.io/), [env zero](https://www.envzero.com/), [Scalr](https://docs.scalr.io/docs/introduction), and the open-source [Atlantis](https://www.runatlantis.io/guide/). All five let you keep your Terraform code. They differ in which engines and other tools they run, which languages you can write, where they keep state, and what they charge for.

<!--more-->

This post compares platforms that can replace HCP Terraform while you keep your Terraform code. If you want to replace Terraform itself, read [best Terraform alternatives](/blog/best-terraform-alternatives/) instead. We make Pulumi Cloud, so this post links to vendor documentation and pricing pages, and includes the cases where Pulumi Cloud isn't the right choice.

## Terraform Cloud alternatives compared

The details and plan limits in this post come from each vendor's documentation and pricing pages as of December 2026.

| Platform | What it runs | Languages you can write | Terraform state | Policy as code | Where it runs | What you pay for |
| --- | --- | --- | --- | --- | --- | --- |
| [HCP Terraform](https://developer.hashicorp.com/terraform/cloud-docs) | Terraform | HCL | Managed | [Sentinel](https://developer.hashicorp.com/sentinel), [Open Policy Agent](https://www.openpolicyagent.org/) (OPA) Rego, or [Terraform policy](https://developer.hashicorp.com/terraform/cloud-docs/policy-enforcement) (HCL) | SaaS, with optional [self-hosted agents](https://developer.hashicorp.com/terraform/cloud-docs/agents); [Terraform Enterprise](https://developer.hashicorp.com/terraform/enterprise) is self-hosted | Managed resources |
| [Pulumi Cloud](/docs/integrations/terraform/) | Pulumi programs, and Terraform or [OpenTofu](https://opentofu.org/) configurations (remote runs use OpenTofu) | {{< pulumi-languages >}} | Managed | TypeScript, JavaScript, Python, or OPA Rego | SaaS; [self-hosted](/docs/administration/self-hosting/feature-parity/) in the Enterprise edition, without Terraform remote runs or the Terraform module registry | Edition price, managed resources, and workflow minutes |
| [Spacelift](https://docs.spacelift.io/) | Terraform (up to 1.5 built in), OpenTofu, [Terragrunt](https://terragrunt.com/), Pulumi, [CloudFormation](https://aws.amazon.com/cloudformation/), [Kubernetes](https://kubernetes.io/), [Ansible](https://docs.ansible.com/) | HCL, and the languages of the other tools, including Pulumi | Managed or your own backend | OPA Rego | SaaS, with private workers on the Business plan or higher; self-hosted on request | Plan and workers |
| [env zero](https://docs.envzero.com/) | Terraform (up to 1.5), OpenTofu, Terragrunt, Pulumi, CloudFormation, Kubernetes, [Helm](https://helm.sh/), Ansible | HCL, and the languages of the other tools, including Pulumi | Managed or your own backend | OPA Rego | SaaS, with optional self-hosted agents | Runs (EZ Deploy) or cloud assets (EZ Control) |
| [Scalr](https://docs.scalr.io/docs/introduction) | Terraform (up to 1.5) and OpenTofu, with Terragrunt as a wrapper | HCL | Managed, your own bucket, or your own backend | OPA Rego | SaaS, with optional self-hosted agents | Runs |
| [Atlantis](https://www.runatlantis.io/) | Terraform and OpenTofu, with Terragrunt through [custom workflows](https://www.runatlantis.io/docs/custom-workflows) | HCL | Your own backend | OPA Rego, through [Conftest](https://www.conftest.dev/) | Self-hosted | Free ([Apache 2.0](https://github.com/runatlantis/atlantis/blob/main/LICENSE)); you pay for hosting |

Other options cover part of the same job. [Terrakube](https://docs.terrakube.io/) is an open-source platform that you host, with remote runs and a private registry. [OpenTaco](https://github.com/diggerhq/digger) (formerly Digger) runs Terraform in your CI system, and GitLab has [managed Terraform state](https://docs.gitlab.com/user/infrastructure/iac/terraform_state/).

## What to check before you leave HCP Terraform

HCP Terraform is a good fit if you only run Terraform, want the platform and the CLI from one vendor, or have a library of Sentinel policies. Its Free plan covers up to [500 managed resources](https://developer.hashicorp.com/terraform/cloud-docs/overview) with one concurrent remote run.

The [paid plans](https://www.hashicorp.com/en/pricing?tab=terraform) (Essentials, Standard, and Premium) charge per resource, metered hourly on the [peak number of managed resources](https://developer.hashicorp.com/terraform/cloud-docs/overview#how-pricing-works) in each hour. [Drift detection](https://developer.hashicorp.com/terraform/cloud-docs/workspaces/health) and [policy sets connected to version control](https://developer.hashicorp.com/terraform/cloud-docs/policy-enforcement/manage-policy-sets) need the Standard or Premium plan.

If you're considering a move, these four questions narrow the list:

- What makes your bill grow? HCP Terraform charges for resources. Pulumi Cloud charges an edition price that includes Pulumi Credits, and bills resources and workflow minutes beyond them. Scalr and the EZ Deploy plan from env zero charge for runs, and Spacelift charges by plan and workers, with a user limit on its Free and Starter plans. A large estate that rarely changes can cost less when you pay per run, and a small one that deploys all day can cost less when you pay per resource, so price your own usage.
- Which engine do you need? Built-in Terraform support ends at version 1.5 on [Spacelift](https://docs.spacelift.io/concepts/stack/stack-settings#terraform-version), [env zero](https://docs.envzero.com/guides/getting-started/supported-platforms), and [Scalr](https://docs.scalr.io/docs/terraform). All three also run OpenTofu, and Spacelift can run later Terraform versions from [a binary that you supply](https://docs.spacelift.io/vendors/terraform/workflow-tool). Pulumi Cloud runs remote plans and applies with OpenTofu, and Atlantis [runs the Terraform version that you specify](https://www.runatlantis.io/docs/terraform-versions). If your configurations use features that exist only in recent Terraform versions, check that OpenTofu supports them.
- Is Terraform the only tool? Platforms that run several infrastructure as code tools matter more if some of your teams use Pulumi, CloudFormation, or Kubernetes manifests.
- What do you want to write next? If the answer is HCL, every platform here works. If some teams want general-purpose languages with their own test frameworks, type checking, and package managers, look at Pulumi Cloud, or at Spacelift and env zero, which run Pulumi programs too.

## Pulumi Cloud

[Pulumi Cloud](/docs/iac/concepts/pulumi-cloud/) lets you keep your Terraform and change it at your own pace. It implements the Terraform remote backend API, so the Terraform and OpenTofu CLIs can [store state in it](/docs/integrations/terraform/state-backend/) and [run plans and applies on it](/docs/integrations/terraform/remote-execution/) with no change to your resource code. Pull requests can trigger plans, and applies triggered from version control wait for approval by default.

When you want to go further, [Pulumi HCL](/docs/iac/languages-sdks/hcl/) runs `.tf` files on the Pulumi engine, with a [short list of exceptions](/docs/iac/languages-sdks/hcl/#terraform-compatibility). New projects can also use general-purpose languages, which bring [unit and integration tests](/docs/iac/guides/testing/), type checking in your editor, and [components](/docs/iac/concepts/components/) that teams share across languages, HCL included. You can move one project at a time, and you import a project's resources when you move it.

Your Terraform and Pulumi projects share one platform, which gives you:

- **Modules that every team can use.** The [private registry](/docs/integrations/terraform/module-registry/) accepts Terraform modules from the `go-tfe` and `hashicorp/tfe` tooling that you use with HCP Terraform. Your teams can use a published module from Terraform, OpenTofu, or any Pulumi language.
- **One source for secrets and configuration.** [Pulumi ESC](/docs/esc/) environments give short-lived cloud credentials, secrets, and configuration to Terraform runs, Pulumi programs, applications, and CI/CD.
- **Policies for managed and unmanaged resources.** [Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/) can block a Terraform plan in a remote run before it's applied. It also audits the resources that [Pulumi Discovery](/docs/discovery-governance/concepts/discovery/) finds in your cloud accounts, whichever tool created them.
- **Agents that know your infrastructure.** [Neo code reviews](/docs/ai/concepts/neo/code-reviews/) give inline feedback on Terraform and OpenTofu pull requests on GitHub.com. Claude Code, Codex, Cursor, and other coding agents work with Pulumi through the [Pulumi MCP server](/docs/ai/guides/set-up-mcp-server/) and [Agent Skills](/docs/ai/concepts/agent-skills/).

Some limits apply to configurations that stay on the Terraform or OpenTofu CLI. [Remote runs](/docs/integrations/terraform/remote-execution/) always use OpenTofu, at a version that Pulumi Cloud manages, and they can't use [customer-managed runners](/docs/administration/concepts/customer-managed-runners/#not-supported-on-customer-managed-runners). [Drift detection](/docs/integrations/terraform/remote-execution/#is-drift-detection-available) isn't available for these configurations.

The [Free edition](/pricing/) covers one user and 500 workflow minutes per month, and doesn't limit managed resources. Essentials has unlimited users and covers up to 500 managed resources, and Pro covers up to 2,000. Each resource in Terraform state [counts as a managed resource](/docs/integrations/terraform/state-backend/#how-are-terraform-resources-priced), and remote runs use workflow minutes. Discovery, audit policies, and Neo code reviews are available in the Essentials, Pro, and Enterprise editions, and role-based access control, preventative policies, and module publishing are available in the Pro and Enterprise editions.

Choose Pulumi Cloud if you want to leave HCP Terraform without a rewrite, and you want Terraform, Pulumi HCL, and general-purpose languages on one platform. Choose something else if you need scheduled drift detection for configurations that stay on the Terraform CLI, or the Terraform engine for remote runs. If that engine must be Terraform 1.6 or later, check the [version limits](#what-to-check-before-you-leave-hcp-terraform) first. For a feature-by-feature comparison, see [Pulumi vs. HCP Terraform](/docs/iac/comparisons/terraform-cloud/).

## Spacelift

[Spacelift](https://spacelift.io/) is an orchestration platform that runs many infrastructure as code tools from one place, and it [supports Pulumi](https://docs.spacelift.io/vendors/pulumi) too. Its Rego [policies](https://docs.spacelift.io/concepts/policy/) apply at several decision points, such as login, Git push, plan, approval, and notification. You can let Spacelift hold [Terraform and OpenTofu state](https://docs.spacelift.io/vendors/terraform/state-management) or keep your own backend.

The [Free plan](https://spacelift.io/pricing) includes two users. Starter has 10 users and two public workers, and adds the policy engine and a private module registry. [Drift detection](https://docs.spacelift.io/concepts/stack/drift-detection) needs the Business plan or higher and private workers.

Choose Spacelift if you run several tools and want one control plane across them. You can read more in [Pulumi vs. Spacelift](/docs/iac/comparisons/spacelift/).

## env zero

The [env zero](https://www.envzero.com/) platform (formerly env0) automates [Terraform, OpenTofu, Terragrunt, Pulumi, CloudFormation, Kubernetes, Helm, and Ansible](https://www.envzero.com/pricing). It focuses on self-service environments, with [scheduling](https://docs.envzero.com/guides/admin-guide/environments/scheduling), [time-to-live policies](https://docs.envzero.com/guides/policies-governance/policy-ttl), [cost monitoring](https://docs.envzero.com/guides/cost-monitoring/cost-monitoring), and [OPA approval policies](https://docs.envzero.com/guides/policies-governance/approval-policies). It also offers a [remote backend](https://docs.envzero.com/guides/admin-guide/remote-backend) and [drift detection](https://docs.envzero.com/guides/admin-guide/environments/drift-detection).

The [free tier](https://www.envzero.com/pricing) covers up to 250 runs per month and 30 active environments, and it counts applies, destroys, and drift detections as runs. EZ Deploy is priced by runs and billed annually. EZ Control is in early access, adds a cloud asset inventory, and has a custom price based on your cloud assets.

Choose env zero if developers need to create and expire their own environments within limits that a platform team sets.

## Scalr

[Scalr](https://docs.scalr.io/docs/introduction) is a remote operations backend for Terraform and OpenTofu that's compatible with the HCP Terraform API. It includes workspaces, a private registry, OPA policies, and self-hosted agents. You can store state in Scalr, in [your own bucket](https://docs.scalr.io/docs/storage-profiles) on the Enterprise plan, or in [another remote backend](https://docs.scalr.io/docs/remote-backends), which doesn't support runs from the CLI.

Scalr is free up to 50 runs per month. A paid month [bills every run](https://scalr.com/pricing), with volume discounts. Plans on pull requests count as runs, so a change that is planned and then applied uses at least two. Users, resources, and scheduled drift checks aren't billed, but runs that resolve drift are.

Choose Scalr if you run OpenTofu, or [Terraform 1.5 or earlier](https://docs.scalr.io/docs/terraform), and want a workflow like the one in HCP Terraform, with pricing based on runs.

## Atlantis

[Atlantis](https://www.runatlantis.io/guide/) is an open-source application that you host yourself. It listens for pull request webhooks, runs `terraform plan`, comments with the output, and applies when someone comments `atlantis apply`. It can check plans with [Conftest policies](https://www.runatlantis.io/docs/policy-checking), and it [supports OpenTofu](https://www.runatlantis.io/docs/terraform-versions) as well as Terraform.

Atlantis doesn't [store state](https://www.runatlantis.io/docs/requirements#terraform-state), so you bring a remote backend, and you operate and secure the server. Its drift detection is an [experimental API](https://www.runatlantis.io/docs/experiments).

Choose Atlantis if pull request automation is the part you need, and you'd rather host a service than buy one.

## How to move from Terraform Cloud to Pulumi Cloud

These steps are for Pulumi Cloud. Moving a workspace changes its backend and usually leaves the resource code alone. You export the state from HCP Terraform and push it to the new backend:

1. [Create a Pulumi Cloud account](https://app.pulumi.com/signup). Let active runs in the HCP Terraform workspace finish, then [lock the workspace](https://developer.hashicorp.com/terraform/cloud-docs/workspaces/settings#locking) and leave it locked after the move.
1. In an initialized directory that's [connected to the HCP Terraform workspace](https://developer.hashicorp.com/terraform/cli/cloud/settings), back up the state. A workspace driven by version control might need a `cloud` block first. Use the Terraform version that the workspace uses, because [`terraform state pull`](https://developer.hashicorp.com/terraform/cli/commands/state/pull) upgrades its output to the state format of the local version:

    ```bash
    terraform state pull > "$HOME/hcp_state_backup.tfstate"
    ```

    The file can contain secrets in plain text. Keep it outside the configuration directory, because remote plans upload that directory, and delete it when you no longer need it.

1. Remove the `cloud` block (or the `backend "remote"` block for HCP Terraform), delete the local `.terraform` directory, and add the Pulumi Cloud backend:

    ```hcl
    terraform {
      backend "remote" {
        hostname     = "tf.pulumi.com"
        organization = "<your-pulumi-org>"

        workspaces {
          name = "<project>_<stack>"
        }
      }
    }
    ```

    The workspace name maps to a Pulumi [project](/docs/iac/concepts/projects/) and stack, joined by an underscore. For example, `networking_prod` creates a stack named `prod` in the `networking` project. Use a project name without underscores.

1. Log in, initialize the backend, push the state, and check that it lists your resources:

    ```bash
    terraform login tf.pulumi.com
    terraform init
    terraform state push "$HOME/hcp_state_backup.tfstate"
    terraform state list
    ```

1. Add your cloud credentials and variables to the stack's [ESC environment](/docs/integrations/terraform/remote-execution/#provide-credentials-with-esc), with Terraform variables named `TF_VAR_<name>`, because remote runs [don't support the `-var` flag](/docs/integrations/terraform/remote-execution/#can-i-use--var-flags). HCP Terraform doesn't show the values of [sensitive variables](https://developer.hashicorp.com/terraform/cloud-docs/variables/managing-variables), so get those from their original source.

1. Run `terraform plan`. By default it runs on Pulumi Cloud with OpenTofu, and it should report no changes. If it doesn't, check for a `required_version` that OpenTofu doesn't meet, or code that uses `terraform.workspace`, which is now `<project>_<stack>`.

Try it on one low-risk workspace first. If other workspaces read its outputs with `terraform_remote_state` or `tfe_outputs`, update them to read from the new backend, or they'll keep reading the old values. The [state backend guide](/docs/integrations/terraform/state-backend/#migrate-from-hcp-terraform-terraform-cloud) covers OpenTofu commands, CI/CD changes, and error handling.

If you choose another platform, see the migration guides for [Spacelift](https://docs.spacelift.io/product/migrating-to-spacelift), [env zero](https://docs.envzero.com/guides/admin-guide/tfc-migration), and [Scalr](https://docs.scalr.io/docs/migrating-to-scalr).

{{< blog/cta-card title="Move one workspace to Pulumi Cloud" label="Get started free" href="https://app.pulumi.com/signup" >}}
Keep your Terraform code and CLI, and try Pulumi Cloud as the backend for a single workspace on the Free edition.
{{< /blog/cta-card >}}

## Frequently asked questions

### Is Terraform Cloud the same as HCP Terraform?

Yes. HashiCorp [renamed Terraform Cloud to HCP Terraform](https://developer.hashicorp.com/terraform/cloud-docs) on April 22, 2024. [Terraform Enterprise](https://developer.hashicorp.com/terraform/enterprise) is the self-hosted version.

### Is there a free alternative to Terraform Cloud?

Yes. Atlantis and Terrakube are free, open-source software that you host yourself. Atlantis needs your own state backend. Pulumi Cloud, Spacelift, env zero, and Scalr each have a free edition or plan with limits on users, runs, or minutes. HCP Terraform also has a Free plan, which covers up to 500 managed resources.

### Can you leave Terraform Cloud without rewriting your Terraform code?

Yes, in most cases. The five alternatives in the table work with existing Terraform configurations, but some don't run current Terraform versions. Pulumi Cloud uses OpenTofu for remote runs. Built-in Terraform support in Spacelift, env zero, and Scalr ends at version 1.5, and all three also run OpenTofu.

### What do you need to change when you leave Terraform Cloud?

You change the backend configuration, and move the state, variables, and policies. Modules and providers from the [HCP Terraform private registry](https://developer.hashicorp.com/terraform/cloud-docs/registry/using) need a new source address. [Terraform Stacks](https://developer.hashicorp.com/terraform/language/stacks) are an HCP Terraform feature, so convert those configurations first. Policies written in Sentinel or Terraform policy need to be rewritten for a platform that uses OPA or Pulumi Policies, and OPA policies can need changes too. For example, Pulumi Policies gives OPA policies a [different input document](/docs/discovery-governance/guides/write-opa-policies/#the-input-document).

### Does Pulumi Cloud run Terraform?

Not for remote runs. Pulumi Cloud works with the Terraform CLI as a state backend, but plans and applies that run remotely on it use OpenTofu. If you need the Terraform engine, set the stack to [local execution](/docs/integrations/terraform/remote-execution/#control-execution-mode) and run Terraform on your own machine or in CI, with state in Pulumi Cloud. Stacks in local mode support [audit policies](/docs/integrations/terraform/state-backend/#audit-policies), in the Essentials, Pro, and Enterprise editions, but not preventative policies.

## Choosing a Terraform Cloud alternative

Use the [four questions](#what-to-check-before-you-leave-hcp-terraform) to narrow the list, then try the platforms that remain on one low-risk workspace each. If HCP Terraform still fits your engine and pricing needs, staying is a reasonable choice. If you want to keep your Terraform today and have room for other languages later, [move one workspace to Pulumi Cloud](#how-to-move-from-terraform-cloud-to-pulumi-cloud) and leave its code alone.
