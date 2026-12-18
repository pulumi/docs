import pulumi
import pulumi_azure_native as azure
import pulumi_azuread as azuread
import pulumi_random as random

config = pulumi.Config()
base_name = config.require("baseName")
vnet_id = config.require("vnetId")
aks_subnet_id = config.require("aksSubnetId")
db_subnet_id = config.require("dbSubnetId")
db_sku_name = config.get("dbSkuName") or "Standard_D2ads_v5"

client = azure.authorization.get_client_config_output()
tags = {"project": pulumi.get_project(), "stack": pulumi.get_stack()}
protect = pulumi.ResourceOptions(protect=True)

resource_group = azure.resources.ResourceGroup(f"{base_name}-rg", tags=tags, opts=protect)

app = azuread.Application(f"{base_name}-app", display_name=f"{base_name}-app")
service_principal = azuread.ServicePrincipal(f"{base_name}-sp", client_id=app.client_id)
service_principal_password = azuread.ServicePrincipalPassword(f"{base_name}-sp-password",
    service_principal_id=service_principal.id,
    end_date="2099-01-01T00:00:00Z")
admin_group = azuread.Group(f"{base_name}-admins",
    display_name=f"{base_name}-admins",
    security_enabled=True,
    mail_enabled=False,
    members=[client.object_id, service_principal.object_id])

azure.authorization.RoleAssignment(f"{base_name}-network-contributor",
    role_definition_id="/providers/Microsoft.Authorization/roleDefinitions/4d97b98b-1d4f-4787-a291-c67834d212e7",
    scope=vnet_id,
    principal_id=service_principal.object_id,
    principal_type="ServicePrincipal")

storage_account = azure.storage.StorageAccount("pulumi",
    resource_group_name=resource_group.name,
    sku={"name": azure.storage.SkuName.STANDARD_LRS},
    kind=azure.storage.Kind.STORAGE_V2,
    tags=tags,
    opts=protect)


def container(name):
    return azure.storage.BlobContainer(name,
        resource_group_name=resource_group.name,
        account_name=storage_account.name,
        opts=protect)


checkpoints = container("pulumicheckpoints")
policy_packs = container("pulumipolicypacks")
esc = container("pulumiesc")

storage_keys = azure.storage.list_storage_account_keys_output(
    resource_group_name=resource_group.name,
    account_name=storage_account.name)

private_zone = azure.privatedns.PrivateZone(f"{base_name}-mysql-zone",
    resource_group_name=resource_group.name,
    private_zone_name="pulumi.mysql.database.azure.com",
    location="global")
zone_link = azure.privatedns.VirtualNetworkLink(f"{base_name}-mysql-zone-link",
    resource_group_name=resource_group.name,
    private_zone_name=private_zone.name,
    registration_enabled=False,
    location="global",
    virtual_network={"id": vnet_id})

db_password = random.RandomPassword(f"{base_name}-db-password", length=20, special=True)

server = azure.dbformysql.Server(f"{base_name}-mysql",
    resource_group_name=resource_group.name,
    administrator_login="pulumiadmin",
    administrator_login_password=db_password.result,
    version="8.0.21",
    sku={"name": db_sku_name, "tier": "GeneralPurpose"},
    storage={"storage_size_gb": 50, "auto_grow": "Enabled"},
    backup={"backup_retention_days": 7, "geo_redundant_backup": "Disabled"},
    network={
        "delegated_subnet_resource_id": db_subnet_id,
        "private_dns_zone_resource_id": private_zone.id,
    },
    tags=tags,
    opts=pulumi.ResourceOptions(protect=True, depends_on=[zone_link]))

for name, value in {
    "require_secure_transport": "OFF",
    "log_bin_trust_function_creators": "ON",
    "sql_generate_invisible_primary_key": "OFF",
}.items():
    azure.dbformysql.Configuration(f"{base_name}-{name}",
        resource_group_name=resource_group.name,
        server_name=server.name,
        configuration_name=name,
        source="user-override",
        value=value)

azure.dbformysql.Database(f"{base_name}-db",
    resource_group_name=resource_group.name,
    server_name=server.name,
    database_name="pulumi",
    opts=protect)

vault = azure.keyvault.Vault("pulumivault",
    resource_group_name=resource_group.name,
    properties={
        "tenant_id": client.tenant_id,
        "sku": {"family": azure.keyvault.SkuFamily.A, "name": azure.keyvault.SkuName.STANDARD},
        "enable_soft_delete": True,
        "access_policies": [{
            "tenant_id": client.tenant_id,
            "object_id": service_principal.object_id,
            "permissions": {
                "keys": ["Get", "List", "Create", "Decrypt", "Encrypt", "UnwrapKey", "WrapKey", "Sign", "Verify"],
                "secrets": ["Get", "List", "Set"],
            },
        }],
    },
    tags=tags,
    opts=protect)

key = azure.keyvault.Key(f"{base_name}-key",
    resource_group_name=resource_group.name,
    vault_name=vault.name,
    properties={"kty": azure.keyvault.JsonWebKeyType.RSA})

pulumi.export("resourceGroupName", resource_group.name)
pulumi.export("tenantId", client.tenant_id)
pulumi.export("subscriptionId", client.subscription_id)
pulumi.export("aksSubnet", aks_subnet_id)
pulumi.export("adGroupId", admin_group.object_id)
pulumi.export("adApplicationId", app.client_id)
pulumi.export("adApplicationSecret", pulumi.Output.secret(service_principal_password.value))
pulumi.export("storageAccountName", storage_account.name)
pulumi.export("storageKey", pulumi.Output.secret(storage_keys.keys[0].value))
pulumi.export("checkpointBlobName", checkpoints.name)
pulumi.export("policyBlobName", policy_packs.name)
pulumi.export("escBlobName", esc.name)
pulumi.export("dbEndpoint", pulumi.Output.concat(server.name, ".", private_zone.name))
pulumi.export("dbLogin", server.administrator_login)
pulumi.export("dbPassword", pulumi.Output.secret(db_password.result))
pulumi.export("keyvaultUri", pulumi.Output.concat("https://", vault.name, ".vault.azure.net"))
pulumi.export("keyvaultKeyName", key.name)
pulumi.export("keyvaultKeyVersion", key.key_uri_with_version.apply(lambda uri: uri.split("/")[-1]))
