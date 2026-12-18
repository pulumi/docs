terraform {
  required_providers {
    azure-native = {
      source = "pulumi/azure-native"
    }
    kubernetes = {
      source = "pulumi/kubernetes"
    }
  }
}

variable "baseName" {
  type = string
}

variable "azureDnsZoneName" {
  type = string
}

variable "azureDnsZoneResourceGroupName" {
  type = string
}

variable "kubernetesVersion" {
  type    = string
  default = "1.32"
}

variable "nodeCount" {
  type    = number
  default = 2
}

variable "nodeVmSize" {
  type    = string
  default = "Standard_DS3_v2"
}

variable "subdomain" {
  type    = string
  default = "pulumi"
}

resource "pulumi_stack_reference" "infra" {
  name = "${pulumi.organization}/selfhosted-aks-01-infrastructure/${pulumi.stack}"
}

locals {
  infra = pulumi_stack_reference.infra.outputs
  tags = {
    project = pulumi.project
    stack   = pulumi.stack
  }
}

resource "tls_private_key" "ssh" {
  algorithm = "RSA"
  rsa_bits  = 4096
}

resource "azure-native_containerservice_managedcluster" "aks" {
  resourceGroupName = local.infra["resourceGroupName"]
  dnsPrefix         = var.baseName
  kubernetesVersion = var.kubernetesVersion
  nodeResourceGroup = "${var.baseName}-aks-nodes-rg"
  enableRBAC        = true
  servicePrincipalProfile = {
    clientId = local.infra["adApplicationId"]
    secret   = local.infra["adApplicationSecret"]
  }
  aadProfile = {
    managed             = true
    adminGroupObjectIDs = [local.infra["adGroupId"]]
  }
  agentPoolProfiles = [{
    name         = "agentpool"
    mode         = "System"
    count        = var.nodeCount
    vmSize       = var.nodeVmSize
    osType       = "Linux"
    osDiskSizeGB = 30
    type         = "VirtualMachineScaleSets"
    vnetSubnetID = local.infra["aksSubnet"]
  }]
  linuxProfile = {
    adminUsername = "adminpulumi"
    ssh = {
      publicKeys = [{ keyData = tls_private_key.ssh.public_key_openssh }]
    }
  }
  networkProfile    = { networkPlugin = "azure" }
  oidcIssuerProfile = { enabled = true }
  securityProfile = {
    workloadIdentity = { enabled = true }
  }
  tags = local.tags

  pulumi {
    protect = true
  }
}

data "azure-native_containerservice_listmanagedclusteradmincredentials" "creds" {
  resourceGroupName = local.infra["resourceGroupName"]
  resourceName      = azure-native_containerservice_managedcluster.aks.name
}

locals {
  kubeconfig = sensitive(base64decode(data.azure-native_containerservice_listmanagedclusteradmincredentials.creds.kubeconfigs[0].value))
}

resource "azure-native_network_publicipaddress" "ingress" {
  resourceGroupName        = azure-native_containerservice_managedcluster.aks.nodeResourceGroup
  publicIPAllocationMethod = "Static"
  sku                      = { name = "Standard" }
  tags                     = local.tags
}

provider "kubernetes" {
  kubeconfig         = local.kubeconfig
  delete_unreachable = true
}

resource "kubernetes_core_v1_namespace" "ingress" {
  metadata = { name = "ingress-nginx" }
}

resource "kubernetes_helm_sh_v3_release" "ingress_nginx" {
  chart          = "ingress-nginx"
  version        = "4.6.1"
  repositoryOpts = { repo = "https://kubernetes.github.io/ingress-nginx" }
  namespace      = kubernetes_core_v1_namespace.ingress.metadata.name
  values = {
    controller = {
      replicaCount = 2
      nodeSelector = { "kubernetes.io/os" = "linux" }
      service = {
        externalTrafficPolicy = "Local"
        loadBalancerIP        = azure-native_network_publicipaddress.ingress.ipAddress
      }
    }
  }
}

resource "kubernetes_core_v1_namespace" "cert_manager" {
  metadata = { name = "cert-manager" }
}

resource "kubernetes_helm_sh_v3_release" "cert_manager" {
  name           = "cert-manager"
  chart          = "cert-manager"
  version        = "1.12.1"
  repositoryOpts = { repo = "https://charts.jetstack.io" }
  namespace      = kubernetes_core_v1_namespace.cert_manager.metadata.name
  values = {
    installCRDs    = true
    podLabels      = { "azure.workload.identity/use" = "true" }
    serviceAccount = { labels = { "azure.workload.identity/use" = "true" } }
  }
}

data "azure-native_dns_getzone" "zone" {
  zoneName          = var.azureDnsZoneName
  resourceGroupName = var.azureDnsZoneResourceGroupName
}

resource "azure-native_managedidentity_userassignedidentity" "cert_manager" {
  resourceGroupName = local.infra["resourceGroupName"]
  tags              = local.tags
}

resource "azure-native_authorization_roleassignment" "dns_zone_contributor" {
  roleDefinitionId = "/providers/Microsoft.Authorization/roleDefinitions/befefa01-2a29-4197-83a8-272ff33ce314"
  scope            = data.azure-native_dns_getzone.zone.id
  principalId      = azure-native_managedidentity_userassignedidentity.cert_manager.principalId
  principalType    = "ServicePrincipal"
}

resource "azure-native_managedidentity_federatedidentitycredential" "cert_manager" {
  resourceGroupName = local.infra["resourceGroupName"]
  resourceName      = azure-native_managedidentity_userassignedidentity.cert_manager.name
  issuer            = azure-native_containerservice_managedcluster.aks.oidcIssuerProfile.issuerURL
  subject           = "system:serviceaccount:cert-manager:cert-manager"
  audiences         = ["api://AzureADTokenExchange"]
}

resource "azure-native_dns_recordset" "hosts" {
  for_each              = toset(["api", "app"])
  resourceGroupName     = var.azureDnsZoneResourceGroupName
  zoneName              = var.azureDnsZoneName
  relativeRecordSetName = "${each.key}.${var.subdomain}"
  recordType            = "A"
  ttl                   = 300
  aRecords              = [{ ipv4Address = azure-native_network_publicipaddress.ingress.ipAddress }]
}

output "kubeconfig" {
  value     = local.kubeconfig
  sensitive = true
}

output "ingressIp" {
  value = azure-native_network_publicipaddress.ingress.ipAddress
}

output "managedClientId" {
  value = azure-native_managedidentity_userassignedidentity.cert_manager.clientId
}

output "azureDnsZone" {
  value = var.azureDnsZoneName
}

output "azureDnsZoneResourceGroup" {
  value = var.azureDnsZoneResourceGroupName
}

output "apiDomain" {
  value = "api.${var.subdomain}.${var.azureDnsZoneName}"
}

output "consoleDomain" {
  value = "app.${var.subdomain}.${var.azureDnsZoneName}"
}
