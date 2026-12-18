package main

import (
	"strings"

	"github.com/pulumi/pulumi-azure-native-sdk/authorization/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/dbformysql/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/keyvault/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/privatedns/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/resources/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/storage/v3"
	"github.com/pulumi/pulumi-azuread/sdk/v6/go/azuread"
	"github.com/pulumi/pulumi-random/sdk/v4/go/random"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		baseName := cfg.Require("baseName")
		vnetID := cfg.Require("vnetId")
		aksSubnetID := cfg.Require("aksSubnetId")
		dbSubnetID := cfg.Require("dbSubnetId")
		dbSkuName := cfg.Get("dbSkuName")
		if dbSkuName == "" {
			dbSkuName = "Standard_D2ads_v5"
		}

		client, err := authorization.GetClientConfig(ctx)
		if err != nil {
			return err
		}
		tags := pulumi.StringMap{"project": pulumi.String(ctx.Project()), "stack": pulumi.String(ctx.Stack())}

		resourceGroup, err := resources.NewResourceGroup(ctx, baseName+"-rg", &resources.ResourceGroupArgs{
			Tags: tags,
		}, pulumi.Protect(true))
		if err != nil {
			return err
		}

		app, err := azuread.NewApplication(ctx, baseName+"-app", &azuread.ApplicationArgs{
			DisplayName: pulumi.String(baseName + "-app"),
		})
		if err != nil {
			return err
		}
		servicePrincipal, err := azuread.NewServicePrincipal(ctx, baseName+"-sp", &azuread.ServicePrincipalArgs{
			ClientId: app.ClientId,
		})
		if err != nil {
			return err
		}
		servicePrincipalPassword, err := azuread.NewServicePrincipalPassword(ctx, baseName+"-sp-password", &azuread.ServicePrincipalPasswordArgs{
			ServicePrincipalId: servicePrincipal.ID(),
			EndDate:            pulumi.String("2099-01-01T00:00:00Z"),
		})
		if err != nil {
			return err
		}
		adminGroup, err := azuread.NewGroup(ctx, baseName+"-admins", &azuread.GroupArgs{
			DisplayName:     pulumi.String(baseName + "-admins"),
			SecurityEnabled: pulumi.Bool(true),
			MailEnabled:     pulumi.Bool(false),
			Members:         pulumi.StringArray{pulumi.String(client.ObjectId), servicePrincipal.ObjectId},
		})
		if err != nil {
			return err
		}

		if _, err := authorization.NewRoleAssignment(ctx, baseName+"-network-contributor", &authorization.RoleAssignmentArgs{
			RoleDefinitionId: pulumi.String("/providers/Microsoft.Authorization/roleDefinitions/4d97b98b-1d4f-4787-a291-c67834d212e7"),
			Scope:            pulumi.String(vnetID),
			PrincipalId:      servicePrincipal.ObjectId,
			PrincipalType:    pulumi.String("ServicePrincipal"),
		}); err != nil {
			return err
		}

		storageAccount, err := storage.NewStorageAccount(ctx, "pulumi", &storage.StorageAccountArgs{
			ResourceGroupName: resourceGroup.Name,
			Sku:               &storage.SkuArgs{Name: pulumi.String("Standard_LRS")},
			Kind:              pulumi.String("StorageV2"),
			Tags:              tags,
		}, pulumi.Protect(true))
		if err != nil {
			return err
		}
		containers := map[string]*storage.BlobContainer{}
		for _, name := range []string{"pulumicheckpoints", "pulumipolicypacks", "pulumiesc"} {
			c, err := storage.NewBlobContainer(ctx, name, &storage.BlobContainerArgs{
				ResourceGroupName: resourceGroup.Name,
				AccountName:       storageAccount.Name,
			}, pulumi.Protect(true))
			if err != nil {
				return err
			}
			containers[name] = c
		}
		storageKeys := storage.ListStorageAccountKeysOutput(ctx, storage.ListStorageAccountKeysOutputArgs{
			ResourceGroupName: resourceGroup.Name,
			AccountName:       storageAccount.Name,
		})

		privateZone, err := privatedns.NewPrivateZone(ctx, baseName+"-mysql-zone", &privatedns.PrivateZoneArgs{
			ResourceGroupName: resourceGroup.Name,
			PrivateZoneName:   pulumi.String("pulumi.mysql.database.azure.com"),
			Location:          pulumi.String("global"),
		})
		if err != nil {
			return err
		}
		zoneLink, err := privatedns.NewVirtualNetworkLink(ctx, baseName+"-mysql-zone-link", &privatedns.VirtualNetworkLinkArgs{
			ResourceGroupName:   resourceGroup.Name,
			PrivateZoneName:     privateZone.Name,
			RegistrationEnabled: pulumi.Bool(false),
			Location:            pulumi.String("global"),
			VirtualNetwork:      &privatedns.SubResourceArgs{Id: pulumi.String(vnetID)},
		})
		if err != nil {
			return err
		}

		dbPassword, err := random.NewRandomPassword(ctx, baseName+"-db-password", &random.RandomPasswordArgs{
			Length:  pulumi.Int(20),
			Special: pulumi.Bool(true),
		})
		if err != nil {
			return err
		}

		server, err := dbformysql.NewServer(ctx, baseName+"-mysql", &dbformysql.ServerArgs{
			ResourceGroupName:          resourceGroup.Name,
			AdministratorLogin:         pulumi.String("pulumiadmin"),
			AdministratorLoginPassword: dbPassword.Result,
			Version:                    pulumi.String("8.0.21"),
			Sku:                        &dbformysql.MySQLServerSkuArgs{Name: pulumi.String(dbSkuName), Tier: pulumi.String("GeneralPurpose")},
			Storage:                    &dbformysql.StorageArgs{StorageSizeGB: pulumi.Int(50), AutoGrow: pulumi.String("Enabled")},
			Backup:                     &dbformysql.BackupArgs{BackupRetentionDays: pulumi.Int(7), GeoRedundantBackup: pulumi.String("Disabled")},
			Network: &dbformysql.NetworkArgs{
				DelegatedSubnetResourceId: pulumi.String(dbSubnetID),
				PrivateDnsZoneResourceId:  privateZone.ID(),
			},
			Tags: tags,
		}, pulumi.Protect(true), pulumi.DependsOn([]pulumi.Resource{zoneLink}))
		if err != nil {
			return err
		}

		for name, value := range map[string]string{
			"require_secure_transport":           "OFF",
			"log_bin_trust_function_creators":    "ON",
			"sql_generate_invisible_primary_key": "OFF",
		} {
			if _, err := dbformysql.NewConfiguration(ctx, baseName+"-"+name, &dbformysql.ConfigurationArgs{
				ResourceGroupName: resourceGroup.Name,
				ServerName:        server.Name,
				ConfigurationName: pulumi.String(name),
				Source:            pulumi.String("user-override"),
				Value:             pulumi.String(value),
			}); err != nil {
				return err
			}
		}

		if _, err := dbformysql.NewDatabase(ctx, baseName+"-db", &dbformysql.DatabaseArgs{
			ResourceGroupName: resourceGroup.Name,
			ServerName:        server.Name,
			DatabaseName:      pulumi.String("pulumi"),
		}, pulumi.Protect(true)); err != nil {
			return err
		}

		vault, err := keyvault.NewVault(ctx, "pulumivault", &keyvault.VaultArgs{
			ResourceGroupName: resourceGroup.Name,
			Properties: &keyvault.VaultPropertiesArgs{
				TenantId:         pulumi.String(client.TenantId),
				Sku:              &keyvault.SkuArgs{Family: pulumi.String("A"), Name: keyvault.SkuNameStandard},
				EnableSoftDelete: pulumi.Bool(true),
				AccessPolicies: keyvault.AccessPolicyEntryArray{&keyvault.AccessPolicyEntryArgs{
					TenantId: pulumi.String(client.TenantId),
					ObjectId: servicePrincipal.ObjectId,
					Permissions: &keyvault.PermissionsArgs{
						Keys:    pulumi.ToStringArray([]string{"Get", "List", "Create", "Decrypt", "Encrypt", "UnwrapKey", "WrapKey", "Sign", "Verify"}),
						Secrets: pulumi.ToStringArray([]string{"Get", "List", "Set"}),
					},
				}},
			},
			Tags: tags,
		}, pulumi.Protect(true))
		if err != nil {
			return err
		}
		key, err := keyvault.NewKey(ctx, baseName+"-key", &keyvault.KeyArgs{
			ResourceGroupName: resourceGroup.Name,
			VaultName:         vault.Name,
			Properties:        &keyvault.KeyPropertiesArgs{Kty: pulumi.String("RSA")},
		})
		if err != nil {
			return err
		}

		ctx.Export("resourceGroupName", resourceGroup.Name)
		ctx.Export("tenantId", pulumi.String(client.TenantId))
		ctx.Export("subscriptionId", pulumi.String(client.SubscriptionId))
		ctx.Export("aksSubnet", pulumi.String(aksSubnetID))
		ctx.Export("adGroupId", adminGroup.ObjectId)
		ctx.Export("adApplicationId", app.ClientId)
		ctx.Export("adApplicationSecret", pulumi.ToSecret(servicePrincipalPassword.Value))
		ctx.Export("storageAccountName", storageAccount.Name)
		ctx.Export("storageKey", pulumi.ToSecret(storageKeys.Keys().Index(pulumi.Int(0)).Value()))
		ctx.Export("checkpointBlobName", containers["pulumicheckpoints"].Name)
		ctx.Export("policyBlobName", containers["pulumipolicypacks"].Name)
		ctx.Export("escBlobName", containers["pulumiesc"].Name)
		ctx.Export("dbEndpoint", pulumi.Sprintf("%s.%s", server.Name, privateZone.Name))
		ctx.Export("dbLogin", server.AdministratorLogin)
		ctx.Export("dbPassword", pulumi.ToSecret(dbPassword.Result))
		ctx.Export("keyvaultUri", pulumi.Sprintf("https://%s.vault.azure.net", vault.Name))
		ctx.Export("keyvaultKeyName", key.Name)
		ctx.Export("keyvaultKeyVersion", key.KeyUriWithVersion.ApplyT(func(uri string) string {
			parts := strings.Split(uri, "/")
			return parts[len(parts)-1]
		}).(pulumi.StringOutput))
		return nil
	})
}
