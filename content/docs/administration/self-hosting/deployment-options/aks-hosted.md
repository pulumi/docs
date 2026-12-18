---
title_tag: Deploy self-hosted Pulumi Cloud on Azure AKS
meta_desc: Step-by-step instructions, with Pulumi programs in every supported language, for deploying self-hosted Pulumi Cloud on Azure Kubernetes Service.
title: AKS
h1: Deploy self-hosted Pulumi Cloud on Azure AKS
menu:
  administration:
        name: AKS
        parent: administration-security-compliance-self-hosted-deployment-options
        weight: 4
        identifier: administration-security-compliance-self-hosted-deployment-options-aks
aliases:
  - /docs/guides/self-hosted/aks-hosted/
  - /docs/pulumi-cloud/self-hosted/deployment-options/aks-hosted/
  - /docs/pulumi-cloud/admin/self-hosted/deployment-options/aks-hosted/
pulumi_cloud_feature: self-hosting
---

This guide deploys self-hosted Pulumi Cloud on Azure Kubernetes Service (AKS) inside a virtual network you already run. You deploy it with Pulumi itself: the installation is three Pulumi projects, and each one reads the outputs of the ones before it through [stack references](/docs/iac/concepts/stacks/#stackreferences).

The programs on this page are based on the [AKS installer](https://github.com/pulumi/pulumi-self-hosted-installers/tree/master/aks-hosted) in the `pulumi-self-hosted-installers` repository, and are available in every Pulumi language.

## Architecture

![Architecture of self-hosted Pulumi Cloud on Azure AKS](/images/docs/administration/self-hosting/aks-architecture.svg)

The installation creates the following:

* **AKS**: a cluster with workload identity enabled, running the NGINX ingress controller and cert-manager.
* **Azure Load Balancer**: a static public IP address in front of the ingress controller.
* **Let's Encrypt certificates**: cert-manager requests them and validates them through your Azure DNS zone.
* **Azure DNS**: `api` and `app` records pointing at the load balancer.
* **Azure Database for MySQL**: a flexible server in a delegated subnet, reachable only through a private DNS zone.
* **Azure Blob Storage**: containers for checkpoints, policy packs, and Pulumi ESC.
* **Azure Key Vault**: the key Pulumi Cloud encrypts secrets with.
* **Microsoft Entra ID**: an application and service principal for the cluster and the service, and an admin group for cluster access.

## Prerequisites

Before you start, you need:

* An Azure subscription, and an account that can create resource groups, role assignments, and Microsoft Entra ID applications and groups.
* An existing virtual network with two subnets:
  * a subnet for the AKS nodes, and
  * a subnet of at least `/28` delegated to `Microsoft.DBforMySQL/flexibleServers`.
* A public Azure DNS zone for the domain Pulumi Cloud will use.
* A Pulumi Cloud self-hosted license key. [Contact Pulumi](/contact/?form=sales) if you don't have one.
* An email address for Let's Encrypt expiry notices.
* The [Pulumi CLI](/docs/install/), the Azure CLI signed in with `az login`, `kubectl`, and the toolchain for the language you choose.

### Choose a backend for the installer

The installer's own stacks can't live in the Pulumi Cloud you're about to deploy. Store them in a [DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/) instead, such as an Azure Blob Storage container:

```bash
export AZURE_STORAGE_ACCOUNT=<your-state-account>
pulumi login azblob://<your-state-container>
```

Every stage uses the same stack name. This guide uses `prod`.

## Deploy each stage

Deploy the stages in order. For each one, create a project directory, copy in the program for your language, then run the commands shown.

```bash
export AZURE_LOCATION=westus2
export BASE_NAME=pulumiselfhost
```

### Stage 1: Infrastructure

This stage creates the resource group, the Microsoft Entra ID application, the storage account, the MySQL server, and the Key Vault. It grants the service principal Network Contributor on your virtual network, so AKS can place nodes in your subnet.

{{< example-program path="self-hosted-aks-01-infrastructure" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set azure-native:location $AZURE_LOCATION
pulumi config set baseName $BASE_NAME
pulumi config set vnetId /subscriptions/<sub-id>/resourceGroups/<rg>/providers/Microsoft.Network/virtualNetworks/<vnet>
pulumi config set aksSubnetId <vnet-id>/subnets/<aks-subnet>
pulumi config set dbSubnetId <vnet-id>/subnets/<mysql-subnet>
pulumi up
```

| Setting | Default | Description |
|---|---|---|
| `dbSkuName` | `Standard_D2ads_v5` | SKU of the MySQL flexible server. |

### Stage 2: Kubernetes

This stage creates the AKS cluster in your node subnet, a static public IP address, the NGINX ingress controller, and cert-manager. It creates a managed identity that cert-manager uses to answer Let's Encrypt DNS challenges in your zone, and the `api` and `app` DNS records.

{{< example-program path="self-hosted-aks-02-kubernetes" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set azure-native:location $AZURE_LOCATION
pulumi config set baseName $BASE_NAME
pulumi config set azureDnsZoneName example.com
pulumi config set azureDnsZoneResourceGroupName <dns-zone-resource-group>
pulumi config set subdomain pulumi
pulumi up
```

| Setting | Default | Description |
|---|---|---|
| `subdomain` | `pulumi` | Subdomain for Pulumi Cloud. The API is served at `api.<subdomain>.<zone>` and the console at `app.<subdomain>.<zone>`. |
| `kubernetesVersion` | `1.32` | Kubernetes version of the cluster. |
| `nodeCount` | `2` | Number of nodes. |
| `nodeVmSize` | `Standard_DS3_v2` | VM size of the nodes. |

Once the stage completes, save the kubeconfig so you can inspect the cluster:

```bash
pulumi stack output kubeconfig --show-secrets > kubeconfig.yaml
export KUBECONFIG=$PWD/kubeconfig.yaml
kubectl get nodes
```

### Stage 3: Pulumi Cloud

This stage deploys the Pulumi Cloud API and console into the `pulumi-service` namespace. It stores the license, database connection, and Azure credentials as Kubernetes secrets, generates the SAML and OIDC signing keys, and requests a certificate for both domains.

{{< example-program path="self-hosted-aks-03-application" languages="typescript,python,go,csharp,java,yaml,hcl" >}}

```bash
pulumi stack init prod
pulumi config set imageTag <version>
pulumi config set --secret licenseKey '<your license key>'
pulumi config set certManagerEmail admin@example.com
pulumi up
```

Pin `imageTag` to a released version of the `pulumi/service` and `pulumi/console` images rather than `latest`, so upgrades happen only when you choose.

| Setting | Required | Description |
|---|---|---|
| `imageTag` | Yes | Version of the Pulumi Cloud container images. |
| `licenseKey` | Yes | Your self-hosted license key. Set it as a secret. |
| `certManagerEmail` | Yes | Email address Let's Encrypt sends expiry notices to. |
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

cert-manager can take a few minutes to issue the certificate. Check its progress with `kubectl get certificate -n pulumi-service`. When it's ready:

1. Check that the API responds: `curl https://api.<subdomain>.<zone>/api/status`.
1. Open the console URL and create the first user account.
1. Point the Pulumi CLI at your installation: `pulumi login https://api.<subdomain>.<zone>`.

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

### Upgrade Kubernetes

From the stage 2 directory:

```bash
pulumi config set kubernetesVersion <version>
pulumi up
```

{{% notes type="info" %}}
AKS upgrades one Kubernetes minor version at a time. To move from 1.31 to 1.33, upgrade to 1.32, wait for it to complete, and then upgrade to 1.33.
{{% /notes %}}

### Back up data

Azure Database for MySQL keeps automated backups for seven days. The service also keeps previous versions of stack checkpoints. To protect the blob containers too, enable [operational backup for Azure Blobs](https://learn.microsoft.com/en-us/azure/backup/blob-backup-overview) on the storage account, whose name is a stage 1 output:

```bash
pulumi stack output storageAccountName
```

## Troubleshooting

* **The certificate stays pending.** Check the cert-manager logs with `kubectl logs -n cert-manager deployment/cert-manager`. A DNS challenge failure usually means the managed identity's role assignment on the DNS zone hasn't propagated yet; wait a few minutes.
* **The API pod stays in `Init`.** The migration container can't reach the database. Check that the virtual network link to the `pulumi.mysql.database.azure.com` private DNS zone exists and that the node subnet can reach the MySQL subnet.
* **Cluster creation fails with a subnet permission error.** The Network Contributor role assignment from stage 1 can take a few minutes to propagate. Run `pulumi up` again.
