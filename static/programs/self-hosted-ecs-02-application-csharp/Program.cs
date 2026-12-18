using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using Pulumi;
using Aws = Pulumi.Aws;
using Random = Pulumi.Random;
using Tls = Pulumi.Tls;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var vpcId = config.Require("vpcId");
    var publicSubnetIds = config.RequireObject<string[]>("publicSubnetIds");
    var privateSubnetIds = config.RequireObject<string[]>("privateSubnetIds");
    var apiDomain = config.Require("apiDomain");
    var consoleDomain = config.Require("consoleDomain");
    var imageTag = config.Require("imageTag");
    var samlSsoEnabled = config.Get("samlSsoEnabled") ?? "false";
    var protect = new CustomResourceOptions { Protect = true };

    var database = new StackReference($"{Deployment.Instance.OrganizationName}/selfhosted-ecs-01-database/{Deployment.Instance.StackName}");
    Output<string> DbOut(string key) => database.RequireOutput(key).Apply(v => (string)v);
    var region = Aws.GetRegion.Invoke().Apply(r => r.Region);

    var checkpointsBucket = new Aws.S3.Bucket("pulumi-checkpoints", new(), protect);
    var policyPacksBucket = new Aws.S3.Bucket("pulumi-policypacks", new(), protect);
    var metadataBucket = new Aws.S3.Bucket("pulumi-service-metadata", new(), protect);
    var buckets = new[] { checkpointsBucket, policyPacksBucket, metadataBucket };

    var kmsKey = new Aws.Kms.Key("pulumi-secrets", new()
    {
        Description = "Encrypts secrets stored by self-hosted Pulumi Cloud",
        EnableKeyRotation = true,
    }, protect);

    var samlKey = new Tls.PrivateKey("saml", new() { Algorithm = "RSA", RsaBits = 4096 });
    var samlCert = new Tls.SelfSignedCert("saml", new()
    {
        AllowedUses = { "cert_signing" },
        PrivateKeyPem = samlKey.PrivateKeyPem,
        Subject = new Tls.Inputs.SelfSignedCertSubjectArgs { CommonName = apiDomain },
        ValidityPeriodHours = 365 * 24,
    });

    Output<string> OidcKeySet(string name)
    {
        var keyId = new Random.RandomId($"{name}-key-id", new() { ByteLength = 32 }, protect);
        var key = new Tls.PrivateKey($"{name}-key-pair", new() { Algorithm = "RSA", RsaBits = 4096 }, protect);
        return Output.Tuple(keyId.Hex, key.PrivateKeyPem).Apply(t =>
            JsonSerializer.Serialize(new[] { new { kid = t.Item1, privateKeyPem = t.Item2 } }));
    }

    var appSecret = new Aws.SecretsManager.Secret("pulumi-selfhosted", new()
    {
        Description = "Secrets for self-hosted Pulumi Cloud",
    });
    new Aws.SecretsManager.SecretVersion("pulumi-selfhosted", new()
    {
        SecretId = appSecret.Id,
        SecretString = Output.CreateSecret(Output.All(
                config.RequireSecret("licenseKey"), DbOut("dbPassword"), samlCert.CertPem, samlKey.PrivateKeyPem,
                OidcKeySet("oidc-jwk-0"), OidcKeySet("oidc-v2-jwk-0"))
            .Apply(v => JsonSerializer.Serialize(new Dictionary<string, string>
            {
                ["licenseKey"] = v[0],
                ["dbPassword"] = v[1],
                ["samlPublicKey"] = v[2],
                ["samlPrivateKey"] = v[3],
                ["oidcKeys"] = v[4],
                ["oidcKeysV2"] = v[5],
            }))),
    });

    var logGroup = new Aws.CloudWatch.LogGroup("pulumi-selfhosted", new() { RetentionInDays = 30 });

    const string assumeEcsTasks = """{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}""";

    var executionRole = new Aws.Iam.Role("pulumi-execution", new() { AssumeRolePolicy = assumeEcsTasks });
    new Aws.Iam.RolePolicyAttachment("pulumi-execution", new()
    {
        Role = executionRole.Name,
        PolicyArn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy",
    });
    new Aws.Iam.RolePolicy("pulumi-execution-secrets", new()
    {
        Role = executionRole.Name,
        Policy = appSecret.Arn.Apply(arn => JsonSerializer.Serialize(new
        {
            Version = "2012-10-17",
            Statement = new[] { new { Effect = "Allow", Action = "secretsmanager:GetSecretValue", Resource = arn } },
        })),
    });

    var apiTaskRole = new Aws.Iam.Role("pulumi-api-task", new() { AssumeRolePolicy = assumeEcsTasks });
    new Aws.Iam.RolePolicy("pulumi-api-task", new()
    {
        Role = apiTaskRole.Name,
        Policy = Output.Tuple(Output.All(buckets.Select(b => b.Arn)), kmsKey.Arn).Apply(t => JsonSerializer.Serialize(new
        {
            Version = "2012-10-17",
            Statement = new object[]
            {
                new
                {
                    Effect = "Allow",
                    Action = new[] { "s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject" },
                    Resource = t.Item1.SelectMany(arn => new[] { arn, $"{arn}/*" }).ToArray(),
                },
                new
                {
                    Effect = "Allow",
                    Action = new[] { "kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey", "kms:GenerateDataKeyWithoutPlaintext" },
                    Resource = t.Item2,
                },
            },
        })),
    });

    var allEgress = new Aws.Ec2.Inputs.SecurityGroupEgressArgs { Protocol = "-1", FromPort = 0, ToPort = 0, CidrBlocks = { "0.0.0.0/0" } };
    var albSecurityGroup = new Aws.Ec2.SecurityGroup("pulumi-alb", new()
    {
        VpcId = vpcId,
        Ingress =
        {
            new Aws.Ec2.Inputs.SecurityGroupIngressArgs { Protocol = "tcp", FromPort = 443, ToPort = 443, CidrBlocks = { "0.0.0.0/0" } },
            new Aws.Ec2.Inputs.SecurityGroupIngressArgs { Protocol = "tcp", FromPort = 80, ToPort = 80, CidrBlocks = { "0.0.0.0/0" } },
        },
        Egress = { allEgress },
    });
    Aws.Ec2.SecurityGroup TaskSecurityGroup(string name, int port) => new(name, new()
    {
        VpcId = vpcId,
        Ingress = { new Aws.Ec2.Inputs.SecurityGroupIngressArgs { Protocol = "tcp", FromPort = port, ToPort = port, SecurityGroups = { albSecurityGroup.Id } } },
        Egress = { allEgress },
    });
    var apiSecurityGroup = TaskSecurityGroup("pulumi-api", 8080);
    var consoleSecurityGroup = TaskSecurityGroup("pulumi-console", 3000);

    new Aws.Ec2.SecurityGroupRule("pulumi-api-to-db", new()
    {
        Type = "ingress",
        SecurityGroupId = DbOut("dbSecurityGroupId"),
        SourceSecurityGroupId = apiSecurityGroup.Id,
        Protocol = "tcp",
        FromPort = 3306,
        ToPort = 3306,
    });

    var loadBalancer = new Aws.LB.LoadBalancer("pulumi", new()
    {
        LoadBalancerType = "application",
        Subnets = publicSubnetIds,
        SecurityGroups = { albSecurityGroup.Id },
    });

    Aws.LB.TargetGroup TargetGroup(string name, int port, string healthPath) => new(name, new()
    {
        VpcId = vpcId,
        Port = port,
        Protocol = "HTTP",
        TargetType = "ip",
        HealthCheck = new Aws.LB.Inputs.TargetGroupHealthCheckArgs { Path = healthPath, Matcher = "200" },
    });
    var apiTargetGroup = TargetGroup("pulumi-api", 8080, "/api/status");
    var consoleTargetGroup = TargetGroup("pulumi-console", 3000, "/");

    var httpsListener = new Aws.LB.Listener("pulumi-https", new()
    {
        LoadBalancerArn = loadBalancer.Arn,
        Port = 443,
        Protocol = "HTTPS",
        SslPolicy = "ELBSecurityPolicy-TLS13-1-2-2021-06",
        CertificateArn = config.Require("acmCertificateArn"),
        DefaultActions =
        {
            new Aws.LB.Inputs.ListenerDefaultActionArgs
            {
                Type = "fixed-response",
                FixedResponse = new Aws.LB.Inputs.ListenerDefaultActionFixedResponseArgs { ContentType = "text/plain", StatusCode = "404" },
            },
        },
    });
    new Aws.LB.Listener("pulumi-http", new()
    {
        LoadBalancerArn = loadBalancer.Arn,
        Port = 80,
        Protocol = "HTTP",
        DefaultActions =
        {
            new Aws.LB.Inputs.ListenerDefaultActionArgs
            {
                Type = "redirect",
                Redirect = new Aws.LB.Inputs.ListenerDefaultActionRedirectArgs { Protocol = "HTTPS", Port = "443", StatusCode = "HTTP_301" },
            },
        },
    });
    Aws.LB.ListenerRule HostRule(string name, int priority, string host, Aws.LB.TargetGroup tg) => new(name, new()
    {
        ListenerArn = httpsListener.Arn,
        Priority = priority,
        Conditions = { new Aws.LB.Inputs.ListenerRuleConditionArgs { HostHeader = new Aws.LB.Inputs.ListenerRuleConditionHostHeaderArgs { Values = { host } } } },
        Actions = { new Aws.LB.Inputs.ListenerRuleActionArgs { Type = "forward", TargetGroupArn = tg.Arn } },
    });
    var apiRule = HostRule("pulumi-api", 10, apiDomain, apiTargetGroup);
    var consoleRule = HostRule("pulumi-console", 20, consoleDomain, consoleTargetGroup);

    var cluster = new Aws.Ecs.Cluster("pulumi-selfhosted", new()
    {
        Settings = { new Aws.Ecs.Inputs.ClusterSettingArgs { Name = "containerInsights", Value = "enabled" } },
    });

    static object Env(string name, string value) => new { name, value };
    static object Secret(string arn, string name, string key) => new { name, valueFrom = $"{arn}:{key}::" };
    static object Logs(string group, string region, string prefix) => new
    {
        logDriver = "awslogs",
        options = new Dictionary<string, string> { ["awslogs-group"] = group, ["awslogs-region"] = region, ["awslogs-stream-prefix"] = prefix },
    };

    var apiTask = new Aws.Ecs.TaskDefinition("pulumi-api", new()
    {
        Family = "pulumi-api",
        RequiresCompatibilities = { "FARGATE" },
        NetworkMode = "awsvpc",
        Cpu = "2048",
        Memory = "4096",
        ExecutionRoleArn = executionRole.Arn,
        TaskRoleArn = apiTaskRole.Arn,
        ContainerDefinitions = Output.All(DbOut("dbEndpoint"), DbOut("dbUsername"), kmsKey.Arn, region, logGroup.Name, appSecret.Arn,
                checkpointsBucket.BucketName, policyPacksBucket.BucketName, metadataBucket.BucketName)
            .Apply(v =>
            {
                var (endpoint, username, kmsArn, awsRegion, group, secretArn) = (v[0], v[1], v[2], v[3], v[4], v[5]);
                var dbAddress = $"{endpoint}:3306";
                return JsonSerializer.Serialize(new object[]
                {
                    new
                    {
                        name = "pulumi-migration",
                        image = $"pulumi/migrations:{imageTag}",
                        essential = false,
                        environment = new[]
                        {
                            Env("PULUMI_DATABASE_ENDPOINT", dbAddress),
                            Env("PULUMI_DATABASE_PING_ENDPOINT", endpoint),
                            Env("MYSQL_ROOT_USERNAME", username),
                            Env("RUN_MIGRATIONS_EXTERNALLY", "true"),
                        },
                        secrets = new[] { Secret(secretArn, "MYSQL_ROOT_PASSWORD", "dbPassword") },
                        logConfiguration = Logs(group, awsRegion, "migration"),
                    },
                    new
                    {
                        name = "pulumi-api",
                        image = $"pulumi/service:{imageTag}",
                        essential = true,
                        dependsOn = new[] { new { containerName = "pulumi-migration", condition = "SUCCESS" } },
                        portMappings = new[] { new { containerPort = 8080, protocol = "tcp" } },
                        environment = new[]
                        {
                            Env("PULUMI_ENTERPRISE", "true"),
                            Env("PULUMI_API_DOMAIN", apiDomain),
                            Env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                            Env("PULUMI_DATABASE_ENDPOINT", dbAddress),
                            Env("PULUMI_DATABASE_USER_NAME", username),
                            Env("PULUMI_DATABASE_NAME", "pulumi"),
                            Env("PULUMI_KMS_KEY", kmsArn),
                            Env("AWS_REGION", awsRegion),
                            Env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", $"s3://{v[6]}"),
                            Env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", $"s3://{v[7]}"),
                            Env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", $"s3://{v[8]}"),
                        },
                        secrets = new[]
                        {
                            Secret(secretArn, "PULUMI_LICENSE_KEY", "licenseKey"),
                            Secret(secretArn, "PULUMI_DATABASE_USER_PASSWORD", "dbPassword"),
                            Secret(secretArn, "SAML_CERTIFICATE_PUBLIC_KEY", "samlPublicKey"),
                            Secret(secretArn, "SAML_CERTIFICATE_PRIVATE_KEY", "samlPrivateKey"),
                            Secret(secretArn, "OIDC_KEYS", "oidcKeys"),
                            Secret(secretArn, "OIDC_KEYS_V2", "oidcKeysV2"),
                        },
                        logConfiguration = Logs(group, awsRegion, "api"),
                    },
                });
            }),
    });

    var consoleTask = new Aws.Ecs.TaskDefinition("pulumi-console", new()
    {
        Family = "pulumi-console",
        RequiresCompatibilities = { "FARGATE" },
        NetworkMode = "awsvpc",
        Cpu = "1024",
        Memory = "2048",
        ExecutionRoleArn = executionRole.Arn,
        ContainerDefinitions = Output.Tuple(region, logGroup.Name).Apply(t => JsonSerializer.Serialize(new[]
        {
            new
            {
                name = "pulumi-console",
                image = $"pulumi/console:{imageTag}",
                essential = true,
                portMappings = new[] { new { containerPort = 3000, protocol = "tcp" } },
                environment = new[]
                {
                    Env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                    Env("PULUMI_HOMEPAGE_DOMAIN", consoleDomain),
                    Env("PULUMI_API", $"https://{apiDomain}"),
                    Env("SAML_SSO_ENABLED", samlSsoEnabled),
                },
                logConfiguration = Logs(t.Item2, t.Item1, "console"),
            },
        })),
    });

    void Service(string name, Aws.Ecs.TaskDefinition task, int count, Aws.Ec2.SecurityGroup sg, Aws.LB.TargetGroup tg, int port, Aws.LB.ListenerRule rule) =>
        new Aws.Ecs.Service(name, new()
        {
            Cluster = cluster.Arn,
            TaskDefinition = task.Arn,
            DesiredCount = count,
            LaunchType = "FARGATE",
            HealthCheckGracePeriodSeconds = 300,
            NetworkConfiguration = new Aws.Ecs.Inputs.ServiceNetworkConfigurationArgs
            {
                Subnets = privateSubnetIds,
                SecurityGroups = { sg.Id },
                AssignPublicIp = false,
            },
            LoadBalancers = { new Aws.Ecs.Inputs.ServiceLoadBalancerArgs { TargetGroupArn = tg.Arn, ContainerName = name, ContainerPort = port } },
        }, new CustomResourceOptions { DependsOn = { rule } });

    Service("pulumi-api", apiTask, config.GetInt32("apiDesiredCount") ?? 2, apiSecurityGroup, apiTargetGroup, 8080, apiRule);
    Service("pulumi-console", consoleTask, config.GetInt32("consoleDesiredCount") ?? 2, consoleSecurityGroup, consoleTargetGroup, 3000, consoleRule);

    foreach (var (name, host) in new[] { ("api", apiDomain), ("console", consoleDomain) })
    {
        new Aws.Route53.Record($"pulumi-{name}", new()
        {
            ZoneId = config.Require("hostedZoneId"),
            Name = host,
            Type = "A",
            Aliases = { new Aws.Route53.Inputs.RecordAliasArgs { Name = loadBalancer.DnsName, ZoneId = loadBalancer.ZoneId, EvaluateTargetHealth = true } },
        });
    }

    return new Dictionary<string, object?>
    {
        ["serviceUrl"] = $"https://{apiDomain}",
        ["consoleUrl"] = $"https://{consoleDomain}",
        ["loadBalancerDnsName"] = loadBalancer.DnsName,
    };
});
