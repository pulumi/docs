using System.Collections.Generic;
using System.Linq;
using System.Collections.Immutable;
using Pulumi;
using Aws = Pulumi.Aws;
using Eks = Pulumi.Eks;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var baseName = config.Require("baseName");
    var standardInstanceType = config.Get("standardNodeGroupInstanceType") ?? "t3.xlarge";
    var pulumiInstanceType = config.Get("pulumiNodeGroupInstanceType") ?? "t3.xlarge";

    var org = Deployment.Instance.OrganizationName;
    var stack = Deployment.Instance.StackName;
    var iam = new StackReference($"{org}/selfhosted-01-iam/{stack}");
    var network = new StackReference($"{org}/selfhosted-02-networking/{stack}");

    var eksServiceRole = Aws.Iam.Role.Get("eksServiceRole",
        iam.RequireOutput("eksServiceRoleName").Apply(v => (string)v));
    var eksInstanceRole = Aws.Iam.Role.Get("eksInstanceRole",
        iam.RequireOutput("eksInstanceRoleName").Apply(v => (string)v));
    var privateSubnetIds = network.RequireOutput("privateSubnetIds")
        .Apply(v => ((ImmutableArray<object>)v).Select(x => (string)x).ToImmutableArray());
    var publicSubnetIds = network.RequireOutput("publicSubnetIds")
        .Apply(v => ((ImmutableArray<object>)v).Select(x => (string)x).ToImmutableArray());
    var tags = new Dictionary<string, string>
    {
        ["Project"] = "pulumi-k8s-aws-cluster",
        ["Owner"] = "pulumi",
    };

    var cluster = new Eks.Cluster(baseName, new()
    {
        Name = network.RequireOutput("clusterName").Apply(v => (string)v),
        AuthenticationMode = Eks.AuthenticationMode.Api,
        ServiceRole = eksServiceRole,
        InstanceRole = eksInstanceRole,
        VpcId = network.RequireOutput("vpcId").Apply(v => (string)v),
        PublicSubnetIds = publicSubnetIds,
        PrivateSubnetIds = privateSubnetIds,
        NodeAssociatePublicIpAddress = false,
        SkipDefaultNodeGroup = true,
        Version = config.Get("clusterVersion") ?? "1.34",
        CreateOidcProvider = false,
        EnabledClusterLogTypes = { "api", "audit", "authenticator", "controllerManager", "scheduler" },
        Tags = tags,
    }, new ComponentResourceOptions
    {
        Protect = true,
    });

    var launchTemplate = new Aws.Ec2.LaunchTemplate($"{baseName}-ng-managed-launch-template", new()
    {
        VpcSecurityGroupIds = { cluster.NodeSecurityGroupId },
        MetadataOptions = new Aws.Ec2.Inputs.LaunchTemplateMetadataOptionsArgs
        {
            HttpTokens = config.Get("httpTokens") ?? "required",
            HttpPutResponseHopLimit = config.GetInt32("httpPutResponseHopLimit") ?? 2,
        },
    });

    Aws.Eks.Inputs.NodeGroupLaunchTemplateArgs LaunchTemplateSpec() => new()
    {
        Id = launchTemplate.Id,
        Version = launchTemplate.LatestVersion.Apply(v => v.ToString()),
    };

    new Eks.ManagedNodeGroup($"{baseName}-ng-managed-standard", new()
    {
        Cluster = cluster,
        InstanceTypes = { standardInstanceType },
        LaunchTemplate = LaunchTemplateSpec(),
        NodeRoleArn = eksInstanceRole.Arn,
        SubnetIds = privateSubnetIds,
        ScalingConfig = new Aws.Eks.Inputs.NodeGroupScalingConfigArgs
        {
            DesiredSize = config.GetInt32("standardNodeGroupDesiredCapacity") ?? 2,
            MinSize = config.GetInt32("standardNodeGroupMinSize") ?? 2,
            MaxSize = config.GetInt32("standardNodeGroupMaxSize") ?? 5,
        },
        Tags = tags,
    });

    new Eks.ManagedNodeGroup($"{baseName}-ng-managed-pulumi", new()
    {
        Cluster = cluster,
        InstanceTypes = { pulumiInstanceType },
        LaunchTemplate = LaunchTemplateSpec(),
        NodeRoleArn = eksInstanceRole.Arn,
        SubnetIds = privateSubnetIds,
        ScalingConfig = new Aws.Eks.Inputs.NodeGroupScalingConfigArgs
        {
            DesiredSize = config.GetInt32("pulumiNodeGroupDesiredCapacity") ?? 3,
            MinSize = config.GetInt32("pulumiNodeGroupMinSize") ?? 3,
            MaxSize = config.GetInt32("pulumiNodeGroupMaxSize") ?? 5,
        },
        Labels = { ["self-hosted-pulumi"] = "true" },
        Taints =
        {
            new Aws.Eks.Inputs.NodeGroupTaintArgs
            {
                Key = "self-hosted-pulumi",
                Value = "true",
                Effect = "NO_SCHEDULE",
            },
        },
        Tags = tags,
    });

    return new Dictionary<string, object?>
    {
        ["kubeconfig"] = Output.CreateSecret(cluster.KubeconfigJson),
        ["clusterName"] = cluster.EksCluster.Apply(c => c.Name),
        ["region"] = new Config("aws").Get("region"),
        ["nodeSecurityGroupId"] = cluster.NodeSecurityGroupId,
        ["nodeGroupInstanceType"] = pulumiInstanceType,
    };
});
