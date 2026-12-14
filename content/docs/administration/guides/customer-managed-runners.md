---
title: Set up customer-managed runners
title_tag: Set up customer-managed runners | Pulumi Cloud
meta_desc: Set up customer-managed runner pools for Pulumi Deployments, Discovery scans, policy evaluations, and Pulumi Delivery in your own infrastructure.
menu:
  administration:
    name: Set up customer-managed runners
    parent: administration-guides
    weight: 7
    identifier: administration-guides-customer-managed-runners
aliases:
- /docs/deployments/guides/customer-managed-workflow-runners/
pulumi_cloud_feature: customer-managed-runners
---

Customer-managed runners let you run Pulumi Deployments, [Discovery](/docs/discovery-governance/concepts/discovery/) scans, audit [policy evaluations](/docs/discovery-governance/concepts/policy-as-code/), and [Pulumi Delivery](/docs/delivery/) jobs and stack updates on compute you host, so work executes inside your own network and on hardware you control. For what runs on customer-managed runners, how each kind of work picks a pool, and the full configuration reference, see [Customer-managed runners](/docs/administration/concepts/customer-managed-runners/).

## Set up a runner pool

Before you begin, ensure you have [Docker](https://docs.docker.com/engine/) or [Kubernetes](https://kubernetes.io/docs/home/) installed, which is required for running the workflow runner. If you plan to use workflow runners for **deployments**, you must also install the [Pulumi GitHub App](/docs/integrations/version-control/github-app/) and update the [source control settings](/docs/deployments/get-started/) of the stack you want to deploy. If you plan to use them for **Pulumi Delivery**, install agent version v2.5.0 or later.

1. In the left nav, open the **Settings** dropdown and select **Organization**, then choose the **Workflow runner pools** tab
1. Create a new pool. Copy and save the token
1. Install the workflow runners as per the instructions on the page
1. Verify the workflow runner status by refreshing the page
1. Configure the runner pool for the workflows you want to run:
   - **Deployments**: Navigate to **Stack Settings** > **Deploy** tab and select the pool from the **Deployment runner pool** dropdown
   - **Discovery scans**: Navigate to **Resources** > **Discovery** and select the pool for the account you want to scan
   - **Policy evaluation**: Navigate to **Governance** > **Policy configuration**, select the **Policy Groups** tab, and select the pool for an audit policy group
   - **Pulumi Delivery**: In the pipeline program, create a `Runner` resource whose `pool` is the pool's name (not its ID), and set it as the `runner` of each `Job` or `Stacks` entry that should run on the pool. See [Run on customer-managed runners](/docs/delivery/concepts/stacks-and-jobs/#run-on-customer-managed-runners)
1. **(Optional)** Add more workflow runners to the pool to increase concurrency by using the same token
1. Verify your setup:
   - **Deployments**: Run a `pulumi refresh` through the **Actions** dropdown in your stack page
   - **Discovery scans**: Trigger a scan from **Resources** > **Discovery** and confirm it completes successfully
   - **Policy evaluation**: Run a policy evaluation against a stack and confirm the results appear as expected
   - **Pulumi Delivery**: Start a run of the pipeline and confirm that the job or stack update runs on your runner. Each one runs in its own container, Pod, or ECS task, named `pulumi-workflow-<suffix>` on Kubernetes. If it stays `queued`, check that a runner of v2.5.0 or later in the pool is online

Workflow runners poll Pulumi Cloud for pending workflows at a configurable interval (default: every 1 minute) and will disappear from the Pool details page 1-2 hours after being offline. On the deployments page, you can see all the deployments including pending deployments, and which workflow runners were used in a deployment.

Workflow runners support multiple workflow types beyond deployments, including Discovery scans and policy evaluations. By default, all workflow types are enabled. You can restrict which workflow types a workflow runner handles using the `enabled_workflow_types` configuration option. The option doesn't cover Pulumi Delivery work, which every runner of v2.5.0 or later runs when it's placed on the runner's pool.

### Scaling and concurrency

Each workflow runner process runs **one deployment at a time**, plus optionally **one Discovery scan, policy evaluation, or Pulumi Delivery job or stack update in parallel**, and has no internal worker pool to configure. To increase the number of jobs your pool can run in parallel, add more workflow runner instances to the pool — each instance contributes one deployment slot and one additional slot for Discovery scans, policy evaluations, and Pulumi Delivery work. For how each runner launches a job (the Docker and Kubernetes execution models), see [Execution model](/docs/administration/concepts/customer-managed-runners/#execution-model).

Pulumi Cloud assigns each pending job to exactly one runner using an exclusive claim. When multiple runners poll the same pool simultaneously, the service hands each pending job to a single runner, so the same job is never processed by two runners at the same time. Recovery behavior depends on the workflow type:

- **Discovery scans and policy evaluations** are lease-based: if a runner crashes or loses connectivity mid-job, the lease eventually expires and another runner in the pool picks up the job.
- **Deployments** are not redelivered. If a runner stops heartbeating for 10 minutes mid-deployment, the deployment is marked failed rather than handed to another runner.
- **Pulumi Delivery jobs and stack updates** are not redelivered either. If a runner stops heartbeating for 10 minutes mid-job, the job or stack update fails, and so does its stage. Retry the run to run it again.

Per-organization concurrency limits are enforced server-side: even with many runners available, deployments for a given organization will not exceed that organization's configured concurrency limit. Increasing the number of runners beyond that limit lets the pool absorb bursts and serve other workflow types (Discovery scans, policy evaluations) in parallel, but it does not raise the deployment cap for a single organization.

Patterns for scaling:

- **Long-running runners**: Run multiple instances (for example, replicas of a Kubernetes Deployment, or several systemd units across hosts). Each replica adds one deployment slot, plus one slot shared by Discovery scans, policy evaluations, and Pulumi Delivery work.
- **Ephemeral runners**: Set `single_run: true` and use a Kubernetes `Job`/`CronJob` (or equivalent) to start a runner per job; the process exits after completing the job.
- **Specialized pools**: Use `enabled_workflow_types` to dedicate some runners to deployments and others to Discovery scans or policy evaluations, so heavy deployments do not crowd out faster scan jobs. `enabled_workflow_types` doesn't filter Pulumi Delivery work, so to keep Delivery work off some runners, put those runners in a pool that no Delivery job or stack update names.

{{% notes type="info" %}}
If you are running the workflow runner inside a firewall ensure to allow outbound requests to api.pulumi.com. Ensure workflow runners have the cloud provider credentials to be able to deploy in your environments.
{{% /notes %}}

### Setting an organization default pool

You can set one pool as the **organization default**. When a default pool is set, any deployment, Discovery scan, policy evaluation, or Pulumi Delivery job or stack update that does not have an explicit runner pool configured will use the default pool instead of the Pulumi Hosted Pool.

The resolution order for each workflow is:

1. The pool configured on the stack, account, or policy group, or named by the `runner` of a Delivery job or stack update.
1. The organization default pool (if set).
1. The Pulumi Hosted Pool.

To set a default:

1. In the left nav, open the **Settings** dropdown and select **Organization**, then choose the **Workflow runner pools** tab.
1. Open the row actions menu on the pool you want to designate and choose **Set as default**.

The **Pulumi Hosted Pool** row at the top of the list represents the built-in Pulumi-managed pool. Selecting **Set as default** on that row clears any customer-managed default, restoring the built-in pool as the fallback. If a custom default pool is deleted, the organization automatically reverts to the Pulumi Hosted Pool.

An explicit pool assigned to a stack, account, policy group, or Delivery job or stack update always takes precedence over the organization default.

### Leveraging OpenID authentication

It is possible to use OpenID authentication to fetch Pulumi Pool tokens dynamically instead of configuring a static token for the workflow runners. You must first register the OpenID provider as a trusted OIDC Issuer in your Pulumi account, as documented in the [OIDC Issuers documentation](/docs/administration/guides/oidc-issuers/).

When running workflow runners on a Kubernetes cluster, see the cluster-specific guides:

- [Configuring OpenID Connect for Amazon EKS](/docs/administration/guides/oidc-issuers/kubernetes-eks/)
- [Configuring OpenID Connect for Google Kubernetes Engine](/docs/administration/guides/oidc-issuers/kubernetes-gke/)

After registering the provider, the workflow runner requires this information:

- `organization_name`: your Pulumi Organization name
- `runner_pool_id`: the pool ID that the instance will connect to
- `token_expiration` (optional): the lifetime of tokens requested by the workflow runner (Go duration syntax, e.g. `1h`)
- `oidc_token_file`: the location of the file where the OIDC token will be recorded

The workflow runner will attempt to read the `oidc_token_file` for a fresh OIDC token and exchange it automatically for a Pulumi token every time the Pulumi token expires.

## Providing credentials and configuring runners

For the cloud credentials your runners need to manage infrastructure, see [Customer-managed runners](/docs/administration/concepts/customer-managed-runners/#providing-cloud-credentials-to-runners). For the full set of configuration options for the `pulumi-workflow-agent.yaml` file, see the [configuration reference](/docs/administration/concepts/customer-managed-runners/#configuration-reference).
