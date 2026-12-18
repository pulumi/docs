import json

import pulumi
import pulumi_kubernetes as k8s
import pulumi_random as random
import pulumi_tls as tls

config = pulumi.Config()
image_tag = config.require("imageTag")
cert_manager_email = config.require("certManagerEmail")

org = pulumi.get_organization()
stack = pulumi.get_stack()
infra = pulumi.StackReference(f"{org}/selfhosted-aks-01-infrastructure/{stack}")
cluster = pulumi.StackReference(f"{org}/selfhosted-aks-02-kubernetes/{stack}")

api_domain = cluster.require_output("apiDomain")
console_domain = cluster.require_output("consoleDomain")

provider = k8s.Provider("provider",
    kubeconfig=cluster.require_output("kubeconfig"),
    delete_unreachable=True)
k8s_opts = pulumi.ResourceOptions(provider=provider)

namespace = k8s.core.v1.Namespace("pulumi-service",
    metadata={"name": "pulumi-service"}, opts=k8s_opts)
ns = namespace.metadata.name


def secret(name, data):
    return k8s.core.v1.Secret(f"pulumi-selfhosted-{name}",
        metadata={"namespace": ns},
        string_data=data,
        opts=k8s_opts)


def from_secret(env_name, s, key):
    return {"name": env_name, "value_from": {"secret_key_ref": {"name": s.metadata.name, "key": key}}}


license_secret = secret("license-key", {"key": config.require_secret("licenseKey")})
ag_grid_secret = secret("ag-grid-license-key", {"key": config.get_secret("agGridLicenseKey") or ""})
db_secret = secret("mysql-db-conn", {
    "host": infra.require_output("dbEndpoint"),
    "username": infra.require_output("dbLogin"),
    "password": infra.require_output("dbPassword"),
})
azure_secret = secret("azure-credentials", {
    "clientSecret": infra.require_output("adApplicationSecret"),
    "storageKey": infra.require_output("storageKey"),
})
smtp_secret = secret("smtp-secret", {
    "server": config.get("smtpServer") or "",
    "username": config.get("smtpUsername") or "",
    "password": config.get_secret("smtpPassword") or "",
    "fromaddress": config.get("smtpFromAddress") or "message@pulumi.com",
})
recaptcha_secret = secret("recaptcha-secret", {
    "secretKey": config.get_secret("recaptchaSecretKey") or "",
    "siteKey": config.get("recaptchaSiteKey") or "",
})

saml_key = tls.PrivateKey("ssoPrivateKey", algorithm="RSA", rsa_bits=4096)
saml_cert = tls.SelfSignedCert("ssoCert",
    allowed_uses=["cert_signing"],
    private_key_pem=saml_key.private_key_pem,
    subject={"common_name": api_domain},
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


def blob(key):
    return pulumi.Output.concat("azblob://", infra.require_output(key))


api_labels = {"app": "pulumi-api"}
k8s.apps.v1.Deployment("pulumi-selfhosted-pulumi-api",
    metadata={"namespace": ns, "name": "pulumi-api-deployment"},
    spec={
        "selector": {"match_labels": api_labels},
        "replicas": config.get_int("apiReplicas") or 2,
        "template": {
            "metadata": {"labels": api_labels},
            "spec": {
                "init_containers": [{
                    "name": "pulumi-migration",
                    "image": f"pulumi/migrations:{image_tag}",
                    "resources": {"requests": {"cpu": "128m", "memory": "128Mi"}},
                    "env": [
                        from_secret("PULUMI_DATABASE_ENDPOINT", db_secret, "host"),
                        from_secret("MYSQL_ROOT_USERNAME", db_secret, "username"),
                        from_secret("MYSQL_ROOT_PASSWORD", db_secret, "password"),
                        from_secret("PULUMI_DATABASE_PING_ENDPOINT", db_secret, "host"),
                        {"name": "RUN_MIGRATIONS_EXTERNALLY", "value": "true"},
                    ],
                }],
                "containers": [{
                    "name": "pulumi-api",
                    "image": f"pulumi/service:{image_tag}",
                    "resources": {"requests": {"cpu": "2048m", "memory": "1024Mi"}},
                    "ports": [{"container_port": 8080, "name": "http"}],
                    "env": [
                        from_secret("PULUMI_LICENSE_KEY", license_secret, "key"),
                        from_secret("PULUMI_DATABASE_ENDPOINT", db_secret, "host"),
                        from_secret("PULUMI_DATABASE_USER_NAME", db_secret, "username"),
                        from_secret("PULUMI_DATABASE_USER_PASSWORD", db_secret, "password"),
                        from_secret("SAML_CERTIFICATE_PUBLIC_KEY", saml_secret, "pubkey"),
                        from_secret("SAML_CERTIFICATE_PRIVATE_KEY", saml_secret, "privatekey"),
                        from_secret("OIDC_KEYS", oidc_secret, "v1"),
                        from_secret("OIDC_KEYS_V2", oidc_secret, "v2"),
                        from_secret("AZURE_CLIENT_SECRET", azure_secret, "clientSecret"),
                        from_secret("AZURE_STORAGE_KEY", azure_secret, "storageKey"),
                        from_secret("SMTP_SERVER", smtp_secret, "server"),
                        from_secret("SMTP_USERNAME", smtp_secret, "username"),
                        from_secret("SMTP_PASSWORD", smtp_secret, "password"),
                        from_secret("SMTP_GENERIC_SENDER", smtp_secret, "fromaddress"),
                        from_secret("RECAPTCHA_SECRET_KEY", recaptcha_secret, "secretKey"),
                        {"name": "PULUMI_ENTERPRISE", "value": "true"},
                        {"name": "PULUMI_API_DOMAIN", "value": api_domain},
                        {"name": "PULUMI_CONSOLE_DOMAIN", "value": console_domain},
                        {"name": "PULUMI_DATABASE_NAME", "value": "pulumi"},
                        {"name": "AZURE_CLIENT_ID", "value": infra.require_output("adApplicationId")},
                        {"name": "AZURE_TENANT_ID", "value": infra.require_output("tenantId")},
                        {"name": "AZURE_SUBSCRIPTION_ID", "value": infra.require_output("subscriptionId")},
                        {"name": "AZURE_STORAGE_ACCOUNT", "value": infra.require_output("storageAccountName")},
                        {"name": "PULUMI_AZURE_KV_URI", "value": infra.require_output("keyvaultUri")},
                        {"name": "PULUMI_AZURE_KV_KEY_NAME", "value": infra.require_output("keyvaultKeyName")},
                        {"name": "PULUMI_AZURE_KV_KEY_VERSION", "value": infra.require_output("keyvaultKeyVersion")},
                        {"name": "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", "value": blob("checkpointBlobName")},
                        {"name": "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", "value": blob("policyBlobName")},
                        {"name": "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", "value": blob("escBlobName")},
                        {"name": "PULUMI_ENGINE_EVENTS_SCHEMA_V2", "value": config.get("engineEventsSchemaV2") or "true"},
                        {"name": "PULUMI_ENGINE_EVENTS_LEGACY_WRITE", "value": config.get("engineEventsLegacyWrite") or "false"},
                    ],
                }],
            },
        },
    },
    opts=k8s_opts)

api_service = k8s.core.v1.Service("pulumi-selfhosted-pulumi-api",
    metadata={"namespace": ns, "name": "pulumi-api-service"},
    spec={"ports": [{"port": 80, "target_port": 8080, "name": "http"}], "selector": api_labels},
    opts=k8s_opts)

console_labels = {"app": "pulumi-console"}
k8s.apps.v1.Deployment("pulumi-selfhosted-pulumi-console",
    metadata={"namespace": ns, "name": "pulumi-console-deployment"},
    spec={
        "selector": {"match_labels": console_labels},
        "replicas": config.get_int("consoleReplicas") or 2,
        "template": {
            "metadata": {"labels": console_labels},
            "spec": {
                "containers": [{
                    "name": "pulumi-console",
                    "image": f"pulumi/console:{image_tag}",
                    "resources": {"requests": {"cpu": "1024m", "memory": "512Mi"}},
                    "ports": [{"container_port": 3000, "name": "http"}],
                    "env": [
                        {"name": "PULUMI_CONSOLE_DOMAIN", "value": console_domain},
                        {"name": "PULUMI_HOMEPAGE_DOMAIN", "value": console_domain},
                        {"name": "SAML_SSO_ENABLED", "value": config.get("samlSsoEnabled") or "false"},
                        {"name": "PULUMI_API", "value": pulumi.Output.concat("https://", api_domain)},
                        {"name": "PULUMI_API_INTERNAL_ENDPOINT",
                         "value": pulumi.Output.concat("http://", api_service.metadata.name, ".", ns, ":80")},
                        from_secret("RECAPTCHA_SITE_KEY", recaptcha_secret, "siteKey"),
                        from_secret("AG_GRID_LICENSE_KEY", ag_grid_secret, "key"),
                    ],
                }],
            },
        },
    },
    opts=k8s_opts)

console_service = k8s.core.v1.Service("pulumi-selfhosted-pulumi-console",
    metadata={"namespace": ns, "name": "pulumi-console-service"},
    spec={"ports": [{"port": 80, "target_port": 3000, "name": "http"}], "selector": console_labels},
    opts=k8s_opts)

issuer = k8s.apiextensions.CustomResource("letsencrypt",
    api_version="cert-manager.io/v1",
    kind="ClusterIssuer",
    metadata={"name": "letsencrypt"},
    spec={
        "acme": {
            "server": "https://acme-v02.api.letsencrypt.org/directory",
            "email": cert_manager_email,
            "privateKeySecretRef": {"name": "letsencrypt-account-key"},
            "solvers": [{
                "dns01": {
                    "azureDNS": {
                        "subscriptionID": infra.require_output("subscriptionId"),
                        "resourceGroupName": cluster.require_output("azureDnsZoneResourceGroup"),
                        "hostedZoneName": cluster.require_output("azureDnsZone"),
                        "environment": "AzurePublicCloud",
                        "managedIdentity": {"clientID": cluster.require_output("managedClientId")},
                    },
                },
            }],
        },
    },
    opts=k8s_opts)

tls_secret_name = "pulumi-selfhosted-tls"
k8s.apiextensions.CustomResource("pulumi-selfhosted-cert",
    api_version="cert-manager.io/v1",
    kind="Certificate",
    metadata={"namespace": ns},
    spec={
        "secretName": tls_secret_name,
        "dnsNames": [api_domain, console_domain],
        "issuerRef": {"name": issuer.metadata["name"], "kind": "ClusterIssuer"},
    },
    opts=k8s_opts)

ingress_annotations = {"nginx.ingress.kubernetes.io/proxy-body-size": "50m"}
ingress_allow_list = config.get("ingressAllowList")
if ingress_allow_list:
    ingress_annotations["nginx.ingress.kubernetes.io/whitelist-source-range"] = ingress_allow_list


def rule(host, service):
    return {
        "host": host,
        "http": {"paths": [{
            "path": "/",
            "path_type": "Prefix",
            "backend": {"service": {"name": service.metadata.name, "port": {"name": "http"}}},
        }]},
    }


k8s.networking.v1.Ingress("pulumi-selfhosted-ingress",
    metadata={"namespace": ns, "name": "pulumi-service-ingress", "annotations": ingress_annotations},
    spec={
        "ingress_class_name": "nginx",
        "tls": [{"hosts": [api_domain, console_domain], "secret_name": tls_secret_name}],
        "rules": [rule(api_domain, api_service), rule(console_domain, console_service)],
    },
    opts=k8s_opts)

pulumi.export("serviceUrl", pulumi.Output.concat("https://", api_domain))
pulumi.export("consoleUrl", pulumi.Output.concat("https://", console_domain))
