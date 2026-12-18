using System.Collections.Generic;
using Pulumi;
using Aws = Pulumi.Aws;
using Random = Pulumi.Random;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var subnetIds = config.RequireObject<string[]>("dbSubnetIds");
    var instanceCount = config.GetInt32("dbInstanceCount") ?? 2;
    var instanceType = config.Get("dbInstanceType") ?? "db.r6g.large";
    const string engine = "aurora-mysql";
    const string engineVersion = "8.0.mysql_aurora.3.12.0";
    var protect = new CustomResourceOptions { Protect = true };

    var securityGroup = new Aws.Ec2.SecurityGroup("pulumi-db", new()
    {
        VpcId = config.Require("vpcId"),
        Description = "Self-hosted Pulumi Cloud database",
    });

    var subnetGroup = new Aws.Rds.SubnetGroup("pulumi-db", new()
    {
        SubnetIds = subnetIds,
    });

    var password = new Random.RandomPassword("pulumi-db", new()
    {
        Length = 16,
        OverrideSpecial = "_",
        Special = true,
    });

    var finalSnapshotId = new Random.RandomId("pulumi-db-final-snapshot", new()
    {
        Prefix = "snapshot-",
        ByteLength = 6,
    });

    var cluster = new Aws.Rds.Cluster("pulumi-db", new()
    {
        Engine = engine,
        EngineVersion = engineVersion,
        DatabaseName = "pulumi",
        MasterUsername = "pulumi",
        MasterPassword = password.Result,
        DbSubnetGroupName = subnetGroup.Name,
        VpcSecurityGroupIds = { securityGroup.Id },
        StorageEncrypted = true,
        BackupRetentionPeriod = 7,
        CopyTagsToSnapshot = true,
        FinalSnapshotIdentifier = finalSnapshotId.Hex,
    }, protect);

    for (var i = 0; i < instanceCount; i++)
    {
        new Aws.Rds.ClusterInstance($"pulumi-db-{i}", new()
        {
            ClusterIdentifier = cluster.Id,
            Engine = engine,
            EngineVersion = engineVersion,
            InstanceClass = instanceType,
        }, protect);
    }

    return new Dictionary<string, object?>
    {
        ["dbEndpoint"] = cluster.Endpoint,
        ["dbUsername"] = cluster.MasterUsername,
        ["dbPassword"] = Output.CreateSecret(password.Result),
        ["dbSecurityGroupId"] = securityGroup.Id,
    };
});
