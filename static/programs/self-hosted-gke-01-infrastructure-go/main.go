package main

import (
	"github.com/pulumi/pulumi-gcp/sdk/v9/go/gcp/serviceaccount"
	"github.com/pulumi/pulumi-gcp/sdk/v9/go/gcp/sql"
	"github.com/pulumi/pulumi-gcp/sdk/v9/go/gcp/storage"
	"github.com/pulumi/pulumi-random/sdk/v4/go/random"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		networkID := cfg.Require("networkId")
		dbInstanceType := cfg.Get("dbInstanceType")
		if dbInstanceType == "" {
			dbInstanceType = "db-custom-2-7680"
		}
		dbUser := cfg.Get("dbUser")
		if dbUser == "" {
			dbUser = "pulumiadmin"
		}
		protect := pulumi.Protect(true)

		buckets := map[string]*storage.Bucket{}
		for _, name := range []string{"checkpoints", "policypacks", "esc"} {
			b, err := storage.NewBucket(ctx, "pulumi-"+name, &storage.BucketArgs{
				Location:                 pulumi.String("US"),
				UniformBucketLevelAccess: pulumi.Bool(true),
			}, protect)
			if err != nil {
				return err
			}
			buckets[name] = b
		}

		serviceAccount, err := serviceaccount.NewAccount(ctx, "pulumi-api", &serviceaccount.AccountArgs{
			AccountId:   pulumi.String("pulumi-selfhosted-api"),
			DisplayName: pulumi.String("Self-hosted Pulumi Cloud API"),
		}, protect)
		if err != nil {
			return err
		}

		for name, b := range buckets {
			if _, err := storage.NewBucketIAMMember(ctx, "pulumi-api-"+name, &storage.BucketIAMMemberArgs{
				Bucket: b.Name,
				Role:   pulumi.String("roles/storage.objectAdmin"),
				Member: pulumi.Sprintf("serviceAccount:%s", serviceAccount.Email),
			}); err != nil {
				return err
			}
		}

		hmacKey, err := storage.NewHmacKey(ctx, "pulumi-api", &storage.HmacKeyArgs{
			ServiceAccountEmail: serviceAccount.Email,
		})
		if err != nil {
			return err
		}

		dbInstance, err := sql.NewDatabaseInstance(ctx, "pulumi", &sql.DatabaseInstanceArgs{
			DatabaseVersion:    pulumi.String("MYSQL_8_0"),
			DeletionProtection: pulumi.Bool(true),
			Settings: &sql.DatabaseInstanceSettingsArgs{
				Tier:             pulumi.String(dbInstanceType),
				AvailabilityType: pulumi.String("REGIONAL"),
				IpConfiguration: &sql.DatabaseInstanceSettingsIpConfigurationArgs{
					Ipv4Enabled:    pulumi.Bool(false),
					PrivateNetwork: pulumi.String(networkID),
					SslMode:        pulumi.String("ALLOW_UNENCRYPTED_AND_ENCRYPTED"),
				},
				BackupConfiguration: &sql.DatabaseInstanceSettingsBackupConfigurationArgs{
					Enabled:          pulumi.Bool(true),
					BinaryLogEnabled: pulumi.Bool(true),
					StartTime:        pulumi.String("03:00"),
				},
			},
		}, protect)
		if err != nil {
			return err
		}

		dbPassword, err := random.NewRandomPassword(ctx, "db-password", &random.RandomPasswordArgs{
			Length:  pulumi.Int(20),
			Special: pulumi.Bool(false),
		})
		if err != nil {
			return err
		}

		user, err := sql.NewUser(ctx, "pulumi", &sql.UserArgs{
			Instance: dbInstance.Name,
			Name:     pulumi.String(dbUser),
			Host:     pulumi.String("%"),
			Password: dbPassword.Result,
		}, protect)
		if err != nil {
			return err
		}

		if _, err := sql.NewDatabase(ctx, "pulumi", &sql.DatabaseArgs{
			Instance: dbInstance.Name,
			Name:     pulumi.String("pulumi"),
		}, protect); err != nil {
			return err
		}

		ctx.Export("checkpointBucketName", buckets["checkpoints"].Name)
		ctx.Export("policyBucketName", buckets["policypacks"].Name)
		ctx.Export("escBucketName", buckets["esc"].Name)
		ctx.Export("storageAccessKeyId", hmacKey.AccessId)
		ctx.Export("storageSecretAccessKey", pulumi.ToSecret(hmacKey.Secret))
		ctx.Export("dbHost", dbInstance.PrivateIpAddress)
		ctx.Export("dbLogin", user.Name)
		ctx.Export("dbPassword", pulumi.ToSecret(dbPassword.Result))
		return nil
	})
}
