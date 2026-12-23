using System.Collections.Generic;
using Pulumi;
using Aws = Pulumi.Aws;
using Random = Pulumi.Random;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var replicas = config.GetInt32("dbReplicas") ?? 2;
    var instanceType = config.Get("dbInstanceType") ?? "db.r5.large";

    var org = Deployment.Instance.OrganizationName;
    var stack = Deployment.Instance.StackName;
    var iam = new StackReference($"{org}/selfhosted-01-iam/{stack}");
    var network = new StackReference($"{org}/selfhosted-02-networking/{stack}");
    var cluster = new StackReference($"{org}/selfhosted-05-ekscluster/{stack}");

    var tags = new Dictionary<string, string>
    {
        ["Project"] = "pulumi-k8s-aws-cluster",
        ["Owner"] = "pulumi",
    };
    const string engine = "aurora-mysql";
    const string engineVersion = "8.0.mysql_aurora.3.12.0";

    var password = new Random.RandomPassword("rds-aurora-db-password", new()
    {
        Length = 16,
        OverrideSpecial = "_",
        Special = true,
    });

    var subnetGroup = new Aws.Rds.SubnetGroup("rds-aurora-db-subnets", new()
    {
        SubnetIds = network.RequireOutput("privateSubnetIds").Apply(v => (System.Collections.Immutable.ImmutableArray<object>)v)
            .Apply(ids => System.Linq.Enumerable.ToList(System.Linq.Enumerable.Select(ids, x => (string)x))),
        Tags = tags,
    });

    var finalSnapshotIdentifier = new Random.RandomId("rds-aurora-db-final-snapshot-identifier", new()
    {
        Prefix = "snapshot-",
        ByteLength = 6,
    });

    var db = new Aws.Rds.Cluster("rds-aurora-db-cluster", new()
    {
        BackupRetentionPeriod = 7,
        DatabaseName = "pulumi",
        CopyTagsToSnapshot = true,
        DbSubnetGroupName = subnetGroup.Id,
        Engine = engine,
        EngineVersion = engineVersion,
        MasterUsername = "pulumi",
        MasterPassword = password.Result,
        StorageEncrypted = true,
        VpcSecurityGroupIds = { cluster.RequireOutput("nodeSecurityGroupId").Apply(v => (string)v) },
        FinalSnapshotIdentifier = finalSnapshotIdentifier.Hex,
        Tags = tags,
    }, new CustomResourceOptions
    {
        Protect = true,
    });

    var parameterGroup = new Aws.Rds.ParameterGroup("database-instance-options", new()
    {
        Family = "aurora-mysql8.0",
        Parameters =
        {
            new Aws.Rds.Inputs.ParameterGroupParameterArgs { Name = "slow_query_log", Value = "1" },
            new Aws.Rds.Inputs.ParameterGroupParameterArgs { Name = "long_query_time", Value = "4.9" },
            new Aws.Rds.Inputs.ParameterGroupParameterArgs { Name = "log_queries_not_using_indexes", Value = "1" },
            new Aws.Rds.Inputs.ParameterGroupParameterArgs { Name = "general_log", Value = "1" },
            new Aws.Rds.Inputs.ParameterGroupParameterArgs { Name = "log_output", Value = "FILE" },
            new Aws.Rds.Inputs.ParameterGroupParameterArgs
            {
                Name = "sql_mode",
                Value = "ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION",
            },
        },
        Tags = tags,
    });

    for (var i = 0; i < replicas; i++)
    {
        new Aws.Rds.ClusterInstance($"databaseInstance-{i}", new()
        {
            ClusterIdentifier = db.Id,
            Engine = Pulumi.Aws.Rds.EngineType.AuroraMysql,
            EngineVersion = engineVersion,
            InstanceClass = instanceType,
            DbParameterGroupName = parameterGroup.Name,
            MonitoringInterval = 5,
            MonitoringRoleArn = iam.RequireOutput("databaseMonitoringRoleArn").Apply(v => (string)v),
            Tags = tags,
        }, new CustomResourceOptions
        {
            Protect = true,
        });
    }

    return new Dictionary<string, object?>
    {
        ["dbConn"] = new Dictionary<string, object?>
        {
            ["host"] = db.Endpoint,
            ["port"] = db.Port.Apply(p => p.ToString()),
            ["username"] = db.MasterUsername,
            ["password"] = Output.CreateSecret(password.Result),
        },
    };
});
