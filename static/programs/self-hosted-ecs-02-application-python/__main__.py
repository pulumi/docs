import json

import pulumi
import pulumi_aws as aws
import pulumi_random as random
import pulumi_tls as tls

config = pulumi.Config()
vpc_id = config.require("vpcId")
public_subnet_ids = config.require_object("publicSubnetIds")
private_subnet_ids = config.require_object("privateSubnetIds")
certificate_arn = config.require("acmCertificateArn")
hosted_zone_id = config.require("hostedZoneId")
api_domain = config.require("apiDomain")
console_domain = config.require("consoleDomain")
image_tag = config.require("imageTag")

database = pulumi.StackReference(f"{pulumi.get_organization()}/selfhosted-ecs-01-database/{pulumi.get_stack()}")
db_endpoint = database.require_output("dbEndpoint")
db_username = database.require_output("dbUsername")
region = aws.get_region_output().region
protect = pulumi.ResourceOptions(protect=True)

checkpoints_bucket = aws.s3.Bucket("pulumi-checkpoints", opts=protect)
policy_packs_bucket = aws.s3.Bucket("pulumi-policypacks", opts=protect)
metadata_bucket = aws.s3.Bucket("pulumi-service-metadata", opts=protect)
buckets = [checkpoints_bucket, policy_packs_bucket, metadata_bucket]

kms_key = aws.kms.Key(
    "pulumi-secrets",
    description="Encrypts secrets stored by self-hosted Pulumi Cloud",
    enable_key_rotation=True,
    opts=protect,
)

saml_key = tls.PrivateKey("saml", algorithm="RSA", rsa_bits=4096)
saml_cert = tls.SelfSignedCert(
    "saml",
    allowed_uses=["cert_signing"],
    private_key_pem=saml_key.private_key_pem,
    subject={"common_name": api_domain},
    validity_period_hours=365 * 24,
)


def oidc_key_set(name):
    key_id = random.RandomId(f"{name}-key-id", byte_length=32, opts=protect)
    key = tls.PrivateKey(f"{name}-key-pair", algorithm="RSA", rsa_bits=4096, opts=protect)
    return pulumi.Output.json_dumps([{"kid": key_id.hex, "privateKeyPem": key.private_key_pem}])


app_secret = aws.secretsmanager.Secret("pulumi-selfhosted", description="Secrets for self-hosted Pulumi Cloud")
aws.secretsmanager.SecretVersion(
    "pulumi-selfhosted",
    secret_id=app_secret.id,
    secret_string=pulumi.Output.secret(pulumi.Output.json_dumps({
        "licenseKey": config.require_secret("licenseKey"),
        "dbPassword": database.require_output("dbPassword"),
        "samlPublicKey": saml_cert.cert_pem,
        "samlPrivateKey": saml_key.private_key_pem,
        "oidcKeys": oidc_key_set("oidc-jwk-0"),
        "oidcKeysV2": oidc_key_set("oidc-v2-jwk-0"),
    })),
)


def from_secret(name, key):
    return {"name": name, "valueFrom": pulumi.Output.concat(app_secret.arn, ":", key, "::")}


log_group = aws.cloudwatch.LogGroup("pulumi-selfhosted", retention_in_days=30)


def log_configuration(prefix):
    return {
        "logDriver": "awslogs",
        "options": {"awslogs-group": log_group.name, "awslogs-region": region, "awslogs-stream-prefix": prefix},
    }


assume_ecs_tasks = json.dumps({
    "Version": "2012-10-17",
    "Statement": [{"Effect": "Allow", "Principal": {"Service": "ecs-tasks.amazonaws.com"}, "Action": "sts:AssumeRole"}],
})

execution_role = aws.iam.Role("pulumi-execution", assume_role_policy=assume_ecs_tasks)
aws.iam.RolePolicyAttachment(
    "pulumi-execution",
    role=execution_role.name,
    policy_arn="arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy",
)
aws.iam.RolePolicy(
    "pulumi-execution-secrets",
    role=execution_role.name,
    policy=pulumi.Output.json_dumps({
        "Version": "2012-10-17",
        "Statement": [{"Effect": "Allow", "Action": "secretsmanager:GetSecretValue", "Resource": app_secret.arn}],
    }),
)

api_task_role = aws.iam.Role("pulumi-api-task", assume_role_policy=assume_ecs_tasks)
aws.iam.RolePolicy(
    "pulumi-api-task",
    role=api_task_role.name,
    policy=pulumi.Output.json_dumps({
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": ["s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject"],
                "Resource": [r for b in buckets for r in (b.arn, pulumi.Output.concat(b.arn, "/*"))],
            },
            {
                "Effect": "Allow",
                "Action": ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey", "kms:GenerateDataKeyWithoutPlaintext"],
                "Resource": kms_key.arn,
            },
        ],
    }),
)

all_egress = [{"protocol": "-1", "from_port": 0, "to_port": 0, "cidr_blocks": ["0.0.0.0/0"]}]
alb_security_group = aws.ec2.SecurityGroup(
    "pulumi-alb",
    vpc_id=vpc_id,
    ingress=[
        {"protocol": "tcp", "from_port": 443, "to_port": 443, "cidr_blocks": ["0.0.0.0/0"]},
        {"protocol": "tcp", "from_port": 80, "to_port": 80, "cidr_blocks": ["0.0.0.0/0"]},
    ],
    egress=all_egress,
)


def task_security_group(name, port):
    return aws.ec2.SecurityGroup(
        name,
        vpc_id=vpc_id,
        ingress=[{"protocol": "tcp", "from_port": port, "to_port": port, "security_groups": [alb_security_group.id]}],
        egress=all_egress,
    )


api_security_group = task_security_group("pulumi-api", 8080)
console_security_group = task_security_group("pulumi-console", 3000)

aws.ec2.SecurityGroupRule(
    "pulumi-api-to-db",
    type="ingress",
    security_group_id=database.require_output("dbSecurityGroupId"),
    source_security_group_id=api_security_group.id,
    protocol="tcp",
    from_port=3306,
    to_port=3306,
)

load_balancer = aws.lb.LoadBalancer(
    "pulumi",
    load_balancer_type="application",
    subnets=public_subnet_ids,
    security_groups=[alb_security_group.id],
)


def target_group(name, port, health_path):
    return aws.lb.TargetGroup(
        name,
        vpc_id=vpc_id,
        port=port,
        protocol="HTTP",
        target_type="ip",
        health_check={"path": health_path, "matcher": "200"},
    )


api_target_group = target_group("pulumi-api", 8080, "/api/status")
console_target_group = target_group("pulumi-console", 3000, "/")

https_listener = aws.lb.Listener(
    "pulumi-https",
    load_balancer_arn=load_balancer.arn,
    port=443,
    protocol="HTTPS",
    ssl_policy="ELBSecurityPolicy-TLS13-1-2-2021-06",
    certificate_arn=certificate_arn,
    default_actions=[{"type": "fixed-response", "fixed_response": {"content_type": "text/plain", "status_code": "404"}}],
)
aws.lb.Listener(
    "pulumi-http",
    load_balancer_arn=load_balancer.arn,
    port=80,
    protocol="HTTP",
    default_actions=[{"type": "redirect", "redirect": {"protocol": "HTTPS", "port": "443", "status_code": "HTTP_301"}}],
)


def host_rule(name, priority, host, tg):
    return aws.lb.ListenerRule(
        name,
        listener_arn=https_listener.arn,
        priority=priority,
        conditions=[{"host_header": {"values": [host]}}],
        actions=[{"type": "forward", "target_group_arn": tg.arn}],
    )


api_rule = host_rule("pulumi-api", 10, api_domain, api_target_group)
console_rule = host_rule("pulumi-console", 20, console_domain, console_target_group)

cluster = aws.ecs.Cluster("pulumi-selfhosted", settings=[{"name": "containerInsights", "value": "enabled"}])

db_address = pulumi.Output.concat(db_endpoint, ":3306")


def bucket_url(b):
    return pulumi.Output.concat("s3://", b.bucket)


api_task = aws.ecs.TaskDefinition(
    "pulumi-api",
    family="pulumi-api",
    requires_compatibilities=["FARGATE"],
    network_mode="awsvpc",
    cpu="2048",
    memory="4096",
    execution_role_arn=execution_role.arn,
    task_role_arn=api_task_role.arn,
    container_definitions=pulumi.Output.json_dumps([
        {
            "name": "pulumi-migration",
            "image": f"pulumi/migrations:{image_tag}",
            "essential": False,
            "environment": [
                {"name": "PULUMI_DATABASE_ENDPOINT", "value": db_address},
                {"name": "PULUMI_DATABASE_PING_ENDPOINT", "value": db_endpoint},
                {"name": "MYSQL_ROOT_USERNAME", "value": db_username},
                {"name": "RUN_MIGRATIONS_EXTERNALLY", "value": "true"},
            ],
            "secrets": [from_secret("MYSQL_ROOT_PASSWORD", "dbPassword")],
            "logConfiguration": log_configuration("migration"),
        },
        {
            "name": "pulumi-api",
            "image": f"pulumi/service:{image_tag}",
            "essential": True,
            "dependsOn": [{"containerName": "pulumi-migration", "condition": "SUCCESS"}],
            "portMappings": [{"containerPort": 8080, "protocol": "tcp"}],
            "environment": [
                {"name": "PULUMI_ENTERPRISE", "value": "true"},
                {"name": "PULUMI_API_DOMAIN", "value": api_domain},
                {"name": "PULUMI_CONSOLE_DOMAIN", "value": console_domain},
                {"name": "PULUMI_DATABASE_ENDPOINT", "value": db_address},
                {"name": "PULUMI_DATABASE_USER_NAME", "value": db_username},
                {"name": "PULUMI_DATABASE_NAME", "value": "pulumi"},
                {"name": "PULUMI_KMS_KEY", "value": kms_key.arn},
                {"name": "AWS_REGION", "value": region},
                {"name": "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", "value": bucket_url(checkpoints_bucket)},
                {"name": "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", "value": bucket_url(policy_packs_bucket)},
                {"name": "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", "value": bucket_url(metadata_bucket)},
            ],
            "secrets": [
                from_secret("PULUMI_LICENSE_KEY", "licenseKey"),
                from_secret("PULUMI_DATABASE_USER_PASSWORD", "dbPassword"),
                from_secret("SAML_CERTIFICATE_PUBLIC_KEY", "samlPublicKey"),
                from_secret("SAML_CERTIFICATE_PRIVATE_KEY", "samlPrivateKey"),
                from_secret("OIDC_KEYS", "oidcKeys"),
                from_secret("OIDC_KEYS_V2", "oidcKeysV2"),
            ],
            "logConfiguration": log_configuration("api"),
        },
    ]),
)

console_task = aws.ecs.TaskDefinition(
    "pulumi-console",
    family="pulumi-console",
    requires_compatibilities=["FARGATE"],
    network_mode="awsvpc",
    cpu="1024",
    memory="2048",
    execution_role_arn=execution_role.arn,
    container_definitions=pulumi.Output.json_dumps([{
        "name": "pulumi-console",
        "image": f"pulumi/console:{image_tag}",
        "essential": True,
        "portMappings": [{"containerPort": 3000, "protocol": "tcp"}],
        "environment": [
            {"name": "PULUMI_CONSOLE_DOMAIN", "value": console_domain},
            {"name": "PULUMI_HOMEPAGE_DOMAIN", "value": console_domain},
            {"name": "PULUMI_API", "value": f"https://{api_domain}"},
            {"name": "SAML_SSO_ENABLED", "value": config.get("samlSsoEnabled") or "false"},
        ],
        "logConfiguration": log_configuration("console"),
    }]),
)


def service(name, task, count, sg, tg, port, rule):
    return aws.ecs.Service(
        name,
        cluster=cluster.arn,
        task_definition=task.arn,
        desired_count=count,
        launch_type="FARGATE",
        health_check_grace_period_seconds=300,
        network_configuration={
            "subnets": private_subnet_ids,
            "security_groups": [sg.id],
            "assign_public_ip": False,
        },
        load_balancers=[{"target_group_arn": tg.arn, "container_name": name, "container_port": port}],
        opts=pulumi.ResourceOptions(depends_on=[rule]),
    )


service("pulumi-api", api_task, config.get_int("apiDesiredCount") or 2,
        api_security_group, api_target_group, 8080, api_rule)
service("pulumi-console", console_task, config.get_int("consoleDesiredCount") or 2,
        console_security_group, console_target_group, 3000, console_rule)

for name, host in [("api", api_domain), ("console", console_domain)]:
    aws.route53.Record(
        f"pulumi-{name}",
        zone_id=hosted_zone_id,
        name=host,
        type="A",
        aliases=[{"name": load_balancer.dns_name, "zone_id": load_balancer.zone_id, "evaluate_target_health": True}],
    )

pulumi.export("serviceUrl", f"https://{api_domain}")
pulumi.export("consoleUrl", f"https://{console_domain}")
pulumi.export("loadBalancerDnsName", load_balancer.dns_name)
