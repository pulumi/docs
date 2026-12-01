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
      url: "https://www.pulumi.com/product/pulumi-cloud/"
    - name: "Spacelift"
    - name: "env zero"
    - name: "Scalr"
    - name: "Atlantis"
---

The main alternatives to Terraform Cloud, now named HCP Terraform, are Pulumi Cloud, Spacelift, env zero, Scalr, and the open-source Atlantis. All five let you keep your Terraform code. They differ in which other tools they run, where they keep state, and what they charge for.

<!--more-->

This post replaces the platform around Terraform. If you want to replace Terraform itself, read [best Terraform alternatives](/blog/best-terraform-alternatives/) instead. We make Pulumi Cloud, so we've linked the vendor page behind each claim and included the cases where Pulumi Cloud isn't the right choice.

## Terraform Cloud alternatives compared

The details in this table come from each vendor's documentation and pricing page as of November 2026.

| Platform | What it runs | Terraform state | Policy as code | Where it runs | What you pay for |
| --- | --- | --- | --- | --- | --- |
| [HCP Terraform](https://developer.hashicorp.com/terraform/cloud-docs) | Terraform | Managed | Sentinel, OPA, or Terraform policy | SaaS, with optional agents; Terraform Enterprise is self-hosted | Managed resources |
| [Pulumi Cloud](/docs/integrations/terraform/) | Pulumi programs, and Terraform or OpenTofu configurations (remote runs use OpenTofu) | Managed | Python, TypeScript, or OPA Rego | SaaS or self-hosted | Edition price, managed resources, and workflow minutes |
| [Spacelift](https://docs.spacelift.io/) | Terraform, OpenTofu, Terragrunt, Pulumi, CloudFormation, Kubernetes, Ansible | Managed or your own backend | OPA Rego | SaaS, with optional private workers; self-hosted on request | Plan, users, and workers |
| [env zero](https://docs.envzero.com/) | Terraform, OpenTofu, Terragrunt, Pulumi, CloudFormation, Kubernetes, Helm, Ansible | Managed or your own backend | OPA Rego | SaaS, with optional self-hosted agents | Runs (EZ Deploy) or cloud assets (EZ Control) |
| [Scalr](https://docs.scalr.io/docs/introduction) | Terraform and OpenTofu, with Terragrunt as a wrapper | Managed, your own bucket, or your own backend | OPA Rego | SaaS, with optional self-hosted agents | Runs |
| [Atlantis](https://www.runatlantis.io/) | Terraform and OpenTofu | Your own backend | Conftest | Self-hosted | Free (Apache 2.0); you pay for hosting |

## What to check before you leave HCP Terraform

HCP Terraform is a good fit if you only run Terraform, want the platform and the CLI from one vendor, or have a library of Sentinel policies. Its Free plan covers up to [500 managed resources](https://developer.hashicorp.com/terraform/cloud-docs/overview) with one concurrent remote run. The paid plans [start at](https://www.hashicorp.com/en/pricing?tab=terraform) $0.10 (Essentials), $0.47 (Standard), and $0.99 (Premium) per resource per month.

If you're considering a move, these three questions narrow the list:

- What makes your bill grow? HCP Terraform charges for resources, Scalr charges for runs, and Spacelift scales with users and workers. A large estate that rarely changes and a small one that deploys all day can come out in opposite orders, so price your own usage.
- Which engine do you need? If your configurations use features that exist only in recent Terraform versions, confirm that the platform runs that version. Pulumi Cloud runs remote plans and applies with OpenTofu.
- Is Terraform the only tool? Platforms that run several infrastructure as code tools matter more if some of your teams use Pulumi, CloudFormation, or Kubernetes manifests.

## Pulumi Cloud

[Pulumi Cloud](/docs/iac/concepts/pulumi-cloud/) is a managed platform for infrastructure as code. It implements the Terraform remote backend API, so the Terraform and OpenTofu CLIs can [store state in it](/docs/integrations/terraform/state-backend/) and [run plans and applies on it](/docs/integrations/terraform/remote-execution/) with no change to your resource code. Terraform stacks get update history, state locking, and resource search, and take credentials from [Pulumi ESC](/docs/esc/). Pull requests can trigger plans, and applies triggered from version control wait for approval by default.

You can stop there, or go further one project at a time. [Pulumi HCL](/docs/iac/languages-sdks/hcl/) runs `.tf` files on the Pulumi engine, and new projects can use TypeScript, Python, Go, .NET, or Java in the same organization.

Some limits apply to configurations that stay on the Terraform or OpenTofu CLI. Remote runs always use OpenTofu, at a version that Pulumi Cloud manages. [Drift detection](/docs/integrations/terraform/remote-execution/#is-drift-detection-available) and customer-managed runners aren't available for them. Sentinel policies need to be rewritten as [Pulumi Policies](/docs/discovery-governance/concepts/policy-as-code/).

The [Free edition](/pricing/) covers one user and 500 workflow minutes per month. Essentials starts at $40 per month with unlimited users and up to 500 managed resources included. Role-based access control, preventative policies, and publishing to the [Terraform module registry](/docs/integrations/terraform/module-registry/) are available in the Pro and Enterprise editions, and Pro starts at $400 per month.

Choose Pulumi Cloud if you want managed state and runs for Terraform today, and the option to write infrastructure in a general-purpose language. Choose something else if you need the Terraform engine for remote runs, or scheduled drift detection on Terraform CLI stacks. For every feature side by side, see [Pulumi vs. HCP Terraform](/docs/iac/comparisons/terraform-cloud/).

## Spacelift

[Spacelift](https://spacelift.io/) is an orchestration platform that runs many infrastructure as code tools from one place, [Pulumi](https://docs.spacelift.io/vendors/pulumi) included. Its Rego [policies](https://docs.spacelift.io/concepts/policy/) apply at several points in a run, such as login, plan, approval, and notification. Spacelift can hold [Terraform and OpenTofu state](https://docs.spacelift.io/vendors/terraform/state-management), or you can keep your own backend.

The [Free plan](https://spacelift.io/pricing) includes two users, and Starter begins at $399 per month with 10 users and two public workers. [Drift detection](https://docs.spacelift.io/concepts/stack/drift-detection) needs the Business plan or higher and private workers.

Choose Spacelift if you run several tools and want one control plane across them. You can read more in [Pulumi vs. Spacelift](/docs/iac/comparisons/spacelift/).

## env zero

[env zero](https://www.env0.com/) (also written env0) automates Terraform, OpenTofu, Terragrunt, Pulumi, CloudFormation, Kubernetes, Helm, and Ansible. It focuses on self-service environments, with [scheduling](https://docs.envzero.com/guides/admin-guide/environments/scheduling), [time-to-live policies](https://docs.envzero.com/guides/policies-governance/policy-ttl), [cost monitoring](https://docs.envzero.com/guides/cost-monitoring/cost-monitoring), and [OPA approval policies](https://docs.envzero.com/guides/policies-governance/approval-policies). It also offers a [remote backend](https://docs.envzero.com/guides/admin-guide/remote-backend) and [drift detection](https://docs.envzero.com/guides/admin-guide/environments/drift-detection).

The [free tier](https://www.env0.com/pricing) covers up to 250 runs per month and 30 active environments. EZ Deploy starts at $1,000 per month for 1,000 runs, billed annually. EZ Control, which adds a cloud asset inventory, is quoted on cloud assets.

Choose env zero if developers need to create and expire their own environments within limits that a platform team sets.

## Scalr

[Scalr](https://docs.scalr.io/docs/introduction) is the closest to HCP Terraform in shape. It's a remote operations backend for Terraform and OpenTofu that's compatible with the HCP Terraform API, with workspaces, a private registry, OPA policies, and self-hosted agents. You can store state in Scalr or [in your own bucket](https://docs.scalr.io/docs/state-management).

Scalr [charges $0.99 per run](https://scalr.com/pricing), with up to 50 runs per month free. Volume discounts apply. Users, resources, and scheduled drift checks aren't billed.

Choose Scalr if you plan to stay on Terraform or OpenTofu and want a similar workflow with pricing based on runs.

## Atlantis

[Atlantis](https://www.runatlantis.io/guide/) is an open-source application that you host yourself. It listens for pull request webhooks, runs `terraform plan`, comments with the output, and applies when someone comments `atlantis apply`. It can check plans with [Conftest policies](https://www.runatlantis.io/docs/policy-checking), and it supports [OpenTofu](https://www.runatlantis.io/docs/terraform-versions) as well as Terraform.

Atlantis doesn't [store state](https://www.runatlantis.io/docs/requirements#terraform-state), so you bring a remote backend, and you operate and secure the server.

Choose Atlantis if pull request automation is the part you need, and you'd rather host a service than buy one.

## How to move from Terraform Cloud to Pulumi Cloud

Moving a workspace to Pulumi Cloud changes its backend and leaves the resource code alone. You export the state from HCP Terraform and push it to the new backend:

1. [Create a Pulumi Cloud account](https://app.pulumi.com/signup) and stop new runs in the HCP Terraform workspace.
1. Back up the state with the Terraform version that the workspace uses, because [`terraform state pull`](https://developer.hashicorp.com/terraform/cli/commands/state/pull) upgrades its output to the state format of the local version:

    ```bash
    terraform state pull > hcp_state_backup.tfstate
    ```

1. Remove the `cloud` block, delete the local `.terraform` directory, and add the Pulumi Cloud backend:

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

    The workspace name maps to a Pulumi project and stack, joined by an underscore. For example, `networking_prod` creates a stack named `prod` in the `networking` project.

1. Log in, initialize the backend, and push the state:

    ```bash
    terraform login tf.pulumi.com
    terraform init
    terraform state push hcp_state_backup.tfstate
    ```

1. Add your cloud credentials and variables to the stack's [ESC environment](/docs/integrations/terraform/remote-execution/#provide-credentials-with-esc), and then run `terraform plan`. It should report no changes.

Try it on one low-risk workspace first. The [state backend guide](/docs/integrations/terraform/state-backend/#migrate-from-hcp-terraform-terraform-cloud) covers OpenTofu commands, CI/CD changes, and error handling.

{{< blog/cta-card title="Move one workspace to Pulumi Cloud" label="Get started free" href="https://app.pulumi.com/signup" >}}
Keep your Terraform code and CLI, and try Pulumi Cloud as the backend for a single workspace on the Free edition.
{{< /blog/cta-card >}}

## Frequently asked questions

### Is Terraform Cloud the same as HCP Terraform?

Yes. HashiCorp renamed Terraform Cloud to HCP Terraform. [Terraform Enterprise](https://developer.hashicorp.com/terraform/enterprise) is the self-hosted version.

### What is the free alternative to Terraform Cloud?

Atlantis is free, open-source software that you host yourself. Pulumi Cloud, Spacelift, env zero, and Scalr each have a free edition or plan with limits on users, runs, or minutes. HCP Terraform also has a Free plan, which covers up to 500 managed resources.

### Can you leave Terraform Cloud without rewriting your Terraform code?

Yes. Each platform in this post works with existing Terraform configurations, although Pulumi Cloud uses OpenTofu for remote runs. You change the backend configuration, move the state, and move variables and policies. Policies written in Sentinel need to be rewritten for a platform that uses OPA or Pulumi Policies.

### Does Pulumi Cloud run Terraform?

Pulumi Cloud works with the Terraform CLI as a state backend. Plans and applies that run remotely on Pulumi Cloud use OpenTofu as the engine. If you need the Terraform engine, set the stack to [local execution](/docs/integrations/terraform/remote-execution/#control-execution-mode) and run Terraform on your own machine or in CI, with state in Pulumi Cloud.

## Choosing a Terraform Cloud alternative

Start from your constraint. For pull request automation that you host, look at Atlantis. To keep an HCP Terraform workflow with run-based pricing, look at Scalr. If self-service environments matter most, look at env zero, and for one control plane across many tools, look at Spacelift. If you want to keep Terraform now and have room to write infrastructure in a general-purpose language later, [try Pulumi Cloud](https://app.pulumi.com/signup) with one workspace.
