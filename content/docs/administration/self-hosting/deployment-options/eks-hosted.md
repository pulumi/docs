---
title_tag: Deploy self-hosted Pulumi Cloud on Amazon EKS
meta_desc: Step-by-step instructions, with Pulumi programs in every supported language, for deploying self-hosted Pulumi Cloud on Amazon EKS.
title: EKS
h1: Deploy self-hosted Pulumi Cloud on Amazon EKS
menu:
  administration:
        name: EKS
        parent: administration-security-compliance-self-hosted-deployment-options
        weight: 3
        identifier: administration-security-compliance-self-hosted-deployment-options-eks
aliases:
  - /docs/guides/self-hosted/eks-hosted/
  - /docs/pulumi-cloud/self-hosted/deployment-options/eks-hosted/
  - /docs/pulumi-cloud/admin/self-hosted/deployment-options/eks-hosted/
pulumi_cloud_feature: self-hosting
---

This guide deploys self-hosted Pulumi Cloud on Amazon Elastic Kubernetes Service (EKS) inside a VPC you already run. You deploy it with Pulumi itself: the installation is a set of Pulumi projects, one per stage, and each stage reads the outputs of the stages before it through [stack references](/docs/iac/concepts/stacks/#stackreferences).

The programs on this page are based on the [EKS installer](https://github.com/pulumi/pulumi-self-hosted-installers/tree/master/eks-hosted) in the `pulumi-self-hosted-installers` repository, and are available in every Pulumi language.

## Architecture

![Architecture of self-hosted Pulumi Cloud on Amazon EKS, showing the load balancers, what runs on each node group, and the connections to Aurora MySQL and Amazon S3](/images/docs/administration/self-hosting/eks-architecture.svg)

The installation creates the following:

* **Amazon EKS**: a cluster with two managed node groups. The standard group runs cluster services and OpenSearch, and a dedicated, tainted group runs only the Pulumi Cloud API and console, so that OpenSearch and the cluster services can't compete with them for resources.
* **Application Load Balancer (ALB)**: the AWS Load Balancer Controller provisions one internet-facing ALB per ingress, terminating TLS.
* **AWS Certificate Manager (ACM)**: a wildcard certificate for the Pulumi Cloud domain, validated through Route 53.
* **Amazon Route 53**: `api` and `app` records pointing at the load balancers.
* **Amazon Aurora MySQL**: the Pulumi Cloud database.
* **Amazon S3**: buckets for checkpoints, policy packs, engine events, and Pulumi ESC.
* **OpenSearch**: search for Pulumi Cloud resources, running in the cluster.

{{% notes type="info" %}}
The stages in this guide don't create the optional runner node group. To run [workflow runners](/docs/administration/guides/customer-managed-runners/) in this cluster, add a separate node group for them, so that their jobs don't compete with Pulumi Cloud or OpenSearch for resources. Give it its own IAM role with only the permissions its nodes need, instead of reusing the node role from stage 1. You can also run the runners outside this cluster, as long as they can reach the API.
{{% /notes %}}

## Prerequisites

Before you start, you need:

* An AWS account, and credentials with permission to create IAM, EKS, EC2, RDS, S3, ACM, and Route 53 resources.
* An existing VPC with at least two public subnets and two private subnets in different Availability Zones. The private subnets need outbound internet access, for example through a NAT gateway, so nodes can pull container images.
* A public Route 53 hosted zone for the domain Pulumi Cloud will use.
* A Pulumi Cloud self-hosted license key. [Contact Pulumi](/contact/?form=sales) if you don't have one.
* Either an AWS KMS key for Pulumi Cloud to encrypt secrets with, or a 32-byte encryption key you generate yourself.
* The [Pulumi CLI](/docs/install/), `kubectl`, and the toolchain for the language you choose.

### Choose a backend for the installer

The installer's own stacks can't live in the Pulumi Cloud you're about to deploy. Store them in a [DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/) instead, such as an S3 bucket:

```bash
pulumi login s3://<your-state-bucket>
```

Every stage uses the same stack name. This guide uses `prod`. With a DIY backend, stack references use the `organization` placeholder, so the programs reference each other as `organization/selfhosted-<stage>/prod`.

### Set a passphrase for the installer's secrets

A DIY backend encrypts each stack's secrets, such as the database password and your license key, with a [passphrase](/docs/iac/concepts/secrets/secrets-providers/#passphrase) you choose. Generate one, save it to a file only you can read, and point Pulumi at it:

```bash
(umask 077 && openssl rand -base64 32 > ~/.pulumi-selfhosted-passphrase)
export PULUMI_CONFIG_PASSPHRASE_FILE=~/.pulumi-selfhosted-passphrase
```

Set `PULUMI_CONFIG_PASSPHRASE_FILE` in every shell session where you work on the installation, including later upgrades.

{{% notes type="warning" %}}
Use the same passphrase for every stage. Later stages read secrets from earlier ones, and if the passphrase differs, Pulumi only warns that it's `eliding undecryptable secrets` and continues without the real values.

Store a copy of the passphrase somewhere safe, such as your team's password manager, and keep each stage's `Pulumi.prod.yaml` file. If you lose the passphrase, you can't recover the secrets in these stacks.
{{% /notes %}}

To avoid managing a passphrase, you can encrypt the secrets with an AWS KMS key instead. Pass the key to `pulumi stack init` in every stage with the [`--secrets-provider` option](/docs/iac/concepts/secrets/secrets-providers/#initializing-a-stack-with-a-secrets-provider).

## Deploy each stage

Deploy the stages in order. For each one, create a project directory, copy in the program for your language, then run the commands shown. Each program's `Pulumi.yaml` sets its project name, which the later stages rely on.

Set these values once for the shell session:

```bash
export AWS_REGION=us-west-2
export BASE_NAME=pulumiselfhost
```

`baseName` prefixes resource names. Keep it short and lowercase: S3 bucket names derive from it.

### Stage 1: IAM

This stage creates the IAM roles that the EKS control plane, the worker nodes, and the database monitor use, and the policies that the AWS Load Balancer Controller and OpenSearch need.

{{< example-program path="self-hosted-eks-01-iam" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set baseName $BASE_NAME
pulumi up
```

### Stage 2: Networking

This stage doesn't create any network resources. It records your existing VPC and subnets as stack outputs, so the later stages can read them.

{{< example-program path="self-hosted-eks-02-networking" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set eksClusterName ${BASE_NAME}-eks
pulumi config set vpcId vpc-0123456789abcdef0
pulumi config set --path 'publicSubnetIds[0]' subnet-0aaaaaaaaaaaaaaa1
pulumi config set --path 'publicSubnetIds[1]' subnet-0aaaaaaaaaaaaaaa2
pulumi config set --path 'privateSubnetIds[0]' subnet-0bbbbbbbbbbbbbbb1
pulumi config set --path 'privateSubnetIds[1]' subnet-0bbbbbbbbbbbbbbb2
pulumi up
```

Tag the subnets so the AWS Load Balancer Controller can find them: `kubernetes.io/role/elb=1` on the public subnets and `kubernetes.io/role/internal-elb=1` on the private subnets.

### Stage 3: EKS cluster

This stage creates the EKS cluster and its two managed node groups, with nodes in the private subnets. The nodes require IMDSv2.

{{< example-program path="self-hosted-eks-05-eks-cluster" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set baseName $BASE_NAME
pulumi up
```

| Setting | Default | Description |
|---|---|---|
| `clusterVersion` | `1.36` | Kubernetes version of the cluster. |
| `standardNodeGroupInstanceType` | `t3.xlarge` | Instance type of the standard node group. |
| `standardNodeGroupDesiredCapacity`, `standardNodeGroupMinSize`, `standardNodeGroupMaxSize` | `2`, `2`, `5` | Size of the standard node group. |
| `pulumiNodeGroupInstanceType` | `t3.xlarge` | Instance type of the Pulumi Cloud node group. |
| `pulumiNodeGroupDesiredCapacity`, `pulumiNodeGroupMinSize`, `pulumiNodeGroupMaxSize` | `3`, `3`, `5` | Size of the Pulumi Cloud node group. |
| `httpTokens` | `required` | Instance metadata token setting. `required` enforces IMDSv2. |
| `httpPutResponseHopLimit` | `2` | Instance metadata hop limit. |

Once the stage completes, save the kubeconfig so you can inspect the cluster:

```bash
pulumi stack output kubeconfig --show-secrets > kubeconfig.json
export KUBECONFIG=$PWD/kubeconfig.json
kubectl get nodes
```

### Stage 4: Cluster services

This stage installs the CoreDNS add-on and the AWS Load Balancer Controller, and creates the security group the load balancers use.

{{< example-program path="self-hosted-eks-10-cluster-svcs" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set baseName $BASE_NAME
pulumi up
```

### Stage 5: State and policy storage

This stage creates the S3 buckets for stack checkpoints, policy packs, and engine events. The buckets are protected, so `pulumi destroy` won't delete them.

{{< example-program path="self-hosted-eks-15-state-policies-mgmt" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set baseName $BASE_NAME
pulumi up
```

### Stage 6: Database

This stage creates an Aurora MySQL cluster in the private subnets, with a writer and read replicas, encrypted storage, and enhanced monitoring. The cluster is protected, and deleting it takes a final snapshot.

{{< example-program path="self-hosted-eks-20-database" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi up
```

| Setting | Default | Description |
|---|---|---|
| `dbInstanceType` | `db.r5.large` | Instance class of each database instance. |
| `dbReplicas` | `2` | Number of database instances. The YAML program always creates two. |

### Stage 7: Search

This stage creates the `pulumi-service` namespace and installs OpenSearch and OpenSearch Dashboards into it with Helm.

{{< example-program path="self-hosted-eks-25-insights" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set baseName $BASE_NAME
pulumi config set --secret opensearchPassword '<a strong password>'
pulumi up
```

### Stage 8: Pulumi ESC storage

This stage creates the S3 bucket that [Pulumi ESC](/docs/esc/) uses.

{{< example-program path="self-hosted-eks-30-esc" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set baseName $BASE_NAME
pulumi up
```

### Stage 9: Pulumi Cloud

This stage deploys the Pulumi Cloud API and console. It stores the license, database connection, and other settings as Kubernetes secrets, generates the SAML and OIDC signing keys, requests the ACM certificate, and creates the ingresses and DNS records.

{{< example-program path="self-hosted-eks-90-pulumi-service" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set aws:region $AWS_REGION
pulumi config set hostedZoneDomainName example.com
pulumi config set hostedZoneDomainSubdomain pulumi
pulumi config set imageTag <version>
pulumi config set --secret licenseKey '<your license key>'
pulumi config set awsKMSKeyArn arn:aws:kms:us-west-2:123456789012:key/<key-id>
pulumi up
```

To use your own encryption key instead of AWS KMS, set `encryptionKey` in place of `awsKMSKeyArn`. The YAML program supports only AWS KMS.

```bash
pulumi config set --secret encryptionKey "$(openssl rand -hex 16)"
```

Pin `imageTag` to a released version of the `pulumi/service` and `pulumi/console` images rather than `latest`, so upgrades happen only when you choose.

| Setting | Required | Description |
|---|---|---|
| `hostedZoneDomainName` | Yes | Name of the Route 53 hosted zone, such as `example.com`. |
| `hostedZoneDomainSubdomain` | Yes | Subdomain for Pulumi Cloud. The API is served at `api.<subdomain>.<domain>` and the console at `app.<subdomain>.<domain>`. |
| `imageTag` | Yes | Version of the Pulumi Cloud container images. |
| `licenseKey` | Yes | Your self-hosted license key. Set it as a secret. |
| `awsKMSKeyArn` or `encryptionKey` | Yes, one of them | Key Pulumi Cloud encrypts secrets with. |
| `apiReplicas`, `consoleReplicas` | No | Replica counts. Both default to `2`. |
| `smtpServer`, `smtpUsername`, `smtpPassword`, `smtpGenericSender` | No | SMTP server for email invitations and notifications. |
| `recaptchaSiteKey`, `recaptchaSecretKey` | No | reCAPTCHA keys for the sign-up and password reset pages. |
| `samlSsoEnabled` | No | Set to `true` to enable SAML SSO. |
| `consoleHideEmailLogin`, `consoleHideEmailSignup` | No | Set to `true` to hide email sign-in or sign-up, for example once SSO is configured. |
| `github_oauth_endpoint`, `github_oauth_id`, `github_oauth_secret` | No | GitHub OAuth app for GitHub sign-in. |
| `agGridLicenseKey` | No | AG Grid license key for the console's data grids. |

## Verify the installation

When stage 9 completes, it prints the service and console URLs:

```bash
pulumi stack output consoleUrl
```

The certificate and DNS records can take a few minutes to propagate. Then:

1. Check that the API and console pods are running on the Pulumi Cloud node group. The nodes in the `NODE` column of the first command should all appear in the output of the second:

    ```bash
    kubectl get pods -n pulumi-service -l 'app in (pulumi-api, pulumi-console)' -o wide
    kubectl get nodes -l self-hosted-pulumi=true
    ```

1. Check that the API responds: `curl https://api.<subdomain>.<domain>/api/status`.
1. Open the console URL and create the first user account.
1. Point the Pulumi CLI at your installation: `pulumi login https://api.<subdomain>.<domain>`.

To configure SSO, see [SAML SSO for self-hosted Pulumi Cloud](/docs/administration/self-hosting/saml-sso/). To run Pulumi Deployments, set up [customer-managed deployment runners](/docs/administration/guides/customer-managed-runners/).

## Manage the installation

Run these updates from the project directory of the stage you're changing, logged in to the same DIY backend you installed with, and with the same passphrase set.

### Upgrade Pulumi Cloud

From the stage 9 directory:

```bash
pulumi config set imageTag <new-version>
pulumi up
```

The API pod's init container applies any database migrations before the new version starts.

### Upgrade Kubernetes

From the stage 3 directory:

```bash
pulumi config set clusterVersion <version>
pulumi up
```

{{% notes type="info" %}}
EKS upgrades one Kubernetes minor version at a time. To move from 1.34 to 1.36, upgrade to 1.35, wait for it to complete, and then upgrade to 1.36.
{{% /notes %}}

Upgrading the cluster doesn't upgrade the CoreDNS add-on. After each upgrade, look up the [CoreDNS version for your Kubernetes version](https://docs.aws.amazon.com/eks/latest/userguide/managing-coredns.html) and update the add-on, still from the stage 3 directory:

```bash
aws eks update-addon \
  --region $AWS_REGION \
  --cluster-name "$(pulumi stack output clusterName)" \
  --addon-name coredns \
  --addon-version <coredns-version> \
  --resolve-conflicts PRESERVE
```

### Renew the SAML certificate

Stage 9 generates the self-signed certificate that the API uses for SAML SSO. It's valid for one year, and `pulumi up` renews it only if it has already expired. If you use SAML SSO, renew it before then. To check when it expires, run this from the stage 9 directory:

```bash
pulumi stack export | jq -r '.deployment.resources[] | select(.type == "tls:index/selfSignedCert:SelfSignedCert") | .outputs.validityEndTime'
```

To renew it for another year:

```bash
pulumi up --replace '**tls:index/selfSignedCert:SelfSignedCert**'
```

The private key stays the same. The API pods restart to load the new certificate. If you uploaded the old certificate to your identity provider, replace it there too.

### Back up data

Aurora takes automated backups. The service also keeps previous versions of stack checkpoints. To back up the S3 buckets too, add them to an AWS Backup plan. The bucket names are outputs of stages 5 and 8:

```bash
pulumi stack output checkpointsS3BucketName
```

## Troubleshooting

* **The ingress has no address.** Check the AWS Load Balancer Controller logs with `kubectl logs -n kube-system deployment/aws-load-balancer-controller`. A missing subnet tag is the most common cause.
* **The API or console pods stay `Pending`.** They run only on the Pulumi Cloud node group, so they wait if it has no room. Check the reason with `kubectl describe pod -n pulumi-service <pod-name>`, then increase `pulumiNodeGroupDesiredCapacity` in stage 3 if the group is full.
* **The API pod stays in `Init`.** The migration container can't reach the database. Check that the node security group can reach the Aurora cluster on port 3306.
* **The certificate stays pending.** Check that the hosted zone is public and that the domain's name servers point at it.
