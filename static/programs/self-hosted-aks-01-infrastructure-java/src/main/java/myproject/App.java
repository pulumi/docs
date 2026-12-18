package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.azuread.Application;
import com.pulumi.azuread.ApplicationArgs;
import com.pulumi.azuread.Group;
import com.pulumi.azuread.GroupArgs;
import com.pulumi.azuread.ServicePrincipal;
import com.pulumi.azuread.ServicePrincipalArgs;
import com.pulumi.azuread.ServicePrincipalPassword;
import com.pulumi.azuread.ServicePrincipalPasswordArgs;
import com.pulumi.azurenative.authorization.AuthorizationFunctions;
import com.pulumi.azurenative.authorization.RoleAssignment;
import com.pulumi.azurenative.authorization.RoleAssignmentArgs;
import com.pulumi.azurenative.dbformysql.Configuration;
import com.pulumi.azurenative.dbformysql.ConfigurationArgs;
import com.pulumi.azurenative.dbformysql.Database;
import com.pulumi.azurenative.dbformysql.DatabaseArgs;
import com.pulumi.azurenative.dbformysql.Server;
import com.pulumi.azurenative.dbformysql.ServerArgs;
import com.pulumi.azurenative.dbformysql.inputs.BackupArgs;
import com.pulumi.azurenative.dbformysql.inputs.MySQLServerSkuArgs;
import com.pulumi.azurenative.dbformysql.inputs.NetworkArgs;
import com.pulumi.azurenative.dbformysql.inputs.StorageArgs;
import com.pulumi.azurenative.keyvault.Key;
import com.pulumi.azurenative.keyvault.KeyArgs;
import com.pulumi.azurenative.keyvault.Vault;
import com.pulumi.azurenative.keyvault.VaultArgs;
import com.pulumi.azurenative.keyvault.inputs.AccessPolicyEntryArgs;
import com.pulumi.azurenative.keyvault.inputs.KeyPropertiesArgs;
import com.pulumi.azurenative.keyvault.inputs.PermissionsArgs;
import com.pulumi.azurenative.keyvault.inputs.SkuArgs;
import com.pulumi.azurenative.keyvault.inputs.VaultPropertiesArgs;
import com.pulumi.azurenative.privatedns.PrivateZone;
import com.pulumi.azurenative.privatedns.PrivateZoneArgs;
import com.pulumi.azurenative.privatedns.VirtualNetworkLink;
import com.pulumi.azurenative.privatedns.VirtualNetworkLinkArgs;
import com.pulumi.azurenative.privatedns.inputs.SubResourceArgs;
import com.pulumi.azurenative.resources.ResourceGroup;
import com.pulumi.azurenative.resources.ResourceGroupArgs;
import com.pulumi.azurenative.storage.BlobContainer;
import com.pulumi.azurenative.storage.BlobContainerArgs;
import com.pulumi.azurenative.storage.StorageAccount;
import com.pulumi.azurenative.storage.StorageAccountArgs;
import com.pulumi.azurenative.storage.StorageFunctions;
import com.pulumi.azurenative.storage.inputs.ListStorageAccountKeysArgs;
import com.pulumi.core.Output;
import com.pulumi.random.RandomPassword;
import com.pulumi.random.RandomPasswordArgs;
import com.pulumi.resources.CustomResourceOptions;

import java.util.Map;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        var config = ctx.config();
        var baseName = config.require("baseName");
        var vnetId = config.require("vnetId");
        var aksSubnetId = config.require("aksSubnetId");
        var dbSubnetId = config.require("dbSubnetId");
        var dbSkuName = config.get("dbSkuName").orElse("Standard_D2ads_v5");

        var client = AuthorizationFunctions.getClientConfig();
        var tenantId = client.applyValue(c -> c.tenantId());
        var tags = Map.of("project", ctx.projectName(), "stack", ctx.stackName());
        var protect = CustomResourceOptions.builder().protect(true).build();

        var resourceGroup = new ResourceGroup(baseName + "-rg", ResourceGroupArgs.builder()
            .tags(tags)
            .build(), protect);

        var app = new Application(baseName + "-app", ApplicationArgs.builder()
            .displayName(baseName + "-app")
            .build());
        var servicePrincipal = new ServicePrincipal(baseName + "-sp", ServicePrincipalArgs.builder()
            .clientId(app.clientId())
            .build());
        var servicePrincipalPassword = new ServicePrincipalPassword(baseName + "-sp-password", ServicePrincipalPasswordArgs.builder()
            .servicePrincipalId(servicePrincipal.id())
            .endDate("2099-01-01T00:00:00Z")
            .build());
        var adminGroup = new Group(baseName + "-admins", GroupArgs.builder()
            .displayName(baseName + "-admins")
            .securityEnabled(true)
            .mailEnabled(false)
            .members(Output.all(client.applyValue(c -> c.objectId()), servicePrincipal.objectId()))
            .build());

        new RoleAssignment(baseName + "-network-contributor", RoleAssignmentArgs.builder()
            .roleDefinitionId("/providers/Microsoft.Authorization/roleDefinitions/4d97b98b-1d4f-4787-a291-c67834d212e7")
            .scope(vnetId)
            .principalId(servicePrincipal.objectId())
            .principalType("ServicePrincipal")
            .build());

        var storageAccount = new StorageAccount("pulumi", StorageAccountArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .sku(com.pulumi.azurenative.storage.inputs.SkuArgs.builder().name("Standard_LRS").build())
            .kind("StorageV2")
            .tags(tags)
            .build(), protect);

        java.util.function.Function<String, BlobContainer> container = name ->
            new BlobContainer(name, BlobContainerArgs.builder()
                .resourceGroupName(resourceGroup.name())
                .accountName(storageAccount.name())
                .build(), protect);
        var checkpoints = container.apply("pulumicheckpoints");
        var policyPacks = container.apply("pulumipolicypacks");
        var esc = container.apply("pulumiesc");

        var storageKeys = StorageFunctions.listStorageAccountKeys(ListStorageAccountKeysArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .accountName(storageAccount.name())
            .build());

        var privateZone = new PrivateZone(baseName + "-mysql-zone", PrivateZoneArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .privateZoneName("pulumi.mysql.database.azure.com")
            .location("global")
            .build());
        var zoneLink = new VirtualNetworkLink(baseName + "-mysql-zone-link", VirtualNetworkLinkArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .privateZoneName(privateZone.name())
            .registrationEnabled(false)
            .location("global")
            .virtualNetwork(SubResourceArgs.builder().id(vnetId).build())
            .build());

        var dbPassword = new RandomPassword(baseName + "-db-password", RandomPasswordArgs.builder()
            .length(20)
            .special(true)
            .build());

        var server = new Server(baseName + "-mysql", ServerArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .administratorLogin("pulumiadmin")
            .administratorLoginPassword(dbPassword.result())
            .version("8.0.21")
            .sku(MySQLServerSkuArgs.builder().name(dbSkuName).tier("GeneralPurpose").build())
            .storage(StorageArgs.builder().storageSizeGB(50).autoGrow("Enabled").build())
            .backup(BackupArgs.builder().backupRetentionDays(7).geoRedundantBackup("Disabled").build())
            .network(NetworkArgs.builder()
                .delegatedSubnetResourceId(dbSubnetId)
                .privateDnsZoneResourceId(privateZone.id())
                .build())
            .tags(tags)
            .build(), CustomResourceOptions.builder().protect(true).dependsOn(zoneLink).build());

        Map.of(
            "require_secure_transport", "OFF",
            "log_bin_trust_function_creators", "ON",
            "sql_generate_invisible_primary_key", "OFF"
        ).forEach((name, value) -> new Configuration(baseName + "-" + name, ConfigurationArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .serverName(server.name())
            .configurationName(name)
            .source("user-override")
            .value(value)
            .build()));

        new Database(baseName + "-db", DatabaseArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .serverName(server.name())
            .databaseName("pulumi")
            .build(), protect);

        var vault = new Vault("pulumivault", VaultArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .properties(VaultPropertiesArgs.builder()
                .tenantId(tenantId)
                .sku(SkuArgs.builder().family("A").name("standard").build())
                .enableSoftDelete(true)
                .accessPolicies(AccessPolicyEntryArgs.builder()
                    .tenantId(tenantId)
                    .objectId(servicePrincipal.objectId())
                    .permissions(PermissionsArgs.builder()
                        .keys("Get", "List", "Create", "Decrypt", "Encrypt", "UnwrapKey", "WrapKey", "Sign", "Verify")
                        .secrets("Get", "List", "Set")
                        .build())
                    .build())
                .build())
            .tags(tags)
            .build(), protect);

        var key = new Key(baseName + "-key", KeyArgs.builder()
            .resourceGroupName(resourceGroup.name())
            .vaultName(vault.name())
            .properties(KeyPropertiesArgs.builder().kty("RSA").build())
            .build());

        ctx.export("resourceGroupName", resourceGroup.name());
        ctx.export("tenantId", tenantId);
        ctx.export("subscriptionId", client.applyValue(c -> c.subscriptionId()));
        ctx.export("aksSubnet", Output.of(aksSubnetId));
        ctx.export("adGroupId", adminGroup.objectId());
        ctx.export("adApplicationId", app.clientId());
        ctx.export("adApplicationSecret", Output.ofSecret(servicePrincipalPassword.value()));
        ctx.export("storageAccountName", storageAccount.name());
        ctx.export("storageKey", Output.ofSecret(storageKeys.applyValue(k -> k.keys().get(0).value())));
        ctx.export("checkpointBlobName", checkpoints.name());
        ctx.export("policyBlobName", policyPacks.name());
        ctx.export("escBlobName", esc.name());
        ctx.export("dbEndpoint", Output.format("%s.%s", server.name(), privateZone.name()));
        ctx.export("dbLogin", server.administratorLogin());
        ctx.export("dbPassword", Output.ofSecret(dbPassword.result()));
        ctx.export("keyvaultUri", Output.format("https://%s.vault.azure.net", vault.name()));
        ctx.export("keyvaultKeyName", key.name());
        ctx.export("keyvaultKeyVersion", key.keyUriWithVersion().applyValue(uri -> uri.substring(uri.lastIndexOf('/') + 1)));
    }
}
