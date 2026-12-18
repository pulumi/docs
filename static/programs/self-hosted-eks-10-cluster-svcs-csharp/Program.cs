using System.Collections.Generic;
using Pulumi;
using Aws = Pulumi.Aws;
using Kubernetes = Pulumi.Kubernetes;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var baseName = config.Require("baseName");

    var org = Deployment.Instance.OrganizationName;
    var stack = Deployment.Instance.StackName;
    var network = new StackReference($"{org}/selfhosted-02-networking/{stack}");
    var cluster = new StackReference($"{org}/selfhosted-05-ekscluster/{stack}");

    var clusterName = cluster.RequireOutput("clusterName").Apply(v => (string)v);
    var vpcId = network.RequireOutput("vpcId").Apply(v => (string)v);
    var nodeSecurityGroupId = cluster.RequireOutput("nodeSecurityGroupId").Apply(v => (string)v);

    var provider = new Kubernetes.Provider("provider", new()
    {
        KubeConfig = cluster.RequireOutput("kubeconfig").Apply(v => (string)v),
        DeleteUnreachable = true,
    });

    new Aws.Eks.Addon("coreDns", new()
    {
        AddonName = "coredns",
        ClusterName = clusterName,
        AddonVersion = "v1.11.4-eksbuild.2",
    });

    var albSecurityGroup = new Aws.Ec2.SecurityGroup($"{baseName}-albSecurityGroup", new()
    {
        VpcId = vpcId,
        RevokeRulesOnDelete = true,
        Tags = clusterName.Apply(name => new Dictionary<string, string>
        {
            ["Name"] = $"{baseName}-albSecurityGroup",
            [$"kubernetes.io/cluster/{name}"] = "owned",
        }),
    });

    new Aws.Ec2.SecurityGroupRule($"{baseName}-nodeAlbIngressRule", new()
    {
        Description = "Allow ALBs to communicate with workers",
        Type = "ingress",
        FromPort = 0,
        ToPort = 65535,
        Protocol = "tcp",
        SecurityGroupId = nodeSecurityGroupId,
        SourceSecurityGroupId = albSecurityGroup.Id,
    });

    new Aws.Ec2.SecurityGroupRule($"{baseName}-albInternetEgressRule", new()
    {
        Description = "Allow external internet access",
        Type = "egress",
        FromPort = 0,
        ToPort = 0,
        Protocol = "-1",
        CidrBlocks = { "0.0.0.0/0" },
        SecurityGroupId = albSecurityGroup.Id,
    });

    foreach (var port in new[] { 80, 443 })
    {
        new Aws.Ec2.SecurityGroupRule($"{baseName}-albInternetIngressRule-{port}", new()
        {
            Description = $"Allow internet clients to reach the ALBs on port {port}",
            Type = "ingress",
            FromPort = port,
            ToPort = port,
            Protocol = "tcp",
            CidrBlocks = { "0.0.0.0/0" },
            SecurityGroupId = albSecurityGroup.Id,
        });
    }

    var albServiceAccount = new Kubernetes.Core.V1.ServiceAccount("albServiceAccount", new()
    {
        Metadata = new Kubernetes.Types.Inputs.Meta.V1.ObjectMetaArgs
        {
            Name = "aws-load-balancer-controller",
            Namespace = "kube-system",
        },
    }, new CustomResourceOptions
    {
        Provider = provider,
    });

    new Kubernetes.Helm.V3.Release("albhelm", new()
    {
        Chart = "aws-load-balancer-controller",
        Version = "1.10.1",
        Namespace = "kube-system",
        RepositoryOpts = new Kubernetes.Types.Inputs.Helm.V3.RepositoryOptsArgs
        {
            Repo = "https://aws.github.io/eks-charts",
        },
        Values =
        {
            ["clusterName"] = clusterName,
            ["vpcId"] = vpcId,
            ["serviceAccount"] = new Dictionary<string, object>
            {
                ["create"] = false,
                ["name"] = albServiceAccount.Metadata.Apply(m => m.Name),
            },
        },
    }, new CustomResourceOptions
    {
        Provider = provider,
    });

    return new Dictionary<string, object?>
    {
        ["albSecurityGroupId"] = albSecurityGroup.Id,
    };
});
