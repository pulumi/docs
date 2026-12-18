using System.Collections.Generic;
using Pulumi;
using Gcp = Pulumi.Gcp;
using Random = Pulumi.Random;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var networkId = config.Require("networkId");
    var dbInstanceType = config.Get("dbInstanceType") ?? "db-custom-2-7680";
    var dbUser = config.Get("dbUser") ?? "pulumiadmin";
    var protect = new CustomResourceOptions { Protect = true };

    var buckets = new Dictionary<string, Gcp.Storage.Bucket>();
    foreach (var name in new[] { "checkpoints", "policypacks", "esc" })
    {
        buckets[name] = new Gcp.Storage.Bucket($"pulumi-{name}", new()
        {
            Location = "US",
            UniformBucketLevelAccess = true,
        }, protect);
    }

    var serviceAccount = new Gcp.ServiceAccount.Account("pulumi-api", new()
    {
        AccountId = "pulumi-selfhosted-api",
        DisplayName = "Self-hosted Pulumi Cloud API",
    }, protect);

    foreach (var (name, bucket) in buckets)
    {
        new Gcp.Storage.BucketIAMMember($"pulumi-api-{name}", new()
        {
            Bucket = bucket.Name,
            Role = "roles/storage.objectAdmin",
            Member = Output.Format($"serviceAccount:{serviceAccount.Email}"),
        });
    }

    var hmacKey = new Gcp.Storage.HmacKey("pulumi-api", new()
    {
        ServiceAccountEmail = serviceAccount.Email,
    });

    var dbInstance = new Gcp.Sql.DatabaseInstance("pulumi", new()
    {
        DatabaseVersion = "MYSQL_8_0",
        DeletionProtection = true,
        Settings = new Gcp.Sql.Inputs.DatabaseInstanceSettingsArgs
        {
            Tier = dbInstanceType,
            AvailabilityType = "REGIONAL",
            IpConfiguration = new Gcp.Sql.Inputs.DatabaseInstanceSettingsIpConfigurationArgs
            {
                Ipv4Enabled = false,
                PrivateNetwork = networkId,
                SslMode = "ALLOW_UNENCRYPTED_AND_ENCRYPTED",
            },
            BackupConfiguration = new Gcp.Sql.Inputs.DatabaseInstanceSettingsBackupConfigurationArgs
            {
                Enabled = true,
                BinaryLogEnabled = true,
                StartTime = "03:00",
            },
        },
    }, protect);

    var dbPassword = new Random.RandomPassword("db-password", new()
    {
        Length = 20,
        Special = false,
    });

    var user = new Gcp.Sql.User("pulumi", new()
    {
        Instance = dbInstance.Name,
        Name = dbUser,
        Host = "%",
        Password = dbPassword.Result,
    }, protect);

    new Gcp.Sql.Database("pulumi", new()
    {
        Instance = dbInstance.Name,
        Name = "pulumi",
    }, protect);

    return new Dictionary<string, object?>
    {
        ["checkpointBucketName"] = buckets["checkpoints"].Name,
        ["policyBucketName"] = buckets["policypacks"].Name,
        ["escBucketName"] = buckets["esc"].Name,
        ["storageAccessKeyId"] = hmacKey.AccessId,
        ["storageSecretAccessKey"] = Output.CreateSecret(hmacKey.Secret),
        ["dbHost"] = dbInstance.PrivateIpAddress,
        ["dbLogin"] = user.Name,
        ["dbPassword"] = Output.CreateSecret(dbPassword.Result),
    };
});
