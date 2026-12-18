import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";
import * as random from "@pulumi/random";
import * as tls from "@pulumi/tls";

const config = new pulumi.Config();
const vpcId = config.require("vpcId");
const publicSubnetIds = config.requireObject<string[]>("publicSubnetIds");
const privateSubnetIds = config.requireObject<string[]>("privateSubnetIds");
const certificateArn = config.require("acmCertificateArn");
const hostedZoneId = config.require("hostedZoneId");
const apiDomain = config.require("apiDomain");
const consoleDomain = config.require("consoleDomain");
const imageTag = config.require("imageTag");

const org = pulumi.getOrganization();
const stack = pulumi.getStack();
const database = new pulumi.StackReference(`${org}/selfhosted-ecs-01-database/${stack}`);
const dbEndpoint = database.requireOutput("dbEndpoint") as pulumi.Output<string>;
const dbUsername = database.requireOutput("dbUsername") as pulumi.Output<string>;
const region = aws.getRegionOutput().region;

const bucket = (name: string) => new aws.s3.Bucket(name, {}, { protect: true });
const checkpointsBucket = bucket("pulumi-checkpoints");
const policyPacksBucket = bucket("pulumi-policypacks");
const metadataBucket = bucket("pulumi-service-metadata");

const kmsKey = new aws.kms.Key("pulumi-secrets", {
    description: "Encrypts secrets stored by self-hosted Pulumi Cloud",
    enableKeyRotation: true,
}, { protect: true });

const samlKey = new tls.PrivateKey("saml", { algorithm: "RSA", rsaBits: 4096 });
const samlCert = new tls.SelfSignedCert("saml", {
    allowedUses: ["cert_signing"],
    privateKeyPem: samlKey.privateKeyPem,
    subject: { commonName: apiDomain },
    validityPeriodHours: 365 * 24,
});

const oidcKeySet = (name: string) => {
    const keyId = new random.RandomId(`${name}-key-id`, { byteLength: 32 }, { protect: true });
    const key = new tls.PrivateKey(`${name}-key-pair`, { algorithm: "RSA", rsaBits: 4096 }, { protect: true });
    return pulumi.jsonStringify([{ kid: keyId.hex, privateKeyPem: key.privateKeyPem }]);
};

const appSecret = new aws.secretsmanager.Secret("pulumi-selfhosted", {
    description: "Secrets for self-hosted Pulumi Cloud",
});
new aws.secretsmanager.SecretVersion("pulumi-selfhosted", {
    secretId: appSecret.id,
    secretString: pulumi.secret(pulumi.jsonStringify({
        licenseKey: config.requireSecret("licenseKey"),
        dbPassword: database.requireOutput("dbPassword"),
        samlPublicKey: samlCert.certPem,
        samlPrivateKey: samlKey.privateKeyPem,
        oidcKeys: oidcKeySet("oidc-jwk-0"),
        oidcKeysV2: oidcKeySet("oidc-v2-jwk-0"),
    })),
});
const fromSecret = (name: string, key: string) => ({
    name,
    valueFrom: pulumi.interpolate`${appSecret.arn}:${key}::`,
});

const logGroup = new aws.cloudwatch.LogGroup("pulumi-selfhosted", { retentionInDays: 30 });
const logConfiguration = (prefix: string) => ({
    logDriver: "awslogs",
    options: {
        "awslogs-group": logGroup.name,
        "awslogs-region": region,
        "awslogs-stream-prefix": prefix,
    },
});

const assumeEcsTasks = JSON.stringify({
    Version: "2012-10-17",
    Statement: [{ Effect: "Allow", Principal: { Service: "ecs-tasks.amazonaws.com" }, Action: "sts:AssumeRole" }],
});

const executionRole = new aws.iam.Role("pulumi-execution", { assumeRolePolicy: assumeEcsTasks });
new aws.iam.RolePolicyAttachment("pulumi-execution", {
    role: executionRole.name,
    policyArn: "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy",
});
new aws.iam.RolePolicy("pulumi-execution-secrets", {
    role: executionRole.name,
    policy: pulumi.jsonStringify({
        Version: "2012-10-17",
        Statement: [{ Effect: "Allow", Action: "secretsmanager:GetSecretValue", Resource: appSecret.arn }],
    }),
});

const apiTaskRole = new aws.iam.Role("pulumi-api-task", { assumeRolePolicy: assumeEcsTasks });
new aws.iam.RolePolicy("pulumi-api-task", {
    role: apiTaskRole.name,
    policy: pulumi.jsonStringify({
        Version: "2012-10-17",
        Statement: [
            {
                Effect: "Allow",
                Action: ["s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
                Resource: [checkpointsBucket, policyPacksBucket, metadataBucket].flatMap(b => [b.arn, pulumi.interpolate`${b.arn}/*`]),
            },
            {
                Effect: "Allow",
                Action: ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey", "kms:GenerateDataKeyWithoutPlaintext"],
                Resource: kmsKey.arn,
            },
        ],
    }),
});

const allEgress = [{ protocol: "-1", fromPort: 0, toPort: 0, cidrBlocks: ["0.0.0.0/0"] }];
const albSecurityGroup = new aws.ec2.SecurityGroup("pulumi-alb", {
    vpcId: vpcId,
    ingress: [
        { protocol: "tcp", fromPort: 443, toPort: 443, cidrBlocks: ["0.0.0.0/0"] },
        { protocol: "tcp", fromPort: 80, toPort: 80, cidrBlocks: ["0.0.0.0/0"] },
    ],
    egress: allEgress,
});
const taskSecurityGroup = (name: string, port: number) => new aws.ec2.SecurityGroup(name, {
    vpcId: vpcId,
    ingress: [{ protocol: "tcp", fromPort: port, toPort: port, securityGroups: [albSecurityGroup.id] }],
    egress: allEgress,
});
const apiSecurityGroup = taskSecurityGroup("pulumi-api", 8080);
const consoleSecurityGroup = taskSecurityGroup("pulumi-console", 3000);

new aws.ec2.SecurityGroupRule("pulumi-api-to-db", {
    type: "ingress",
    securityGroupId: database.requireOutput("dbSecurityGroupId"),
    sourceSecurityGroupId: apiSecurityGroup.id,
    protocol: "tcp",
    fromPort: 3306,
    toPort: 3306,
});

const loadBalancer = new aws.lb.LoadBalancer("pulumi", {
    loadBalancerType: "application",
    subnets: publicSubnetIds,
    securityGroups: [albSecurityGroup.id],
});

const targetGroup = (name: string, port: number, healthPath: string) => new aws.lb.TargetGroup(name, {
    vpcId: vpcId,
    port: port,
    protocol: "HTTP",
    targetType: "ip",
    healthCheck: { path: healthPath, matcher: "200" },
});
const apiTargetGroup = targetGroup("pulumi-api", 8080, "/api/status");
const consoleTargetGroup = targetGroup("pulumi-console", 3000, "/");

const httpsListener = new aws.lb.Listener("pulumi-https", {
    loadBalancerArn: loadBalancer.arn,
    port: 443,
    protocol: "HTTPS",
    sslPolicy: "ELBSecurityPolicy-TLS13-1-2-2021-06",
    certificateArn: certificateArn,
    defaultActions: [{
        type: "fixed-response",
        fixedResponse: { contentType: "text/plain", statusCode: "404" },
    }],
});
new aws.lb.Listener("pulumi-http", {
    loadBalancerArn: loadBalancer.arn,
    port: 80,
    protocol: "HTTP",
    defaultActions: [{
        type: "redirect",
        redirect: { protocol: "HTTPS", port: "443", statusCode: "HTTP_301" },
    }],
});
const hostRule = (name: string, priority: number, host: string, tg: aws.lb.TargetGroup) => new aws.lb.ListenerRule(name, {
    listenerArn: httpsListener.arn,
    priority: priority,
    conditions: [{ hostHeader: { values: [host] } }],
    actions: [{ type: "forward", targetGroupArn: tg.arn }],
});
const apiRule = hostRule("pulumi-api", 10, apiDomain, apiTargetGroup);
const consoleRule = hostRule("pulumi-console", 20, consoleDomain, consoleTargetGroup);

const cluster = new aws.ecs.Cluster("pulumi-selfhosted", {
    settings: [{ name: "containerInsights", value: "enabled" }],
});

const bucketUrl = (b: aws.s3.Bucket) => pulumi.interpolate`s3://${b.bucket}`;
const dbAddress = pulumi.interpolate`${dbEndpoint}:3306`;

const apiTask = new aws.ecs.TaskDefinition("pulumi-api", {
    family: "pulumi-api",
    requiresCompatibilities: ["FARGATE"],
    networkMode: "awsvpc",
    cpu: "2048",
    memory: "4096",
    executionRoleArn: executionRole.arn,
    taskRoleArn: apiTaskRole.arn,
    containerDefinitions: pulumi.jsonStringify([
        {
            name: "pulumi-migration",
            image: `pulumi/migrations:${imageTag}`,
            essential: false,
            environment: [
                { name: "PULUMI_DATABASE_ENDPOINT", value: dbAddress },
                { name: "PULUMI_DATABASE_PING_ENDPOINT", value: dbEndpoint },
                { name: "MYSQL_ROOT_USERNAME", value: dbUsername },
                { name: "RUN_MIGRATIONS_EXTERNALLY", value: "true" },
            ],
            secrets: [fromSecret("MYSQL_ROOT_PASSWORD", "dbPassword")],
            logConfiguration: logConfiguration("migration"),
        },
        {
            name: "pulumi-api",
            image: `pulumi/service:${imageTag}`,
            essential: true,
            dependsOn: [{ containerName: "pulumi-migration", condition: "SUCCESS" }],
            portMappings: [{ containerPort: 8080, protocol: "tcp" }],
            environment: [
                { name: "PULUMI_ENTERPRISE", value: "true" },
                { name: "PULUMI_API_DOMAIN", value: apiDomain },
                { name: "PULUMI_CONSOLE_DOMAIN", value: consoleDomain },
                { name: "PULUMI_DATABASE_ENDPOINT", value: dbAddress },
                { name: "PULUMI_DATABASE_USER_NAME", value: dbUsername },
                { name: "PULUMI_DATABASE_NAME", value: "pulumi" },
                { name: "PULUMI_KMS_KEY", value: kmsKey.arn },
                { name: "AWS_REGION", value: region },
                { name: "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", value: bucketUrl(checkpointsBucket) },
                { name: "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", value: bucketUrl(policyPacksBucket) },
                { name: "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", value: bucketUrl(metadataBucket) },
            ],
            secrets: [
                fromSecret("PULUMI_LICENSE_KEY", "licenseKey"),
                fromSecret("PULUMI_DATABASE_USER_PASSWORD", "dbPassword"),
                fromSecret("SAML_CERTIFICATE_PUBLIC_KEY", "samlPublicKey"),
                fromSecret("SAML_CERTIFICATE_PRIVATE_KEY", "samlPrivateKey"),
                fromSecret("OIDC_KEYS", "oidcKeys"),
                fromSecret("OIDC_KEYS_V2", "oidcKeysV2"),
            ],
            logConfiguration: logConfiguration("api"),
        },
    ]),
});

const consoleTask = new aws.ecs.TaskDefinition("pulumi-console", {
    family: "pulumi-console",
    requiresCompatibilities: ["FARGATE"],
    networkMode: "awsvpc",
    cpu: "1024",
    memory: "2048",
    executionRoleArn: executionRole.arn,
    containerDefinitions: pulumi.jsonStringify([{
        name: "pulumi-console",
        image: `pulumi/console:${imageTag}`,
        essential: true,
        portMappings: [{ containerPort: 3000, protocol: "tcp" }],
        environment: [
            { name: "PULUMI_CONSOLE_DOMAIN", value: consoleDomain },
            { name: "PULUMI_HOMEPAGE_DOMAIN", value: consoleDomain },
            { name: "PULUMI_API", value: `https://${apiDomain}` },
            { name: "SAML_SSO_ENABLED", value: config.get("samlSsoEnabled") ?? "false" },
        ],
        logConfiguration: logConfiguration("console"),
    }]),
});

const service = (name: string, task: aws.ecs.TaskDefinition, count: number, sg: aws.ec2.SecurityGroup,
    tg: aws.lb.TargetGroup, port: number, rule: aws.lb.ListenerRule) => new aws.ecs.Service(name, {
    cluster: cluster.arn,
    taskDefinition: task.arn,
    desiredCount: count,
    launchType: "FARGATE",
    healthCheckGracePeriodSeconds: 300,
    networkConfiguration: {
        subnets: privateSubnetIds,
        securityGroups: [sg.id],
        assignPublicIp: false,
    },
    loadBalancers: [{ targetGroupArn: tg.arn, containerName: name, containerPort: port }],
}, { dependsOn: [rule] });

service("pulumi-api", apiTask, config.getNumber("apiDesiredCount") ?? 2, apiSecurityGroup, apiTargetGroup, 8080, apiRule);
service("pulumi-console", consoleTask, config.getNumber("consoleDesiredCount") ?? 2, consoleSecurityGroup, consoleTargetGroup, 3000, consoleRule);

for (const [name, host] of [["api", apiDomain], ["console", consoleDomain]]) {
    new aws.route53.Record(`pulumi-${name}`, {
        zoneId: hostedZoneId,
        name: host,
        type: "A",
        aliases: [{ name: loadBalancer.dnsName, zoneId: loadBalancer.zoneId, evaluateTargetHealth: true }],
    });
}

export const serviceUrl = `https://${apiDomain}`;
export const consoleUrl = `https://${consoleDomain}`;
export const loadBalancerDnsName = loadBalancer.dnsName;
