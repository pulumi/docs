using System.Collections.Generic;
using System.Linq;
using Pulumi;
using AzureNative = Pulumi.AzureNative;
using AzureAD = Pulumi.AzureAD;
using Random = Pulumi.Random;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var baseName = config.Require("baseName");
    var vnetId = config.Require("vnetId");
    var aksSubnetId = config.Require("aksSubnetId");
    var dbSubnetId = config.Require("dbSubnetId");
    var dbSkuName = config.Get("dbSkuName") ?? "Standard_D2ads_v5";

    var client = AzureNative.Authorization.GetClientConfig.Invoke();
    var tags = new InputMap<string>
    {
        ["project"] = Deployment.Instance.ProjectName,
        ["stack"] = Deployment.Instance.StackName,
    };
    var protect = new CustomResourceOptions { Protect = true };

    var resourceGroup = new AzureNative.Resources.ResourceGroup($"{baseName}-rg", new()
    {
        Tags = tags,
    }, protect);

    var app = new AzureAD.Application($"{baseName}-app", new()
    {
        DisplayName = $"{baseName}-app",
    });
    var servicePrincipal = new AzureAD.ServicePrincipal($"{baseName}-sp", new()
    {
        ClientId = app.ClientId,
    });
    var servicePrincipalPassword = new AzureAD.ServicePrincipalPassword($"{baseName}-sp-password", new()
    {
        ServicePrincipalId = servicePrincipal.Id,
        EndDate = "2099-01-01T00:00:00Z",
    });
    var adminGroup = new AzureAD.Group($"{baseName}-admins", new()
    {
        DisplayName = $"{baseName}-admins",
        SecurityEnabled = true,
        MailEnabled = false,
        Members = { client.Apply(c => c.ObjectId), servicePrincipal.ObjectId },
    });

    new AzureNative.Authorization.RoleAssignment($"{baseName}-network-contributor", new()
    {
        RoleDefinitionId = "/providers/Microsoft.Authorization/roleDefinitions/4d97b98b-1d4f-4787-a291-c67834d212e7",
        Scope = vnetId,
        PrincipalId = servicePrincipal.ObjectId,
        PrincipalType = "ServicePrincipal",
    });

    var storageAccount = new AzureNative.Storage.StorageAccount("pulumi", new()
    {
        ResourceGroupName = resourceGroup.Name,
        Sku = new AzureNative.Storage.Inputs.SkuArgs { Name = AzureNative.Storage.SkuName.Standard_LRS },
        Kind = AzureNative.Storage.Kind.StorageV2,
        Tags = tags,
    }, protect);

    AzureNative.Storage.BlobContainer Container(string name) => new(name, new()
    {
        ResourceGroupName = resourceGroup.Name,
        AccountName = storageAccount.Name,
    }, protect);
    var checkpoints = Container("pulumicheckpoints");
    var policyPacks = Container("pulumipolicypacks");
    var esc = Container("pulumiesc");

    var storageKeys = AzureNative.Storage.ListStorageAccountKeys.Invoke(new()
    {
        ResourceGroupName = resourceGroup.Name,
        AccountName = storageAccount.Name,
    });

    var privateZone = new AzureNative.PrivateDns.PrivateZone($"{baseName}-mysql-zone", new()
    {
        ResourceGroupName = resourceGroup.Name,
        PrivateZoneName = "pulumi.mysql.database.azure.com",
        Location = "global",
    });
    var zoneLink = new AzureNative.PrivateDns.VirtualNetworkLink($"{baseName}-mysql-zone-link", new()
    {
        ResourceGroupName = resourceGroup.Name,
        PrivateZoneName = privateZone.Name,
        RegistrationEnabled = false,
        Location = "global",
        VirtualNetwork = new AzureNative.PrivateDns.Inputs.SubResourceArgs { Id = vnetId },
    });

    var dbPassword = new Random.RandomPassword($"{baseName}-db-password", new()
    {
        Length = 20,
        Special = true,
    });

    var server = new AzureNative.DBforMySQL.Server($"{baseName}-mysql", new()
    {
        ResourceGroupName = resourceGroup.Name,
        AdministratorLogin = "pulumiadmin",
        AdministratorLoginPassword = dbPassword.Result,
        Version = "8.0.21",
        Sku = new AzureNative.DBforMySQL.Inputs.MySQLServerSkuArgs { Name = dbSkuName, Tier = "GeneralPurpose" },
        Storage = new AzureNative.DBforMySQL.Inputs.StorageArgs { StorageSizeGB = 50, AutoGrow = "Enabled" },
        Backup = new AzureNative.DBforMySQL.Inputs.BackupArgs { BackupRetentionDays = 7, GeoRedundantBackup = "Disabled" },
        Network = new AzureNative.DBforMySQL.Inputs.NetworkArgs
        {
            DelegatedSubnetResourceId = dbSubnetId,
            PrivateDnsZoneResourceId = privateZone.Id,
        },
        Tags = tags,
    }, new CustomResourceOptions { Protect = true, DependsOn = { zoneLink } });

    var serverSettings = new Dictionary<string, string>
    {
        ["require_secure_transport"] = "OFF",
        ["log_bin_trust_function_creators"] = "ON",
        ["sql_generate_invisible_primary_key"] = "OFF",
    };
    foreach (var (name, value) in serverSettings)
    {
        new AzureNative.DBforMySQL.Configuration($"{baseName}-{name}", new()
        {
            ResourceGroupName = resourceGroup.Name,
            ServerName = server.Name,
            ConfigurationName = name,
            Source = "user-override",
            Value = value,
        });
    }

    new AzureNative.DBforMySQL.Database($"{baseName}-db", new()
    {
        ResourceGroupName = resourceGroup.Name,
        ServerName = server.Name,
        DatabaseName = "pulumi",
    }, protect);

    var tenantId = client.Apply(c => c.TenantId);
    var vault = new AzureNative.KeyVault.Vault("pulumivault", new()
    {
        ResourceGroupName = resourceGroup.Name,
        Properties = new AzureNative.KeyVault.Inputs.VaultPropertiesArgs
        {
            TenantId = tenantId,
            Sku = new AzureNative.KeyVault.Inputs.SkuArgs
            {
                Family = AzureNative.KeyVault.SkuFamily.A,
                Name = AzureNative.KeyVault.SkuName.Standard,
            },
            EnableSoftDelete = true,
            AccessPolicies =
            {
                new AzureNative.KeyVault.Inputs.AccessPolicyEntryArgs
                {
                    TenantId = tenantId,
                    ObjectId = servicePrincipal.ObjectId,
                    Permissions = new AzureNative.KeyVault.Inputs.PermissionsArgs
                    {
                        Keys = { "Get", "List", "Create", "Decrypt", "Encrypt", "UnwrapKey", "WrapKey", "Sign", "Verify" },
                        Secrets = { "Get", "List", "Set" },
                    },
                },
            },
        },
        Tags = tags,
    }, protect);

    var key = new AzureNative.KeyVault.Key($"{baseName}-key", new()
    {
        ResourceGroupName = resourceGroup.Name,
        VaultName = vault.Name,
        Properties = new AzureNative.KeyVault.Inputs.KeyPropertiesArgs { Kty = AzureNative.KeyVault.JsonWebKeyType.RSA },
    });

    return new Dictionary<string, object?>
    {
        ["resourceGroupName"] = resourceGroup.Name,
        ["tenantId"] = tenantId,
        ["subscriptionId"] = client.Apply(c => c.SubscriptionId),
        ["aksSubnet"] = aksSubnetId,
        ["adGroupId"] = adminGroup.ObjectId,
        ["adApplicationId"] = app.ClientId,
        ["adApplicationSecret"] = Output.CreateSecret(servicePrincipalPassword.Value),
        ["storageAccountName"] = storageAccount.Name,
        ["storageKey"] = Output.CreateSecret(storageKeys.Apply(k => k.Keys[0].Value)),
        ["checkpointBlobName"] = checkpoints.Name,
        ["policyBlobName"] = policyPacks.Name,
        ["escBlobName"] = esc.Name,
        ["dbEndpoint"] = Output.Format($"{server.Name}.{privateZone.Name}"),
        ["dbLogin"] = server.AdministratorLogin,
        ["dbPassword"] = Output.CreateSecret(dbPassword.Result),
        ["keyvaultUri"] = Output.Format($"https://{vault.Name}.vault.azure.net"),
        ["keyvaultKeyName"] = key.Name,
        ["keyvaultKeyVersion"] = key.KeyUriWithVersion.Apply(uri => uri.Split('/').Last()),
    };
});
