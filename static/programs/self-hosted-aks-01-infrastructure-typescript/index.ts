import * as pulumi from "@pulumi/pulumi";
import * as azure from "@pulumi/azure-native";
import * as azuread from "@pulumi/azuread";
import * as random from "@pulumi/random";

const config = new pulumi.Config();
const baseName = config.require("baseName");
const vnetId = config.require("vnetId");
const aksSubnetId = config.require("aksSubnetId");
const dbSubnetId = config.require("dbSubnetId");
const dbSkuName = config.get("dbSkuName") ?? "Standard_D2ads_v5";

const client = azure.authorization.getClientConfigOutput();
const tags = { project: pulumi.getProject(), stack: pulumi.getStack() };

const resourceGroup = new azure.resources.ResourceGroup(`${baseName}-rg`, {
    tags,
}, { protect: true });

const app = new azuread.Application(`${baseName}-app`, {
    displayName: `${baseName}-app`,
});
const servicePrincipal = new azuread.ServicePrincipal(`${baseName}-sp`, {
    clientId: app.clientId,
});
const servicePrincipalPassword = new azuread.ServicePrincipalPassword(`${baseName}-sp-password`, {
    servicePrincipalId: servicePrincipal.id,
    endDate: "2099-01-01T00:00:00Z",
});
const adminGroup = new azuread.Group(`${baseName}-admins`, {
    displayName: `${baseName}-admins`,
    securityEnabled: true,
    mailEnabled: false,
    members: [client.objectId, servicePrincipal.objectId],
});

new azure.authorization.RoleAssignment(`${baseName}-network-contributor`, {
    roleDefinitionId: "/providers/Microsoft.Authorization/roleDefinitions/4d97b98b-1d4f-4787-a291-c67834d212e7",
    scope: vnetId,
    principalId: servicePrincipal.objectId,
    principalType: "ServicePrincipal",
});

const storageAccount = new azure.storage.StorageAccount("pulumi", {
    resourceGroupName: resourceGroup.name,
    sku: { name: azure.storage.SkuName.Standard_LRS },
    kind: azure.storage.Kind.StorageV2,
    tags,
}, { protect: true });

const container = (name: string) => new azure.storage.BlobContainer(name, {
    resourceGroupName: resourceGroup.name,
    accountName: storageAccount.name,
}, { protect: true });
const checkpoints = container("pulumicheckpoints");
const policyPacks = container("pulumipolicypacks");
const esc = container("pulumiesc");

const storageKeys = azure.storage.listStorageAccountKeysOutput({
    resourceGroupName: resourceGroup.name,
    accountName: storageAccount.name,
});

const privateZone = new azure.privatedns.PrivateZone(`${baseName}-mysql-zone`, {
    resourceGroupName: resourceGroup.name,
    privateZoneName: "pulumi.mysql.database.azure.com",
    location: "global",
});
const zoneLink = new azure.privatedns.VirtualNetworkLink(`${baseName}-mysql-zone-link`, {
    resourceGroupName: resourceGroup.name,
    privateZoneName: privateZone.name,
    registrationEnabled: false,
    location: "global",
    virtualNetwork: { id: vnetId },
});

const dbAdminPassword = new random.RandomPassword(`${baseName}-db-password`, {
    length: 20,
    special: true,
});

const server = new azure.dbformysql.Server(`${baseName}-mysql`, {
    resourceGroupName: resourceGroup.name,
    administratorLogin: "pulumiadmin",
    administratorLoginPassword: dbAdminPassword.result,
    version: "8.0.21",
    sku: { name: dbSkuName, tier: "GeneralPurpose" },
    storage: { storageSizeGB: 50, autoGrow: "Enabled" },
    backup: { backupRetentionDays: 7, geoRedundantBackup: "Disabled" },
    network: {
        delegatedSubnetResourceId: dbSubnetId,
        privateDnsZoneResourceId: privateZone.id,
    },
    tags,
}, { protect: true, dependsOn: [zoneLink] });

const serverSettings: Record<string, string> = {
    require_secure_transport: "OFF",
    log_bin_trust_function_creators: "ON",
    sql_generate_invisible_primary_key: "OFF",
};
for (const [name, value] of Object.entries(serverSettings)) {
    new azure.dbformysql.Configuration(`${baseName}-${name}`, {
        resourceGroupName: resourceGroup.name,
        serverName: server.name,
        configurationName: name,
        source: "user-override",
        value,
    });
}

new azure.dbformysql.Database(`${baseName}-db`, {
    resourceGroupName: resourceGroup.name,
    serverName: server.name,
    databaseName: "pulumi",
}, { protect: true });

const vault = new azure.keyvault.Vault("pulumivault", {
    resourceGroupName: resourceGroup.name,
    properties: {
        tenantId: client.tenantId,
        sku: { family: azure.keyvault.SkuFamily.A, name: azure.keyvault.SkuName.Standard },
        enableSoftDelete: true,
        accessPolicies: [{
            tenantId: client.tenantId,
            objectId: servicePrincipal.objectId,
            permissions: {
                keys: ["Get", "List", "Create", "Decrypt", "Encrypt", "UnwrapKey", "WrapKey", "Sign", "Verify"],
                secrets: ["Get", "List", "Set"],
            },
        }],
    },
    tags,
}, { protect: true });

const key = new azure.keyvault.Key(`${baseName}-key`, {
    resourceGroupName: resourceGroup.name,
    vaultName: vault.name,
    properties: { kty: azure.keyvault.JsonWebKeyType.RSA },
});

export const resourceGroupName = resourceGroup.name;
export const tenantId = client.tenantId;
export const subscriptionId = client.subscriptionId;
export const aksSubnet = aksSubnetId;
export const adGroupId = adminGroup.objectId;
export const adApplicationId = app.clientId;
export const adApplicationSecret = pulumi.secret(servicePrincipalPassword.value);
export const storageAccountName = storageAccount.name;
export const storageKey = pulumi.secret(storageKeys.keys[0].value);
export const checkpointBlobName = checkpoints.name;
export const policyBlobName = policyPacks.name;
export const escBlobName = esc.name;
export const dbEndpoint = pulumi.interpolate`${server.name}.${privateZone.name}`;
export const dbLogin = server.administratorLogin;
export const dbPassword = pulumi.secret(dbAdminPassword.result);
export const keyvaultUri = pulumi.interpolate`https://${vault.name}.vault.azure.net`;
export const keyvaultKeyName = key.name;
export const keyvaultKeyVersion = key.keyUriWithVersion.apply(uri => uri.split("/").pop()!);
