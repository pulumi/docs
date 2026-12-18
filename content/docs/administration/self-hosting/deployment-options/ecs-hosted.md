---
title_tag: Deploy self-hosted Pulumi Cloud on Amazon ECS
meta_desc: Step-by-step instructions, with Pulumi programs in every supported language, for deploying self-hosted Pulumi Cloud on Amazon ECS with AWS Fargate.
title: ECS
h1: Deploy self-hosted Pulumi Cloud on Amazon ECS
menu:
  administration:
        name: ECS
        parent: administration-security-compliance-self-hosted-deployment-options
        weight: 2
        identifier: administration-security-compliance-self-hosted-deployment-options-ecs
aliases:
  - /docs/guides/self-hosted/ecs-hosted/
  - /docs/pulumi-cloud/self-hosted/deployment-options/ecs-hosted/
  - /docs/pulumi-cloud/admin/self-hosted/deployment-options/ecs-hosted/
pulumi_cloud_feature: self-hosting
---

This guide deploys self-hosted Pulumi Cloud on Amazon Elastic Container Service (ECS) with AWS Fargate, inside a VPC you already run. There's no Kubernetes cluster to manage. You deploy it with Pulumi itself: the installation is two Pulumi projects, and the second reads the outputs of the first through a [stack reference](/docs/iac/concepts/stacks/#stackreferences).

The programs on this page are based on the [ECS installer](https://github.com/pulumi/pulumi-self-hosted-installers/tree/master/ecs-hosted) in the `pulumi-self-hosted-installers` repository, and are available in every Pulumi language. They cover a standard public deployment. The installer also supports an internal load balancer with restricted egress, VPC endpoints, OpenSearch, an HTTPS proxy, and images from a private Amazon ECR registry; use it directly if you need those.

## Architecture

![Architecture of self-hosted Pulumi Cloud on Amazon ECS](/images/docs/administration/self-hosting/ecs-architecture.svg)

The installation creates the following:

* **Application Load Balancer**: terminates TLS with your ACM certificate and routes by host name to the API and the console.
* **Amazon ECS on Fargate**: a cluster running the API and console services in your private subnets. Each API task runs the database migrations in a short-lived container before the API starts.
* **Aurora MySQL**: a cluster in your private subnets, reachable only from the API tasks.
* **Amazon S3**: buckets for checkpoints, policy packs, and service metadata.
* **AWS KMS**: the key Pulumi Cloud encrypts secrets with.
* **AWS Secrets Manager**: the license key, database password, and signing keys, which ECS passes to the containers at startup.
* **Route 53**: alias records for the API and console domains.

## Prerequisites

Before you start, you need:

* An AWS account, and credentials the Pulumi CLI can use that can create the resources above, including IAM roles.
* An existing VPC with at least two public subnets for the load balancer and two private subnets with outbound internet access for the tasks and database, each pair in different Availability Zones.
* A Route 53 public hosted zone for your domain.
* An ACM certificate in the same region that covers both the API and console domains, such as `api.pulumi.example.com` and `app.pulumi.example.com`.
* A Pulumi Cloud self-hosted license key. [Contact Pulumi](/contact/?form=sales) if you don't have one.
* The [Pulumi CLI](/docs/install/), the AWS CLI, and the toolchain for the language you choose.

### Choose a backend for the installer

The installer's own stacks can't live in the Pulumi Cloud you're about to deploy. Store them in a [DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/) instead, such as an S3 bucket:

```bash
pulumi login s3://<your-state-bucket>
```

Both stages use the same stack name. This guide uses `prod`.

## Deploy each stage

Deploy the stages in order. For each one, create a project directory, copy in the program for your language, then run the commands shown.

```bash
export AWS_REGION=us-west-2
```

### Stage 1: Database

This stage creates the Aurora MySQL cluster and its instances, a subnet group, and a security group for the database. Stage 2 adds the rule that lets the API reach it.

{{< example-program path="self-hosted-ecs-01-database" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set vpcId vpc-0123456789abcdef0
pulumi config set --path 'dbSubnetIds[0]' subnet-0aaaaaaaaaaaaaaaa
pulumi config set --path 'dbSubnetIds[1]' subnet-0bbbbbbbbbbbbbbbb
pulumi up
```

| Setting | Default | Description |
|---|---|---|
| `dbInstanceType` | `db.r6g.large` | Instance class of the database instances. |
| `dbInstanceCount` | `2` | Number of database instances: one writer, the rest readers. The YAML program always creates two. |

### Stage 2: Pulumi Cloud

This stage creates the S3 buckets, the KMS key, the secret, the IAM roles, the load balancer, the ECS cluster and services, and the DNS records.

{{< example-program path="self-hosted-ecs-02-application" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set vpcId vpc-0123456789abcdef0
pulumi config set --path 'publicSubnetIds[0]' subnet-0cccccccccccccccc
pulumi config set --path 'publicSubnetIds[1]' subnet-0dddddddddddddddd
pulumi config set --path 'privateSubnetIds[0]' subnet-0aaaaaaaaaaaaaaaa
pulumi config set --path 'privateSubnetIds[1]' subnet-0bbbbbbbbbbbbbbbb
pulumi config set acmCertificateArn arn:aws:acm:$AWS_REGION:123456789012:certificate/<id>
pulumi config set hostedZoneId Z0123456789ABCDEFGHIJ
pulumi config set apiDomain api.pulumi.example.com
pulumi config set consoleDomain app.pulumi.example.com
pulumi config set imageTag <version>
pulumi config set --secret licenseKey '<your license key>'
pulumi up
```

Pin `imageTag` to a released version of the `pulumi/service` and `pulumi/console` images rather than `latest`, so upgrades happen only when you choose.

| Setting | Required | Description |
|---|---|---|
| `vpcId`, `publicSubnetIds`, `privateSubnetIds` | Yes | Your VPC and the subnets for the load balancer and the tasks. |
| `acmCertificateArn` | Yes | ACM certificate covering both domains. |
| `hostedZoneId` | Yes | Route 53 hosted zone the DNS records go in. |
| `apiDomain`, `consoleDomain` | Yes | DNS names of the API and the console. |
| `imageTag` | Yes | Version of the Pulumi Cloud container images. |
| `licenseKey` | Yes | Your self-hosted license key. Set it as a secret. |
| `apiDesiredCount`, `consoleDesiredCount` | No | Number of tasks for each service. Both default to `2`. |
| `samlSsoEnabled` | No | Set to `true` to enable SAML SSO. |

To send email, add the `SMTP_SERVER`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_GENERIC_SENDER` variables to the API container's environment. Store the password in the Secrets Manager secret and reference it under `secrets`, as the program does for the license key.

## Verify the installation

When stage 2 completes, it prints the service and console URLs:

```bash
pulumi stack output consoleUrl
```

The first API task runs the database migrations before it starts, so the services can take several minutes to become healthy. Watch their progress in the ECS console or with `aws ecs describe-services`. When both are running:

1. Check that the API responds: `curl https://api.pulumi.example.com/api/status`.
1. Open the console URL and create the first user account.
1. Point the Pulumi CLI at your installation: `pulumi login https://api.pulumi.example.com`.

To configure SSO, see [SAML SSO for self-hosted Pulumi Cloud](/docs/administration/self-hosting/saml-sso/). To run Pulumi Deployments, set up [customer-managed deployment runners](/docs/administration/guides/customer-managed-runners/).

## Manage the installation

Run these updates from the project directory of the stage you're changing, logged in to the same DIY backend you installed with.

### Upgrade Pulumi Cloud

From the stage 2 directory:

```bash
pulumi config set imageTag <new-version>
pulumi up
```

ECS starts tasks from the new task definitions and drains the old ones. Each new API task applies any database migrations before the API starts.

### Back up data

Aurora keeps automated backups for seven days and takes a final snapshot if the cluster is deleted. To protect the S3 buckets too, turn on [S3 Versioning](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html) or [AWS Backup](https://docs.aws.amazon.com/aws-backup/latest/devguide/s3-backups.html) for them.

## Troubleshooting

* **API tasks stop with the migration container failed.** Read the `migration` log stream in the `pulumi-selfhosted` log group. A connection timeout usually means the private subnets can't reach the database subnets.
* **Tasks fail with `ResourceInitializationError`.** The tasks can't pull images or read the secret. Check that the private subnets have outbound internet access through a NAT gateway.
* **The load balancer returns 404.** The request's host name doesn't match `apiDomain` or `consoleDomain`. Check the DNS records and the domains you configured.
