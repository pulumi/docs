using System.Collections.Generic;
using System.IO;
using System.Text.Json;
using Pulumi;
using Aws = Pulumi.Aws;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var baseName = config.Require("baseName");

    string AssumeRolePolicy(string service) => JsonSerializer.Serialize(new Dictionary<string, object>
    {
        ["Version"] = "2012-10-17",
        ["Statement"] = new[]
        {
            new Dictionary<string, object>
            {
                ["Action"] = "sts:AssumeRole",
                ["Effect"] = "Allow",
                ["Principal"] = new Dictionary<string, string> { ["Service"] = service },
            },
        },
    });

    void Attach(string name, Aws.Iam.Role role, Input<string> policyArn) =>
        new Aws.Iam.RolePolicyAttachment(name, new()
        {
            Role = role.Name,
            PolicyArn = policyArn,
        });

    var eksServiceRole = new Aws.Iam.Role($"{baseName}-eksRole", new()
    {
        Description = "Allows EKS to manage clusters on your behalf.",
        AssumeRolePolicy = AssumeRolePolicy("eks.amazonaws.com"),
    });
    Attach($"{baseName}-eksClusterPolicy", eksServiceRole, "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy");

    var eksInstanceRole = new Aws.Iam.Role($"{baseName}-instanceRole", new()
    {
        AssumeRolePolicy = AssumeRolePolicy("ec2.amazonaws.com"),
    });

    var instancePolicyArns = new[]
    {
        "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
        "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
        "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",
        "arn:aws:iam::aws:policy/AmazonS3FullAccess",
    };
    for (var i = 0; i < instancePolicyArns.Length; i++)
    {
        Attach($"{baseName}-instancePolicy-{i}", eksInstanceRole, instancePolicyArns[i]);
    }

    var albControllerPolicy = new Aws.Iam.Policy($"{baseName}-albControllerPolicy", new()
    {
        PolicyDocument = File.ReadAllText("alb-controller-policy.json"),
    });
    Attach($"{baseName}-albControllerPolicy", eksInstanceRole, albControllerPolicy.Arn);

    var opensearchPolicy = new Aws.Iam.Policy($"{baseName}-opensearchPolicy", new()
    {
        PolicyDocument = @"{""Version"": ""2012-10-17"", ""Statement"": [{""Action"": [""es:*""], ""Effect"": ""Allow"", ""Resource"": ""*""}]}",
    });
    Attach($"{baseName}-opensearchPolicy", eksInstanceRole, opensearchPolicy.Arn);

    var databaseMonitoringRole = new Aws.Iam.Role($"{baseName}-databaseMonitoringRole", new()
    {
        AssumeRolePolicy = AssumeRolePolicy("monitoring.rds.amazonaws.com"),
    });
    Attach($"{baseName}-databaseMonitoringPolicy", databaseMonitoringRole,
        "arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole");

    return new Dictionary<string, object?>
    {
        ["eksServiceRoleName"] = eksServiceRole.Name,
        ["eksServiceRoleArn"] = eksServiceRole.Arn,
        ["eksInstanceRoleName"] = eksInstanceRole.Name,
        ["eksInstanceRoleArn"] = eksInstanceRole.Arn,
        ["databaseMonitoringRoleArn"] = databaseMonitoringRole.Arn,
    };
});
