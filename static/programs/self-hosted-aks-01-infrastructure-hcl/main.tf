terraform {
  required_providers {
    azure-native = {
      source = "pulumi/azure-native"
    }
  }
}

variable "baseName" {
  type = string
}

variable "vnetId" {
  type = string
}

variable "aksSubnetId" {
  type = string
}

variable "dbSubnetId" {
  type = string
}

variable "dbSkuName" {
  type    = string
  default = "Standard_D2ads_v5"
}

data "azure-native_authorization_getclientconfig" "client" {}

locals {
  tags = {
    project = pulumi.project
    stack   = pulumi.stack
  }
}

resource "azure-native_resources_resourcegroup" "main" {
  tags = local.tags

  pulumi {
    protect = true
  }
}

resource "azuread_application" "app" {
  display_name = "${var.baseName}-app"
}

resource "azuread_service_principal" "sp" {
  client_id = azuread_application.app.client_id
}

resource "azuread_service_principal_password" "sp" {
  service_principal_id = azuread_service_principal.sp.id
  end_date             = "2099-01-01T00:00:00Z"
}

resource "azuread_group" "admins" {
  display_name     = "${var.baseName}-admins"
  security_enabled = true
  mail_enabled     = false
  members          = [data.azure-native_authorization_getclientconfig.client.objectId, azuread_service_principal.sp.object_id]
}

resource "azure-native_authorization_roleassignment" "network_contributor" {
  roleDefinitionId = "/providers/Microsoft.Authorization/roleDefinitions/4d97b98b-1d4f-4787-a291-c67834d212e7"
  scope            = var.vnetId
  principalId      = azuread_service_principal.sp.object_id
  principalType    = "ServicePrincipal"
}

resource "azure-native_storage_storageaccount" "pulumi" {
  resourceGroupName = azure-native_resources_resourcegroup.main.name
  sku = {
    name = "Standard_LRS"
  }
  kind = "StorageV2"
  tags = local.tags

  pulumi {
    protect = true
  }
}

resource "azure-native_storage_blobcontainer" "containers" {
  for_each          = toset(["pulumicheckpoints", "pulumipolicypacks", "pulumiesc"])
  resourceGroupName = azure-native_resources_resourcegroup.main.name
  accountName       = azure-native_storage_storageaccount.pulumi.name

  pulumi {
    protect = true
  }
}

data "azure-native_storage_liststorageaccountkeys" "keys" {
  resourceGroupName = azure-native_resources_resourcegroup.main.name
  accountName       = azure-native_storage_storageaccount.pulumi.name
}

resource "azure-native_privatedns_privatezone" "mysql" {
  resourceGroupName = azure-native_resources_resourcegroup.main.name
  privateZoneName   = "pulumi.mysql.database.azure.com"
  location          = "global"
}

resource "azure-native_privatedns_virtualnetworklink" "mysql" {
  resourceGroupName   = azure-native_resources_resourcegroup.main.name
  privateZoneName     = azure-native_privatedns_privatezone.mysql.name
  registrationEnabled = false
  location            = "global"
  virtualNetwork = {
    id = var.vnetId
  }
}

resource "random_password" "db" {
  length  = 20
  special = true
}

resource "azure-native_dbformysql_server" "mysql" {
  resourceGroupName          = azure-native_resources_resourcegroup.main.name
  administratorLogin         = "pulumiadmin"
  administratorLoginPassword = random_password.db.result
  version                    = "8.0.21"
  sku = {
    name = var.dbSkuName
    tier = "GeneralPurpose"
  }
  storage = {
    storageSizeGB = 50
    autoGrow      = "Enabled"
  }
  backup = {
    backupRetentionDays = 7
    geoRedundantBackup  = "Disabled"
  }
  network = {
    delegatedSubnetResourceId = var.dbSubnetId
    privateDnsZoneResourceId  = azure-native_privatedns_privatezone.mysql.id
  }
  tags       = local.tags
  depends_on = [azure-native_privatedns_virtualnetworklink.mysql]

  pulumi {
    protect = true
  }
}

resource "azure-native_dbformysql_configuration" "settings" {
  for_each = {
    require_secure_transport           = "OFF"
    log_bin_trust_function_creators    = "ON"
    sql_generate_invisible_primary_key = "OFF"
  }
  resourceGroupName = azure-native_resources_resourcegroup.main.name
  serverName        = azure-native_dbformysql_server.mysql.name
  configurationName = each.key
  source            = "user-override"
  value             = each.value
}

resource "azure-native_dbformysql_database" "pulumi" {
  resourceGroupName = azure-native_resources_resourcegroup.main.name
  serverName        = azure-native_dbformysql_server.mysql.name
  databaseName      = "pulumi"

  pulumi {
    protect = true
  }
}

resource "azure-native_keyvault_vault" "pulumi" {
  resourceGroupName = azure-native_resources_resourcegroup.main.name
  properties = {
    tenantId = data.azure-native_authorization_getclientconfig.client.tenantId
    sku = {
      family = "A"
      name   = "standard"
    }
    enableSoftDelete = true
    accessPolicies = [{
      tenantId = data.azure-native_authorization_getclientconfig.client.tenantId
      objectId = azuread_service_principal.sp.object_id
      permissions = {
        keys    = ["Get", "List", "Create", "Decrypt", "Encrypt", "UnwrapKey", "WrapKey", "Sign", "Verify"]
        secrets = ["Get", "List", "Set"]
      }
    }]
  }
  tags = local.tags

  pulumi {
    protect = true
  }
}

resource "azure-native_keyvault_key" "pulumi" {
  resourceGroupName = azure-native_resources_resourcegroup.main.name
  vaultName         = azure-native_keyvault_vault.pulumi.name
  properties = {
    kty = "RSA"
  }
}

output "resourceGroupName" {
  value = azure-native_resources_resourcegroup.main.name
}

output "tenantId" {
  value = data.azure-native_authorization_getclientconfig.client.tenantId
}

output "subscriptionId" {
  value = data.azure-native_authorization_getclientconfig.client.subscriptionId
}

output "aksSubnet" {
  value = var.aksSubnetId
}

output "adGroupId" {
  value = azuread_group.admins.object_id
}

output "adApplicationId" {
  value = azuread_application.app.client_id
}

output "adApplicationSecret" {
  value     = azuread_service_principal_password.sp.value
  sensitive = true
}

output "storageAccountName" {
  value = azure-native_storage_storageaccount.pulumi.name
}

output "storageKey" {
  value     = data.azure-native_storage_liststorageaccountkeys.keys.keys[0].value
  sensitive = true
}

output "checkpointBlobName" {
  value = azure-native_storage_blobcontainer.containers["pulumicheckpoints"].name
}

output "policyBlobName" {
  value = azure-native_storage_blobcontainer.containers["pulumipolicypacks"].name
}

output "escBlobName" {
  value = azure-native_storage_blobcontainer.containers["pulumiesc"].name
}

output "dbEndpoint" {
  value = "${azure-native_dbformysql_server.mysql.name}.${azure-native_privatedns_privatezone.mysql.name}"
}

output "dbLogin" {
  value = azure-native_dbformysql_server.mysql.administratorLogin
}

output "dbPassword" {
  value     = random_password.db.result
  sensitive = true
}

output "keyvaultUri" {
  value = "https://${azure-native_keyvault_vault.pulumi.name}.vault.azure.net"
}

output "keyvaultKeyName" {
  value = azure-native_keyvault_key.pulumi.name
}

output "keyvaultKeyVersion" {
  value = element(split("/", azure-native_keyvault_key.pulumi.keyUriWithVersion), length(split("/", azure-native_keyvault_key.pulumi.keyUriWithVersion)) - 1)
}
