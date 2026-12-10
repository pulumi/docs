terraform {
  required_providers {
    azure-native = {
      source  = "pulumi/azure-native"
      version = "3.32.0"
    }
    azuread = {
      source  = "pulumi/azuread"
      version = "6.11.1"
    }
  }
}

# Create a resource group using the Azure Native provider.
resource "azure-native_resources_resource_group" "my_resource_group" {
  location = "eastus"
}

# Create an Entra ID application registration using the Azure AD provider.
resource "azuread_application" "my_application" {
  display_name = "my-application"
}

# Create a service principal for the application.
resource "azuread_service_principal" "my_service_principal" {
  client_id = azuread_application.my_application.client_id
}

output "resourceGroupName" {
  value = azure-native_resources_resource_group.my_resource_group.name
}

output "applicationClientId" {
  value = azuread_application.my_application.client_id
}

output "servicePrincipalId" {
  value = azuread_service_principal.my_service_principal.id
}
