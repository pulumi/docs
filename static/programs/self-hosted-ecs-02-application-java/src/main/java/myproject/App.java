package myproject;

import com.google.gson.Gson;
import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.AwsFunctions;
import com.pulumi.aws.cloudwatch.LogGroup;
import com.pulumi.aws.cloudwatch.LogGroupArgs;
import com.pulumi.aws.ec2.SecurityGroup;
import com.pulumi.aws.ec2.SecurityGroupArgs;
import com.pulumi.aws.ec2.SecurityGroupRule;
import com.pulumi.aws.ec2.SecurityGroupRuleArgs;
import com.pulumi.aws.ec2.inputs.SecurityGroupEgressArgs;
import com.pulumi.aws.ec2.inputs.SecurityGroupIngressArgs;
import com.pulumi.aws.ecs.Cluster;
import com.pulumi.aws.ecs.ClusterArgs;
import com.pulumi.aws.ecs.Service;
import com.pulumi.aws.ecs.ServiceArgs;
import com.pulumi.aws.ecs.TaskDefinition;
import com.pulumi.aws.ecs.TaskDefinitionArgs;
import com.pulumi.aws.ecs.inputs.ClusterSettingArgs;
import com.pulumi.aws.ecs.inputs.ServiceLoadBalancerArgs;
import com.pulumi.aws.ecs.inputs.ServiceNetworkConfigurationArgs;
import com.pulumi.aws.iam.Role;
import com.pulumi.aws.iam.RoleArgs;
import com.pulumi.aws.iam.RolePolicy;
import com.pulumi.aws.iam.RolePolicyArgs;
import com.pulumi.aws.iam.RolePolicyAttachment;
import com.pulumi.aws.iam.RolePolicyAttachmentArgs;
import com.pulumi.aws.inputs.GetRegionArgs;
import com.pulumi.aws.kms.Key;
import com.pulumi.aws.kms.KeyArgs;
import com.pulumi.aws.lb.Listener;
import com.pulumi.aws.lb.ListenerArgs;
import com.pulumi.aws.lb.ListenerRule;
import com.pulumi.aws.lb.ListenerRuleArgs;
import com.pulumi.aws.lb.LoadBalancer;
import com.pulumi.aws.lb.LoadBalancerArgs;
import com.pulumi.aws.lb.TargetGroup;
import com.pulumi.aws.lb.TargetGroupArgs;
import com.pulumi.aws.lb.inputs.ListenerDefaultActionArgs;
import com.pulumi.aws.lb.inputs.ListenerDefaultActionFixedResponseArgs;
import com.pulumi.aws.lb.inputs.ListenerDefaultActionRedirectArgs;
import com.pulumi.aws.lb.inputs.ListenerRuleActionArgs;
import com.pulumi.aws.lb.inputs.ListenerRuleConditionArgs;
import com.pulumi.aws.lb.inputs.ListenerRuleConditionHostHeaderArgs;
import com.pulumi.aws.lb.inputs.TargetGroupHealthCheckArgs;
import com.pulumi.aws.route53.Record;
import com.pulumi.aws.route53.RecordArgs;
import com.pulumi.aws.route53.inputs.RecordAliasArgs;
import com.pulumi.aws.s3.Bucket;
import com.pulumi.aws.secretsmanager.Secret;
import com.pulumi.aws.secretsmanager.SecretArgs;
import com.pulumi.aws.secretsmanager.SecretVersion;
import com.pulumi.aws.secretsmanager.SecretVersionArgs;
import com.pulumi.core.Output;
import com.pulumi.random.RandomId;
import com.pulumi.random.RandomIdArgs;
import com.pulumi.resources.CustomResourceOptions;
import com.pulumi.resources.StackReference;
import com.pulumi.tls.PrivateKey;
import com.pulumi.tls.PrivateKeyArgs;
import com.pulumi.tls.SelfSignedCert;
import com.pulumi.tls.SelfSignedCertArgs;
import com.pulumi.tls.inputs.SelfSignedCertSubjectArgs;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

public class App {
    private static final Gson GSON = new Gson();
    private static final String ASSUME_ECS_TASKS = "{\"Version\":\"2012-10-17\",\"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"ecs-tasks.amazonaws.com\"},\"Action\":\"sts:AssumeRole\"}]}";

    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    static Map<String, String> env(String name, String value) {
        return Map.of("name", name, "value", value);
    }

    static Map<String, String> secret(String arn, String name, String key) {
        return Map.of("name", name, "valueFrom", arn + ":" + key + "::");
    }

    static Map<String, Object> logs(String group, String region, String prefix) {
        return Map.of("logDriver", "awslogs", "options", Map.of(
            "awslogs-group", group, "awslogs-region", region, "awslogs-stream-prefix", prefix));
    }

    @SuppressWarnings("unchecked")
    public static void stack(Context ctx) {
        var config = ctx.config();
        var vpcId = config.require("vpcId");
        var publicSubnetIds = (List<String>) config.requireObject("publicSubnetIds", List.class);
        var privateSubnetIds = (List<String>) config.requireObject("privateSubnetIds", List.class);
        var apiDomain = config.require("apiDomain");
        var consoleDomain = config.require("consoleDomain");
        var imageTag = config.require("imageTag");
        var samlSsoEnabled = config.get("samlSsoEnabled").orElse("false");
        var protect = CustomResourceOptions.builder().protect(true).build();

        var database = new StackReference(ctx.organizationName() + "/selfhosted-ecs-01-database/" + ctx.stackName());
        java.util.function.Function<String, Output<String>> dbOut = key -> database.requireOutput(key).applyValue(Object::toString);
        var region = AwsFunctions.getRegion(GetRegionArgs.builder().build()).applyValue(r -> r.region());

        var checkpointsBucket = new Bucket("pulumi-checkpoints", null, protect);
        var policyPacksBucket = new Bucket("pulumi-policypacks", null, protect);
        var metadataBucket = new Bucket("pulumi-service-metadata", null, protect);
        var buckets = List.of(checkpointsBucket, policyPacksBucket, metadataBucket);

        var kmsKey = new Key("pulumi-secrets", KeyArgs.builder()
            .description("Encrypts secrets stored by self-hosted Pulumi Cloud")
            .enableKeyRotation(true)
            .build(), protect);

        var samlKey = new PrivateKey("saml", PrivateKeyArgs.builder().algorithm("RSA").rsaBits(4096).build());
        var samlCert = new SelfSignedCert("saml", SelfSignedCertArgs.builder()
            .allowedUses("cert_signing")
            .privateKeyPem(samlKey.privateKeyPem())
            .subject(SelfSignedCertSubjectArgs.builder().commonName(apiDomain).build())
            .validityPeriodHours(365 * 24)
            .build());

        java.util.function.Function<String, Output<String>> oidcKeySet = name -> {
            var keyId = new RandomId(name + "-key-id", RandomIdArgs.builder().byteLength(32).build(), protect);
            var key = new PrivateKey(name + "-key-pair", PrivateKeyArgs.builder().algorithm("RSA").rsaBits(4096).build(), protect);
            return Output.tuple(keyId.hex(), key.privateKeyPem())
                .applyValue(t -> GSON.toJson(List.of(Map.of("kid", t.t1, "privateKeyPem", t.t2))));
        };

        var appSecret = new Secret("pulumi-selfhosted", SecretArgs.builder()
            .description("Secrets for self-hosted Pulumi Cloud")
            .build());
        new SecretVersion("pulumi-selfhosted", SecretVersionArgs.builder()
            .secretId(appSecret.id())
            .secretString(Output.all(config.requireSecret("licenseKey"), dbOut.apply("dbPassword"), samlCert.certPem(),
                    samlKey.privateKeyPem(), oidcKeySet.apply("oidc-jwk-0"), oidcKeySet.apply("oidc-v2-jwk-0"))
                .applyValue(v -> GSON.toJson(Map.of(
                    "licenseKey", v.get(0),
                    "dbPassword", v.get(1),
                    "samlPublicKey", v.get(2),
                    "samlPrivateKey", v.get(3),
                    "oidcKeys", v.get(4),
                    "oidcKeysV2", v.get(5))))
                .asSecret())
            .build());

        var logGroup = new LogGroup("pulumi-selfhosted", LogGroupArgs.builder().retentionInDays(30).build());

        var executionRole = new Role("pulumi-execution", RoleArgs.builder().assumeRolePolicy(ASSUME_ECS_TASKS).build());
        new RolePolicyAttachment("pulumi-execution", RolePolicyAttachmentArgs.builder()
            .role(executionRole.name())
            .policyArn("arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy")
            .build());
        new RolePolicy("pulumi-execution-secrets", RolePolicyArgs.builder()
            .role(executionRole.name())
            .policy(appSecret.arn().applyValue(arn -> GSON.toJson(Map.of(
                "Version", "2012-10-17",
                "Statement", List.of(Map.of("Effect", "Allow", "Action", "secretsmanager:GetSecretValue", "Resource", arn))))))
            .build());

        var apiTaskRole = new Role("pulumi-api-task", RoleArgs.builder().assumeRolePolicy(ASSUME_ECS_TASKS).build());
        new RolePolicy("pulumi-api-task", RolePolicyArgs.builder()
            .role(apiTaskRole.name())
            .policy(Output.tuple(Output.all(buckets.stream().map(Bucket::arn).toList()), kmsKey.arn()).applyValue(t -> {
                var resources = new ArrayList<String>();
                t.t1.forEach(arn -> { resources.add(arn); resources.add(arn + "/*"); });
                return GSON.toJson(Map.of("Version", "2012-10-17", "Statement", List.of(
                    Map.of("Effect", "Allow",
                        "Action", List.of("s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject"),
                        "Resource", resources),
                    Map.of("Effect", "Allow",
                        "Action", List.of("kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey", "kms:GenerateDataKeyWithoutPlaintext"),
                        "Resource", t.t2))));
            }))
            .build());

        var allEgress = SecurityGroupEgressArgs.builder().protocol("-1").fromPort(0).toPort(0).cidrBlocks("0.0.0.0/0").build();
        var albSecurityGroup = new SecurityGroup("pulumi-alb", SecurityGroupArgs.builder()
            .vpcId(vpcId)
            .ingress(
                SecurityGroupIngressArgs.builder().protocol("tcp").fromPort(443).toPort(443).cidrBlocks("0.0.0.0/0").build(),
                SecurityGroupIngressArgs.builder().protocol("tcp").fromPort(80).toPort(80).cidrBlocks("0.0.0.0/0").build())
            .egress(allEgress)
            .build());
        java.util.function.BiFunction<String, Integer, SecurityGroup> taskSecurityGroup = (name, port) ->
            new SecurityGroup(name, SecurityGroupArgs.builder()
                .vpcId(vpcId)
                .ingress(SecurityGroupIngressArgs.builder()
                    .protocol("tcp").fromPort(port).toPort(port)
                    .securityGroups(albSecurityGroup.id().applyValue(List::of))
                    .build())
                .egress(allEgress)
                .build());
        var apiSecurityGroup = taskSecurityGroup.apply("pulumi-api", 8080);
        var consoleSecurityGroup = taskSecurityGroup.apply("pulumi-console", 3000);

        new SecurityGroupRule("pulumi-api-to-db", SecurityGroupRuleArgs.builder()
            .type("ingress")
            .securityGroupId(dbOut.apply("dbSecurityGroupId"))
            .sourceSecurityGroupId(apiSecurityGroup.id())
            .protocol("tcp")
            .fromPort(3306)
            .toPort(3306)
            .build());

        var loadBalancer = new LoadBalancer("pulumi", LoadBalancerArgs.builder()
            .loadBalancerType("application")
            .subnets(publicSubnetIds)
            .securityGroups(albSecurityGroup.id().applyValue(List::of))
            .build());

        java.util.function.BiFunction<Integer, String, TargetGroupArgs> targetGroupArgs = (port, healthPath) -> TargetGroupArgs.builder()
            .vpcId(vpcId)
            .port(port)
            .protocol("HTTP")
            .targetType("ip")
            .healthCheck(TargetGroupHealthCheckArgs.builder().path(healthPath).matcher("200").build())
            .build();
        var apiTargetGroup = new TargetGroup("pulumi-api", targetGroupArgs.apply(8080, "/api/status"));
        var consoleTargetGroup = new TargetGroup("pulumi-console", targetGroupArgs.apply(3000, "/"));

        var httpsListener = new Listener("pulumi-https", ListenerArgs.builder()
            .loadBalancerArn(loadBalancer.arn())
            .port(443)
            .protocol("HTTPS")
            .sslPolicy("ELBSecurityPolicy-TLS13-1-2-2021-06")
            .certificateArn(config.require("acmCertificateArn"))
            .defaultActions(ListenerDefaultActionArgs.builder()
                .type("fixed-response")
                .fixedResponse(ListenerDefaultActionFixedResponseArgs.builder().contentType("text/plain").statusCode("404").build())
                .build())
            .build());
        new Listener("pulumi-http", ListenerArgs.builder()
            .loadBalancerArn(loadBalancer.arn())
            .port(80)
            .protocol("HTTP")
            .defaultActions(ListenerDefaultActionArgs.builder()
                .type("redirect")
                .redirect(ListenerDefaultActionRedirectArgs.builder().protocol("HTTPS").port("443").statusCode("HTTP_301").build())
                .build())
            .build());

        var apiRule = hostRule("pulumi-api", 10, apiDomain, apiTargetGroup, httpsListener);
        var consoleRule = hostRule("pulumi-console", 20, consoleDomain, consoleTargetGroup, httpsListener);

        var cluster = new Cluster("pulumi-selfhosted", ClusterArgs.builder()
            .settings(ClusterSettingArgs.builder().name("containerInsights").value("enabled").build())
            .build());

        var apiContainers = Output.all(dbOut.apply("dbEndpoint"), dbOut.apply("dbUsername"), kmsKey.arn(), region, logGroup.name(),
                appSecret.arn(), checkpointsBucket.bucket(), policyPacksBucket.bucket(), metadataBucket.bucket())
            .applyValue(v -> {
                var endpoint = v.get(0);
                var username = v.get(1);
                var awsRegion = v.get(3);
                var group = v.get(4);
                var arn = v.get(5);
                var dbAddress = endpoint + ":3306";
                return GSON.toJson(List.of(
                    Map.of(
                        "name", "pulumi-migration",
                        "image", "pulumi/migrations:" + imageTag,
                        "essential", false,
                        "environment", List.of(
                            env("PULUMI_DATABASE_ENDPOINT", dbAddress),
                            env("PULUMI_DATABASE_PING_ENDPOINT", endpoint),
                            env("MYSQL_ROOT_USERNAME", username),
                            env("RUN_MIGRATIONS_EXTERNALLY", "true")),
                        "secrets", List.of(secret(arn, "MYSQL_ROOT_PASSWORD", "dbPassword")),
                        "logConfiguration", logs(group, awsRegion, "migration")),
                    Map.of(
                        "name", "pulumi-api",
                        "image", "pulumi/service:" + imageTag,
                        "essential", true,
                        "dependsOn", List.of(Map.of("containerName", "pulumi-migration", "condition", "SUCCESS")),
                        "portMappings", List.of(Map.of("containerPort", 8080, "protocol", "tcp")),
                        "environment", List.of(
                            env("PULUMI_ENTERPRISE", "true"),
                            env("PULUMI_API_DOMAIN", apiDomain),
                            env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                            env("PULUMI_DATABASE_ENDPOINT", dbAddress),
                            env("PULUMI_DATABASE_USER_NAME", username),
                            env("PULUMI_DATABASE_NAME", "pulumi"),
                            env("PULUMI_KMS_KEY", v.get(2)),
                            env("AWS_REGION", awsRegion),
                            env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", "s3://" + v.get(6)),
                            env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", "s3://" + v.get(7)),
                            env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", "s3://" + v.get(8))),
                        "secrets", List.of(
                            secret(arn, "PULUMI_LICENSE_KEY", "licenseKey"),
                            secret(arn, "PULUMI_DATABASE_USER_PASSWORD", "dbPassword"),
                            secret(arn, "SAML_CERTIFICATE_PUBLIC_KEY", "samlPublicKey"),
                            secret(arn, "SAML_CERTIFICATE_PRIVATE_KEY", "samlPrivateKey"),
                            secret(arn, "OIDC_KEYS", "oidcKeys"),
                            secret(arn, "OIDC_KEYS_V2", "oidcKeysV2")),
                        "logConfiguration", logs(group, awsRegion, "api"))));
            });

        var apiTask = new TaskDefinition("pulumi-api", TaskDefinitionArgs.builder()
            .family("pulumi-api")
            .requiresCompatibilities("FARGATE")
            .networkMode("awsvpc")
            .cpu("2048")
            .memory("4096")
            .executionRoleArn(executionRole.arn())
            .taskRoleArn(apiTaskRole.arn())
            .containerDefinitions(apiContainers)
            .build());

        var consoleTask = new TaskDefinition("pulumi-console", TaskDefinitionArgs.builder()
            .family("pulumi-console")
            .requiresCompatibilities("FARGATE")
            .networkMode("awsvpc")
            .cpu("1024")
            .memory("2048")
            .executionRoleArn(executionRole.arn())
            .containerDefinitions(Output.tuple(region, logGroup.name()).applyValue(t -> GSON.toJson(List.of(Map.of(
                "name", "pulumi-console",
                "image", "pulumi/console:" + imageTag,
                "essential", true,
                "portMappings", List.of(Map.of("containerPort", 3000, "protocol", "tcp")),
                "environment", List.of(
                    env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                    env("PULUMI_HOMEPAGE_DOMAIN", consoleDomain),
                    env("PULUMI_API", "https://" + apiDomain),
                    env("SAML_SSO_ENABLED", samlSsoEnabled)),
                "logConfiguration", logs(t.t2, t.t1, "console"))))))
            .build());

        service("pulumi-api", cluster, apiTask, config.getInteger("apiDesiredCount").orElse(2), privateSubnetIds,
            apiSecurityGroup, apiTargetGroup, 8080, apiRule);
        service("pulumi-console", cluster, consoleTask, config.getInteger("consoleDesiredCount").orElse(2), privateSubnetIds,
            consoleSecurityGroup, consoleTargetGroup, 3000, consoleRule);

        for (var entry : Map.of("api", apiDomain, "console", consoleDomain).entrySet()) {
            new Record("pulumi-" + entry.getKey(), RecordArgs.builder()
                .zoneId(config.require("hostedZoneId"))
                .name(entry.getValue())
                .type("A")
                .aliases(RecordAliasArgs.builder()
                    .name(loadBalancer.dnsName())
                    .zoneId(loadBalancer.zoneId())
                    .evaluateTargetHealth(true)
                    .build())
                .build());
        }

        ctx.export("serviceUrl", Output.of("https://" + apiDomain));
        ctx.export("consoleUrl", Output.of("https://" + consoleDomain));
        ctx.export("loadBalancerDnsName", loadBalancer.dnsName());
    }

    static ListenerRule hostRule(String name, int priority, String host, TargetGroup targetGroup, Listener listener) {
        return new ListenerRule(name, ListenerRuleArgs.builder()
            .listenerArn(listener.arn())
            .priority(priority)
            .conditions(ListenerRuleConditionArgs.builder()
                .hostHeader(ListenerRuleConditionHostHeaderArgs.builder().values(host).build())
                .build())
            .actions(ListenerRuleActionArgs.builder().type("forward").targetGroupArn(targetGroup.arn()).build())
            .build());
    }

    static Service service(String name, Cluster cluster, TaskDefinition task, int count, List<String> subnets,
                           SecurityGroup securityGroup, TargetGroup targetGroup, int port, ListenerRule rule) {
        return new Service(name, ServiceArgs.builder()
            .cluster(cluster.arn())
            .taskDefinition(task.arn())
            .desiredCount(count)
            .launchType("FARGATE")
            .healthCheckGracePeriodSeconds(300)
            .networkConfiguration(ServiceNetworkConfigurationArgs.builder()
                .subnets(subnets)
                .securityGroups(securityGroup.id().applyValue(List::of))
                .assignPublicIp(false)
                .build())
            .loadBalancers(ServiceLoadBalancerArgs.builder()
                .targetGroupArn(targetGroup.arn())
                .containerName(name)
                .containerPort(port)
                .build())
            .build(), CustomResourceOptions.builder().dependsOn(rule).build());
    }
}
