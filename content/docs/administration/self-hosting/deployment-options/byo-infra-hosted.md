---
title_tag: Deploy self-hosted Pulumi Cloud on your own Kubernetes cluster
meta_desc: Deploy self-hosted Pulumi Cloud on your own Kubernetes cluster, MySQL server, and S3-compatible storage, with programs in every Pulumi language.
title: Kubernetes
h1: Deploy self-hosted Pulumi Cloud on your own Kubernetes cluster
menu:
  administration:
        name: Kubernetes
        parent: administration-security-compliance-self-hosted-deployment-options
        weight: 7
        identifier: administration-security-compliance-self-hosted-deployment-options-byo-infra-hosted
aliases:
  - /docs/guides/self-hosted/byo-infra-hosted/
  - /docs/pulumi-cloud/self-hosted/deployment-options/byo-infra-hosted/
  - /docs/pulumi-cloud/admin/self-hosted/deployment-options/byo-infra-hosted/
pulumi_cloud_feature: self-hosting
---

This guide deploys self-hosted Pulumi Cloud onto infrastructure you already run: any conformant Kubernetes cluster, a MySQL 8.0 server, and S3-compatible object storage. Use it for on-premises and air-gapped environments, or for a cloud whose managed services you've already set up. If you're starting from scratch on a public cloud, the [EKS](/docs/administration/self-hosting/deployment-options/eks-hosted/), [AKS](/docs/administration/self-hosting/deployment-options/aks-hosted/), and [GKE](/docs/administration/self-hosting/deployment-options/gke-hosted/) guides create those services for you.

You deploy it with Pulumi itself, in a single Pulumi project. The program on this page is based on the [bring-your-own-infrastructure installer](https://github.com/pulumi/pulumi-self-hosted-installers/tree/master/byo-infra) in the `pulumi-self-hosted-installers` repository, and is available in every Pulumi language. The installer splits the same work across three projects, two of which only pass configuration through.

## Architecture

![Architecture of self-hosted Pulumi Cloud on your own Kubernetes cluster](/images/docs/administration/self-hosting/kubernetes-architecture.svg)

The installation creates the following in your cluster:

* **The `pulumi-service` namespace**, holding the API and console deployments and their services.
* **An ingress** that routes the API and console domains to those services through the NGINX ingress controller, using your TLS certificate.
* **Kubernetes secrets** for the license, the database connection, the storage credentials, SMTP, and the generated encryption, SAML, and OIDC signing keys.

Pulumi Cloud encrypts stack secrets with a locally generated key, stored in the `pulumilocalkeys` secret.

## Prerequisites

Before you start, you need:

* A Kubernetes cluster you can administer, and its kubeconfig. Nodes need at least 4 vCPUs and 16 GB of memory available for the API and console pods.
* The [NGINX ingress controller](https://kubernetes.github.io/ingress-nginx/) installed in the cluster, with a load balancer or other external address. See [Install the ingress controller](#install-the-ingress-controller) if you don't have one.
* A MySQL 8.0 server reachable from the cluster, with at least 20 GB of SSD storage:
    * A database named `pulumi`.
    * A user with `ALL PRIVILEGES` on `pulumi.*` and `CREATE USER` on `*.*` `WITH GRANT OPTION`.
    * Inbound ICMP (ping) allowed from the cluster, which the migration container uses to check the server is up.
* S3-compatible object storage reachable from the cluster, with at least 200 GB of space, three buckets for checkpoints, policy packs, and service metadata, and an access key that can read and write them.
* Two DNS names for the API and the console, such as `api.pulumi.example.com` and `app.pulumi.example.com`, and a TLS certificate and private key that cover both.
* A Pulumi Cloud self-hosted license key. [Contact Pulumi](/contact/?form=sales) if you don't have one.
* The [Pulumi CLI](/docs/install/), `kubectl`, and the toolchain for the language you choose.

Create the database and user with statements like these, replacing the password:

```sql
CREATE DATABASE pulumi;
CREATE USER 'pulumi'@'%' IDENTIFIED BY '<password>';
GRANT ALL PRIVILEGES ON pulumi.* TO 'pulumi'@'%';
GRANT CREATE USER ON *.* TO 'pulumi'@'%' WITH GRANT OPTION;
```

### Install the ingress controller

If your cluster doesn't have the NGINX ingress controller, install it with Helm:

```bash
helm upgrade --install ingress-nginx ingress-nginx \
  --repo https://kubernetes.github.io/ingress-nginx \
  --namespace ingress-nginx --create-namespace
kubectl get svc -n ingress-nginx ingress-nginx-controller
```

Create an `A` record for each of the API and console domains with the controller's external address.

### Choose a backend for the installer

The installer's own stack can't live in the Pulumi Cloud you're about to deploy. Store it in a [DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/) instead, such as a bucket in your object storage or a local directory you back up:

```bash
pulumi login s3://<your-state-bucket>?endpoint=<storage-host>:<port>&s3ForcePathStyle=true
```

## Deploy Pulumi Cloud

Create a project directory, copy in the program for your language, then run the commands below.

{{< example-program path="self-hosted-kubernetes-application" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set --secret kubeconfig "$(cat kubeconfig.yaml)"
pulumi config set dbHost mysql.example.internal
pulumi config set dbLogin pulumi
pulumi config set --secret dbPassword '<database password>'
pulumi config set storageEndpoint storage.example.internal:9000
pulumi config set storageAccessKeyId <access key>
pulumi config set --secret storageSecretAccessKey '<secret key>'
pulumi config set checkpointBucketName pulumi-checkpoints
pulumi config set policyBucketName pulumi-policypacks
pulumi config set escBucketName pulumi-service-metadata
pulumi config set imageTag <version>
pulumi config set --secret licenseKey '<your license key>'
pulumi config set apiDomain api.pulumi.example.com
pulumi config set consoleDomain app.pulumi.example.com
cat tls.crt | pulumi config set --secret tlsCert
cat tls.key | pulumi config set --secret tlsKey
pulumi up
```

Pin `imageTag` to a released version of the `pulumi/service` and `pulumi/console` images rather than `latest`, so upgrades happen only when you choose.

| Setting | Required | Description |
|---|---|---|
| `kubeconfig` | Yes | Kubeconfig for the cluster. Set it as a secret. |
| `dbHost`, `dbLogin`, `dbPassword` | Yes | MySQL host name, user, and password. The program connects on port 3306. |
| `storageEndpoint` | Yes | Host and port of the S3-compatible API, such as `storage.example.internal:9000`. |
| `storageAccessKeyId`, `storageSecretAccessKey` | Yes | Access key for the buckets. Set the secret key as a secret. |
| `checkpointBucketName`, `policyBucketName`, `escBucketName` | Yes | Names of the checkpoint, policy pack, and service metadata buckets. |
| `imageTag` | Yes | Version of the Pulumi Cloud container images. |
| `licenseKey` | Yes | Your self-hosted license key. Set it as a secret. |
| `apiDomain`, `consoleDomain` | Yes | DNS names of the API and the console. |
| `tlsCert`, `tlsKey` | Yes | PEM-encoded certificate and private key covering both domains. Set them as secrets. |
| `apiReplicas`, `consoleReplicas` | No | Replica counts. Both default to `2`. |
| `smtpServer`, `smtpUsername`, `smtpPassword`, `smtpFromAddress` | No | SMTP server for email invitations and password resets. |
| `recaptchaSiteKey`, `recaptchaSecretKey` | No | reCAPTCHA keys for the sign-up and password reset pages. |
| `samlSsoEnabled` | No | Set to `true` to enable SAML SSO. |
| `ingressAllowList` | No | Comma-separated CIDR ranges allowed to reach the ingress. The YAML program doesn't support it. |
| `agGridLicenseKey` | No | AG Grid license key for the console's data grids. |

To use a self-signed certificate, the Pulumi CLI and your browsers must trust its certificate authority.

## Verify the installation

When the update completes, it prints the service and console URLs:

```bash
pulumi stack output consoleUrl
```

1. Check that the API responds: `curl https://api.pulumi.example.com/api/status`.
1. Open the console URL and create the first user account.
1. Point the Pulumi CLI at your installation: `pulumi login https://api.pulumi.example.com`.

To configure SSO, see [SAML SSO for self-hosted Pulumi Cloud](/docs/administration/self-hosting/saml-sso/). To run Pulumi Deployments, set up [customer-managed deployment runners](/docs/administration/guides/customer-managed-runners/).

## Manage the installation

Run these updates from the project directory, logged in to the same DIY backend you installed with.

### Upgrade Pulumi Cloud

```bash
pulumi config set imageTag <new-version>
pulumi up
```

The API pod's init container applies any database migrations before the new version starts.

### Renew the TLS certificate

Set the new certificate and key, then run `pulumi up`:

```bash
cat tls.crt | pulumi config set --secret tlsCert
cat tls.key | pulumi config set --secret tlsKey
pulumi up
```

### Back up data

Run MySQL in a redundant configuration with regular backups, and turn on versioning or replication for the buckets if your storage supports it.

{{% notes type="warning" %}}
Back up the `pulumilocalkeys` secret in the `pulumi-service` namespace. Pulumi Cloud encrypts stack secrets with it; without it, you can't decrypt them.
{{% /notes %}}

## Troubleshooting

* **The API pod stays in `Init`.** The migration container can't reach the database, or ICMP to the database host is blocked. Check both from a pod in the cluster.
* **The API logs show storage errors.** Check `storageEndpoint` and the bucket names. The program uses path-style requests, which most S3-compatible servers require.
* **The ingress has no address.** Check the controller's service with `kubectl get svc -n ingress-nginx`, and that the ingress uses the `nginx` class.
