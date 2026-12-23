import json

import pulumi
import pulumi_aws as aws
import pulumi_kubernetes as k8s
import pulumi_random as random
import pulumi_tls as tls

config = pulumi.Config()
hosted_zone_domain_name = config.require("hostedZoneDomainName")
hosted_zone_domain_subdomain = config.require("hostedZoneDomainSubdomain")
image_tag = config.require("imageTag")
aws_kms_key_arn = config.get("awsKMSKeyArn")
encryption_key = config.get_secret("encryptionKey")
if not aws_kms_key_arn and encryption_key is None:
    raise Exception("Set either awsKMSKeyArn or encryptionKey.")

org = pulumi.get_organization()
stack = pulumi.get_stack()


def ref(project):
    return pulumi.StackReference(f"{org}/{project}/{stack}")


cluster = ref("selfhosted-05-ekscluster")
cluster_svcs = ref("selfhosted-10-cluster-services")
storage = ref("selfhosted-15-state-policies-mgmt")
database = ref("selfhosted-20-database")
insights = ref("selfhosted-25-insights")
esc = ref("selfhosted-30-esc")

db_conn = database.require_output("dbConn")
namespace = "pulumi-service"
domain = f"{hosted_zone_domain_subdomain}.{hosted_zone_domain_name}"
api_endpoint = f"api.{domain}"
console_endpoint = f"app.{domain}"

provider = k8s.Provider("provider",
    kubeconfig=cluster.require_output("kubeconfig"),
    delete_unreachable=True)
k8s_opts = pulumi.ResourceOptions(provider=provider)


def secret(name, data):
    return k8s.core.v1.Secret(f"pulumi-selfhosted-{name}",
        metadata={"namespace": namespace},
        string_data=data,
        opts=k8s_opts)


def from_secret(env_name, s, key):
    return {"name": env_name, "value_from": {"secret_key_ref": {"name": s.metadata.name, "key": key}}}


license_secret = secret("license-key", {"key": config.require_secret("licenseKey")})
ag_grid_secret = secret("ag-grid-license-key", {"key": config.get_secret("agGridLicenseKey") or ""})
db_secret = secret("mysql-db-conn", {
    "host": db_conn.apply(lambda db: db["host"]),
    "endpoint": db_conn.apply(lambda db: f"{db['host']}:{db['port']}"),
    "username": db_conn.apply(lambda db: db["username"]),
    "password": db_conn.apply(lambda db: db["password"]),
})
smtp_secret = secret("smtp-secret", {
    "server": config.get("smtpServer") or "",
    "username": config.get("smtpUsername") or "",
    "password": config.get_secret("smtpPassword") or "",
    "fromaddress": config.get("smtpGenericSender") or "",
})
recaptcha_secret = secret("recaptcha-secret", {
    "secretKey": config.get_secret("recaptchaSecretKey") or "",
    "siteKey": config.get("recaptchaSiteKey") or "",
})
opensearch_secret = secret("opensearch-secrets", {
    "username": insights.require_output("openSearchUser"),
    "password": insights.require_output("openSearchPassword"),
    "endpoint": insights.require_output("openSearchEndpoint"),
})
github_secret = secret("github-secrets", {
    "oauthEndpoint": config.get("github_oauth_endpoint") or "",
    "oauthId": config.get("github_oauth_id") or "",
    "oauthSecret": config.get_secret("github_oauth_secret") or "",
})

saml_key = tls.PrivateKey("ssoPrivateKey", algorithm="RSA", rsa_bits=4096)
saml_cert = tls.SelfSignedCert("ssoCert",
    allowed_uses=["cert_signing"],
    private_key_pem=saml_key.private_key_pem,
    subject={"common_name": api_endpoint},
    validity_period_hours=365 * 24)
saml_secret = secret("saml-secrets", {
    "pubkey": saml_cert.cert_pem,
    "privatekey": saml_key.private_key_pem,
})


def oidc_key_set(name):
    protect = pulumi.ResourceOptions(protect=True)
    key_id = random.RandomId(f"{name}-key-id", byte_length=32, opts=protect)
    key = tls.PrivateKey(f"{name}-key-pair", algorithm="RSA", rsa_bits=4096, opts=protect)
    return pulumi.Output.secret(pulumi.Output.all(key_id.hex, key.private_key_pem).apply(
        lambda args: json.dumps([{"kid": args[0], "privateKeyPem": args[1]}])))


oidc_secret = secret("oidc-keys", {
    "v1": oidc_key_set("oidc-jwk-0"),
    "v2": oidc_key_set("oidc-v2-jwk-0"),
})

volumes = []
volume_mounts = []
if aws_kms_key_arn:
    encryption_env = {"name": "PULUMI_KMS_KEY", "value": aws_kms_key_arn}
else:
    k8s.core.v1.Secret("pulumi-selfhosted-local-keys",
        metadata={"namespace": namespace, "name": "pulumilocalkeys"},
        string_data={"pulumilocalkeys": encryption_key},
        opts=k8s_opts)
    encryption_env = {"name": "PULUMI_LOCAL_KEYS", "value": "/encryptionservice/pulumilocalkeys"}
    volumes = [{"name": "encryptionservice", "secret": {"secret_name": "pulumilocalkeys"}}]
    volume_mounts = [{"name": "encryptionservice", "mount_path": "/encryptionservice", "read_only": True}]


def s3(ref_stack, key):
    return pulumi.Output.concat("s3://", ref_stack.require_output(key))


pulumi_node_placement = {
    "node_selector": {"self-hosted-pulumi": "true"},
    "tolerations": [{"key": "self-hosted-pulumi", "operator": "Equal", "value": "true", "effect": "NoSchedule"}],
}

api_labels = {"app": "pulumi-api"}
k8s.apps.v1.Deployment("pulumi-selfhosted-pulumi-api",
    metadata={"namespace": namespace, "name": "pulumi-api-deployment"},
    spec={
        "selector": {"match_labels": api_labels},
        "replicas": config.get_int("apiReplicas") or 2,
        "template": {
            "metadata": {"labels": api_labels},
            "spec": {
                **pulumi_node_placement,
                "topology_spread_constraints": [{
                    "max_skew": 1,
                    "topology_key": "kubernetes.io/hostname",
                    "when_unsatisfiable": "ScheduleAnyway",
                    "label_selector": {"match_labels": api_labels},
                }],
                "init_containers": [{
                    "name": "pulumi-migration",
                    "image": f"pulumi/migrations:{image_tag}",
                    "resources": {"requests": {"cpu": "128m", "memory": "128Mi"}},
                    "env": [
                        from_secret("PULUMI_DATABASE_ENDPOINT", db_secret, "endpoint"),
                        from_secret("MYSQL_ROOT_USERNAME", db_secret, "username"),
                        from_secret("MYSQL_ROOT_PASSWORD", db_secret, "password"),
                        from_secret("PULUMI_DATABASE_PING_ENDPOINT", db_secret, "host"),
                        {"name": "RUN_MIGRATIONS_EXTERNALLY", "value": "true"},
                    ],
                }],
                "volumes": volumes,
                "containers": [{
                    "name": "pulumi-api",
                    "image": f"pulumi/service:{image_tag}",
                    "resources": {"requests": {"cpu": "2048m", "memory": "1024Mi"}},
                    "ports": [{"container_port": 8080, "name": "http"}],
                    "volume_mounts": volume_mounts,
                    "env": [
                        encryption_env,
                        from_secret("PULUMI_LICENSE_KEY", license_secret, "key"),
                        from_secret("PULUMI_DATABASE_ENDPOINT", db_secret, "endpoint"),
                        from_secret("PULUMI_DATABASE_USER_NAME", db_secret, "username"),
                        from_secret("PULUMI_DATABASE_USER_PASSWORD", db_secret, "password"),
                        from_secret("SAML_CERTIFICATE_PUBLIC_KEY", saml_secret, "pubkey"),
                        from_secret("SAML_CERTIFICATE_PRIVATE_KEY", saml_secret, "privatekey"),
                        from_secret("OIDC_KEYS", oidc_secret, "v1"),
                        from_secret("OIDC_KEYS_V2", oidc_secret, "v2"),
                        from_secret("SMTP_SERVER", smtp_secret, "server"),
                        from_secret("SMTP_USERNAME", smtp_secret, "username"),
                        from_secret("SMTP_PASSWORD", smtp_secret, "password"),
                        from_secret("SMTP_GENERIC_SENDER", smtp_secret, "fromaddress"),
                        from_secret("RECAPTCHA_SECRET_KEY", recaptcha_secret, "secretKey"),
                        from_secret("PULUMI_SEARCH_PASSWORD", opensearch_secret, "password"),
                        from_secret("PULUMI_SEARCH_USER", opensearch_secret, "username"),
                        from_secret("PULUMI_SEARCH_DOMAIN", opensearch_secret, "endpoint"),
                        {"name": "PULUMI_ENTERPRISE", "value": "true"},
                        {"name": "PULUMI_API_DOMAIN", "value": api_endpoint},
                        {"name": "PULUMI_CONSOLE_DOMAIN", "value": console_endpoint},
                        {"name": "PULUMI_DATABASE_NAME", "value": "pulumi"},
                        {"name": "AWS_REGION", "value": aws.config.region},
                        {"name": "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", "value": s3(storage, "policyPacksS3BucketName")},
                        {"name": "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", "value": s3(storage, "checkpointsS3BucketName")},
                        {"name": "PULUMI_ENGINE_EVENTS_BLOB_STORAGE_ENDPOINT", "value": s3(storage, "eventsS3BucketName")},
                        {"name": "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", "value": s3(esc, "escBucketName")},
                        {"name": "PULUMI_ENGINE_EVENTS_SCHEMA_V2", "value": config.get("engineEventsSchemaV2") or "true"},
                        {"name": "PULUMI_ENGINE_EVENTS_LEGACY_WRITE", "value": config.get("engineEventsLegacyWrite") or "false"},
                    ],
                }],
            },
        },
    },
    opts=k8s_opts)

api_service = k8s.core.v1.Service("pulumi-selfhosted-pulumi-api",
    metadata={"namespace": namespace, "name": "pulumi-api-service"},
    spec={"ports": [{"port": 80, "target_port": 8080, "name": "api"}], "selector": api_labels},
    opts=k8s_opts)

console_labels = {"app": "pulumi-console"}
k8s.apps.v1.Deployment("pulumi-selfhosted-pulumi-console",
    metadata={"namespace": namespace, "name": "pulumi-console-deployment"},
    spec={
        "selector": {"match_labels": console_labels},
        "replicas": config.get_int("consoleReplicas") or 2,
        "template": {
            "metadata": {"labels": console_labels},
            "spec": {
                **pulumi_node_placement,
                "topology_spread_constraints": [{
                    "max_skew": 1,
                    "topology_key": "kubernetes.io/hostname",
                    "when_unsatisfiable": "ScheduleAnyway",
                    "label_selector": {"match_labels": console_labels},
                }],
                "containers": [{
                    "name": "pulumi-console",
                    "image": f"pulumi/console:{image_tag}",
                    "resources": {"requests": {"cpu": "512m", "memory": "512Mi"}},
                    "ports": [{"container_port": 3000, "name": "http"}],
                    "env": [
                        {"name": "PULUMI_CONSOLE_DOMAIN", "value": console_endpoint},
                        {"name": "PULUMI_HOMEPAGE_DOMAIN", "value": console_endpoint},
                        {"name": "SAML_SSO_ENABLED", "value": config.get("samlSsoEnabled") or "false"},
                        {"name": "PULUMI_API", "value": f"https://{api_endpoint}"},
                        {"name": "PULUMI_API_INTERNAL_ENDPOINT",
                         "value": pulumi.Output.concat("http://", api_service.metadata.name, f".{namespace}:80")},
                        {"name": "PULUMI_HIDE_EMAIL_LOGIN", "value": config.get("consoleHideEmailLogin") or "false"},
                        {"name": "PULUMI_HIDE_EMAIL_SIGNUP", "value": config.get("consoleHideEmailSignup") or "false"},
                        from_secret("RECAPTCHA_SITE_KEY", recaptcha_secret, "siteKey"),
                        from_secret("AG_GRID_LICENSE_KEY", ag_grid_secret, "key"),
                        from_secret("GITHUB_OAUTH_ENDPOINT", github_secret, "oauthEndpoint"),
                        from_secret("GITHUB_OAUTH_ID", github_secret, "oauthId"),
                        from_secret("GITHUB_OAUTH_SECRET", github_secret, "oauthSecret"),
                    ],
                }],
            },
        },
    },
    opts=k8s_opts)

console_service = k8s.core.v1.Service("pulumi-selfhosted-pulumi-console",
    metadata={"namespace": namespace, "name": "pulumi-console-service"},
    spec={"ports": [{"port": 80, "target_port": 3000, "name": "console"}], "selector": console_labels},
    opts=k8s_opts)

for name, labels in [("pulumi-api", api_labels), ("pulumi-console", console_labels)]:
    k8s.policy.v1.PodDisruptionBudget(name,
        metadata={"namespace": namespace, "labels": labels},
        spec={"max_unavailable": 1, "selector": {"match_labels": labels}},
        opts=k8s_opts)

certificate = aws.acm.Certificate("cert",
    domain_name=f"*.{domain}",
    subject_alternative_names=[domain],
    validation_method="DNS",
    key_algorithm="EC_secp384r1")
zone_id = aws.route53.get_zone_output(name=hosted_zone_domain_name, private_zone=False).zone_id
validation_option = certificate.domain_validation_options[0]
validation_record = aws.route53.Record("certValidation",
    name=validation_option.resource_record_name,
    records=[validation_option.resource_record_value],
    type=validation_option.resource_record_type,
    ttl=60,
    zone_id=zone_id)
certificate_validation = aws.acm.CertificateValidation("cert",
    certificate_arn=certificate.arn,
    validation_record_fqdns=[validation_record.fqdn])


def ingress(name, host, service, port_name, healthcheck_path=None):
    annotations = {
        "kubernetes.io/ingress.class": "alb",
        "alb.ingress.kubernetes.io/target-type": "ip",
        "alb.ingress.kubernetes.io/scheme": "internet-facing",
        "alb.ingress.kubernetes.io/certificate-arn": certificate_validation.certificate_arn,
        "alb.ingress.kubernetes.io/listen-ports": '[{"HTTP": 80}, {"HTTPS": 443}]',
        "alb.ingress.kubernetes.io/ssl-policy": "ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09",
        "alb.ingress.kubernetes.io/security-groups": cluster_svcs.require_output("albSecurityGroupId"),
    }
    if healthcheck_path:
        annotations["alb.ingress.kubernetes.io/healthcheck-path"] = healthcheck_path
    return k8s.networking.v1.Ingress(name,
        metadata={"namespace": namespace, "labels": {"app": "pulumi"}, "annotations": annotations},
        spec={"rules": [{
            "host": host,
            "http": {"paths": [{
                "path": "/",
                "path_type": "Prefix",
                "backend": {"service": {"name": service.metadata.name, "port": {"name": port_name}}},
            }]},
        }]},
        opts=k8s_opts)


api_ingress = ingress("pulumi-api", api_endpoint, api_service, "api", "/api/status")
console_ingress = ingress("pulumi-console", console_endpoint, console_service, "console")

for name, endpoint, ing in [("serviceEndDnsRecord", api_endpoint, api_ingress),
                            ("consoleEndDnsRecord", console_endpoint, console_ingress)]:
    aws.route53.Record(name,
        zone_id=zone_id,
        name=endpoint,
        type="CNAME",
        ttl=300,
        records=[ing.status.load_balancer.ingress[0].hostname])

pulumi.export("serviceUrl", f"https://{api_endpoint}")
pulumi.export("consoleUrl", f"https://{console_endpoint}")
