---
title_tag: Deploy self-hosted Pulumi Cloud on Google GKE
meta_desc: Step-by-step instructions, with Pulumi programs in every supported language, for deploying self-hosted Pulumi Cloud on Google Kubernetes Engine.
title: GKE
h1: Deploy self-hosted Pulumi Cloud on Google GKE
menu:
  administration:
        name: GKE
        parent: administration-security-compliance-self-hosted-deployment-options
        weight: 5
        identifier: administration-security-compliance-self-hosted-deployment-options-gke
aliases:
  - /docs/guides/self-hosted/gke-hosted/
  - /docs/pulumi-cloud/self-hosted/deployment-options/gke-hosted/
  - /docs/pulumi-cloud/admin/self-hosted/deployment-options/gke-hosted/
pulumi_cloud_feature: self-hosting
---

This guide deploys self-hosted Pulumi Cloud on a Google Kubernetes Engine (GKE) Autopilot cluster inside a VPC network you already run. You deploy it with Pulumi itself: the installation is three Pulumi projects, and each one reads the outputs of the ones before it through [stack references](/docs/iac/concepts/stacks/#stackreferences).

The programs on this page are based on the [GKE installer](https://github.com/pulumi/pulumi-self-hosted-installers/tree/master/gke-hosted) in the `pulumi-self-hosted-installers` repository, and are available in every Pulumi language.

## Architecture

![Architecture of self-hosted Pulumi Cloud on Google GKE](/images/docs/administration/self-hosting/gke-architecture.svg)

The installation creates the following:

* **GKE Autopilot**: a regional cluster running the NGINX ingress controller.
* **Cloud Load Balancing**: a static external IP address in front of the ingress controller.
* **Cloud SQL for MySQL**: a regional instance reachable only on its private IP address.
* **Cloud Storage**: buckets for checkpoints, policy packs, and Pulumi ESC, which the service reaches through the Cloud Storage XML API with an HMAC key.
* **Service account**: the identity the HMAC key belongs to, with access to the three buckets.

Pulumi Cloud encrypts secrets with a key it stores in a Kubernetes secret. Stage 3 generates the key and protects it, so `pulumi destroy` won't delete it.

## Prerequisites

Before you start, you need:

* A Google Cloud project with the Compute Engine, Kubernetes Engine, Cloud SQL Admin, and Service Networking APIs enabled.
* An existing VPC network with:
  * a subnet in your region for the cluster, and
  * [private services access](https://cloud.google.com/vpc/docs/configure-private-services-access) configured, so Cloud SQL can get a private IP address.
* Two DNS names for Pulumi Cloud, such as `api.pulumi.example.com` and `app.pulumi.example.com`, and a TLS certificate and key that cover both.
* A Pulumi Cloud self-hosted license key. [Contact Pulumi](/contact/?form=sales) if you don't have one.
* The [Pulumi CLI](/docs/install/), the `gcloud` CLI signed in with `gcloud auth application-default login`, `kubectl`, the `gke-gcloud-auth-plugin`, and the toolchain for the language you choose.

### Choose a backend for the installer

The installer's own stacks can't live in the Pulumi Cloud you're about to deploy. Store them in a [DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/) instead, such as a Cloud Storage bucket:

```bash
pulumi login gs://<your-state-bucket>
```

Every stage uses the same stack name. This guide uses `prod`.

## Deploy each stage

Deploy the stages in order. For each one, create a project directory, copy in the program for your language, then run the commands shown.

```bash
export GCP_PROJECT=<your-project-id>
export GCP_REGION=us-central1
```

### Stage 1: Infrastructure

This stage creates the Cloud Storage buckets, the service account and its HMAC key, and the Cloud SQL instance, user, and `pulumi` database.

{{< example-program path="self-hosted-gke-01-infrastructure" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set gcp:project $GCP_PROJECT
pulumi config set gcp:region $GCP_REGION
pulumi config set networkId projects/$GCP_PROJECT/global/networks/<network-name>
pulumi up
```

| Setting | Default | Description |
|---|---|---|
| `dbInstanceType` | `db-custom-2-7680` | Machine type of the Cloud SQL instance. |
| `dbUser` | `pulumiadmin` | Name of the database user. |

### Stage 2: Kubernetes

This stage creates the GKE Autopilot cluster in your subnet, a static external IP address, and the NGINX ingress controller.

{{< example-program path="self-hosted-gke-02-kubernetes" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set gcp:project $GCP_PROJECT
pulumi config set gcp:region $GCP_REGION
pulumi config set networkName <network-name>
pulumi config set subnetworkName <subnet-name>
pulumi up
```

The HCL program reads the region from a `region` setting rather than `gcp:region`, so for HCL also run `pulumi config set region $GCP_REGION`.

| Setting | Default | Description |
|---|---|---|
| `releaseChannel` | `REGULAR` | GKE release channel the cluster follows. |

Once the stage completes, point your DNS names at the ingress address:

```bash
pulumi stack output ingressAddress
```

Create an `A` record for each of the API and console domains with that address. To inspect the cluster, save the kubeconfig:

```bash
pulumi stack output kubeconfig --show-secrets > kubeconfig.yaml
export KUBECONFIG=$PWD/kubeconfig.yaml
kubectl get nodes
```

### Stage 3: Pulumi Cloud

This stage deploys the Pulumi Cloud API and console into the `pulumi-service` namespace. It stores the license, database connection, storage credentials, and your TLS certificate as Kubernetes secrets, and generates the encryption, SAML, and OIDC signing keys.

{{< example-program path="self-hosted-gke-03-application" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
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
| `imageTag` | Yes | Version of the Pulumi Cloud container images. |
| `licenseKey` | Yes | Your self-hosted license key. Set it as a secret. |
| `apiDomain`, `consoleDomain` | Yes | DNS names of the API and the console. |
| `tlsCert`, `tlsKey` | Yes | PEM-encoded certificate and private key covering both domains. Set them as secrets. |
| `apiReplicas`, `consoleReplicas` | No | Replica counts. Both default to `2`. |
| `smtpServer`, `smtpUsername`, `smtpPassword`, `smtpFromAddress` | No | SMTP server for email invitations and notifications. |
| `recaptchaSiteKey`, `recaptchaSecretKey` | No | reCAPTCHA keys for the sign-up and password reset pages. |
| `samlSsoEnabled` | No | Set to `true` to enable SAML SSO. |
| `ingressAllowList` | No | Comma-separated CIDR ranges allowed to reach the ingress. The YAML program doesn't support it. |
| `agGridLicenseKey` | No | AG Grid license key for the console's data grids. |

## Verify the installation

When stage 3 completes, it prints the service and console URLs:

```bash
pulumi stack output consoleUrl
```

1. Check that the API responds: `curl https://api.pulumi.example.com/api/status`.
1. Open the console URL and create the first user account.
1. Point the Pulumi CLI at your installation: `pulumi login https://api.pulumi.example.com`.

To configure SSO, see [SAML SSO for self-hosted Pulumi Cloud](/docs/administration/self-hosting/saml-sso/). To run Pulumi Deployments, set up [customer-managed deployment runners](/docs/administration/guides/customer-managed-runners/).

## Manage the installation

Run these updates from the project directory of the stage you're changing, logged in to the same DIY backend you installed with.

### Upgrade Pulumi Cloud

From the stage 3 directory:

```bash
pulumi config set imageTag <new-version>
pulumi up
```

The API pod's init container applies any database migrations before the new version starts.

### Renew the TLS certificate

From the stage 3 directory, set the new certificate and key, then run `pulumi up`:

```bash
cat tls.crt | pulumi config set --secret tlsCert
cat tls.key | pulumi config set --secret tlsKey
pulumi up
```

### Upgrade Kubernetes

GKE upgrades Autopilot clusters automatically, following the release channel you chose in stage 2. To follow a different channel, set `releaseChannel` in the stage 2 directory and run `pulumi up`.

### Back up data

Cloud SQL takes a daily backup and keeps binary logs for point-in-time recovery. To protect the Cloud Storage buckets too, turn on [Object Versioning](https://cloud.google.com/storage/docs/object-versioning) or [Backup and DR](https://cloud.google.com/backup-disaster-recovery/docs) for them.

{{% notes type="warning" %}}
Back up the `pulumilocalkeys` secret in the `pulumi-service` namespace. Pulumi Cloud encrypts stack secrets with it; without it, you can't decrypt them.
{{% /notes %}}

## Troubleshooting

* **Cloud SQL creation fails with a network error.** Private services access isn't configured on the network. Allocate an IP range and create the service networking connection, then run `pulumi up` again.
* **The API pod stays in `Init`.** The migration container can't reach the database. Check that the cluster's subnet is in the network you passed as `networkId` in stage 1.
* **The ingress has no external address.** Check the ingress controller's service with `kubectl get svc -n ingress-nginx`. The static IP address must be in the same region as the cluster.
