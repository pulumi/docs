import * as pulumi from "@pulumi/pulumi";
import * as k8s from "@pulumi/kubernetes";
import * as random from "@pulumi/random";
import * as tls from "@pulumi/tls";

const config = new pulumi.Config();
const imageTag = config.require("imageTag");
const certManagerEmail = config.require("certManagerEmail");

const org = pulumi.getOrganization();
const stack = pulumi.getStack();
const infra = new pulumi.StackReference(`${org}/selfhosted-aks-01-infrastructure/${stack}`);
const cluster = new pulumi.StackReference(`${org}/selfhosted-aks-02-kubernetes/${stack}`);
const infraOut = (key: string) => infra.requireOutput(key).apply(v => v as string);
const clusterOut = (key: string) => cluster.requireOutput(key).apply(v => v as string);

const apiDomain = clusterOut("apiDomain");
const consoleDomain = clusterOut("consoleDomain");

const provider = new k8s.Provider("provider", {
    kubeconfig: clusterOut("kubeconfig"),
    deleteUnreachable: true,
});
const k8sOpts = { provider };

const namespace = new k8s.core.v1.Namespace("pulumi-service", {
    metadata: { name: "pulumi-service" },
}, k8sOpts);
const ns = namespace.metadata.name;

const secret = (name: string, stringData: Record<string, pulumi.Input<string>>) =>
    new k8s.core.v1.Secret(`pulumi-selfhosted-${name}`, {
        metadata: { namespace: ns },
        stringData,
    }, k8sOpts);

const fromSecret = (name: string, s: k8s.core.v1.Secret, key: string) => ({
    name,
    valueFrom: { secretKeyRef: { name: s.metadata.name, key } },
});

const licenseSecret = secret("license-key", { key: config.requireSecret("licenseKey") });
const agGridSecret = secret("ag-grid-license-key", { key: config.getSecret("agGridLicenseKey") ?? "" });
const dbSecret = secret("mysql-db-conn", {
    host: infraOut("dbEndpoint"),
    username: infraOut("dbLogin"),
    password: infraOut("dbPassword"),
});
const azureSecret = secret("azure-credentials", {
    clientSecret: infraOut("adApplicationSecret"),
    storageKey: infraOut("storageKey"),
});
const smtpSecret = secret("smtp-secret", {
    server: config.get("smtpServer") ?? "",
    username: config.get("smtpUsername") ?? "",
    password: config.getSecret("smtpPassword") ?? "",
    fromaddress: config.get("smtpFromAddress") ?? "message@pulumi.com",
});
const recaptchaSecret = secret("recaptcha-secret", {
    secretKey: config.getSecret("recaptchaSecretKey") ?? "",
    siteKey: config.get("recaptchaSiteKey") ?? "",
});

const samlKey = new tls.PrivateKey("ssoPrivateKey", {
    algorithm: "RSA",
    rsaBits: 4096,
});
const samlCert = new tls.SelfSignedCert("ssoCert", {
    allowedUses: ["cert_signing"],
    privateKeyPem: samlKey.privateKeyPem,
    subject: { commonName: apiDomain },
    validityPeriodHours: 365 * 24,
});
const samlSecret = secret("saml-secrets", {
    pubkey: samlCert.certPem,
    privatekey: samlKey.privateKeyPem,
});

const oidcKeySet = (name: string) => {
    const keyId = new random.RandomId(`${name}-key-id`, { byteLength: 32 }, { protect: true });
    const key = new tls.PrivateKey(`${name}-key-pair`, { algorithm: "RSA", rsaBits: 4096 }, { protect: true });
    return pulumi.secret(pulumi.all([keyId.hex, key.privateKeyPem])
        .apply(([kid, privateKeyPem]) => JSON.stringify([{ kid, privateKeyPem }])));
};
const oidcSecret = secret("oidc-keys", {
    v1: oidcKeySet("oidc-jwk-0"),
    v2: oidcKeySet("oidc-v2-jwk-0"),
});

const apiLabels = { app: "pulumi-api" };
new k8s.apps.v1.Deployment("pulumi-selfhosted-pulumi-api", {
    metadata: { namespace: ns, name: "pulumi-api-deployment" },
    spec: {
        selector: { matchLabels: apiLabels },
        replicas: config.getNumber("apiReplicas") ?? 2,
        template: {
            metadata: { labels: apiLabels },
            spec: {
                initContainers: [{
                    name: "pulumi-migration",
                    image: `pulumi/migrations:${imageTag}`,
                    resources: { requests: { cpu: "128m", memory: "128Mi" } },
                    env: [
                        fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "host"),
                        fromSecret("MYSQL_ROOT_USERNAME", dbSecret, "username"),
                        fromSecret("MYSQL_ROOT_PASSWORD", dbSecret, "password"),
                        fromSecret("PULUMI_DATABASE_PING_ENDPOINT", dbSecret, "host"),
                        { name: "RUN_MIGRATIONS_EXTERNALLY", value: "true" },
                    ],
                }],
                containers: [{
                    name: "pulumi-api",
                    image: `pulumi/service:${imageTag}`,
                    resources: { requests: { cpu: "2048m", memory: "1024Mi" } },
                    ports: [{ containerPort: 8080, name: "http" }],
                    env: [
                        fromSecret("PULUMI_LICENSE_KEY", licenseSecret, "key"),
                        fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "host"),
                        fromSecret("PULUMI_DATABASE_USER_NAME", dbSecret, "username"),
                        fromSecret("PULUMI_DATABASE_USER_PASSWORD", dbSecret, "password"),
                        fromSecret("SAML_CERTIFICATE_PUBLIC_KEY", samlSecret, "pubkey"),
                        fromSecret("SAML_CERTIFICATE_PRIVATE_KEY", samlSecret, "privatekey"),
                        fromSecret("OIDC_KEYS", oidcSecret, "v1"),
                        fromSecret("OIDC_KEYS_V2", oidcSecret, "v2"),
                        fromSecret("AZURE_CLIENT_SECRET", azureSecret, "clientSecret"),
                        fromSecret("AZURE_STORAGE_KEY", azureSecret, "storageKey"),
                        fromSecret("SMTP_SERVER", smtpSecret, "server"),
                        fromSecret("SMTP_USERNAME", smtpSecret, "username"),
                        fromSecret("SMTP_PASSWORD", smtpSecret, "password"),
                        fromSecret("SMTP_GENERIC_SENDER", smtpSecret, "fromaddress"),
                        fromSecret("RECAPTCHA_SECRET_KEY", recaptchaSecret, "secretKey"),
                        { name: "PULUMI_ENTERPRISE", value: "true" },
                        { name: "PULUMI_API_DOMAIN", value: apiDomain },
                        { name: "PULUMI_CONSOLE_DOMAIN", value: consoleDomain },
                        { name: "PULUMI_DATABASE_NAME", value: "pulumi" },
                        { name: "AZURE_CLIENT_ID", value: infraOut("adApplicationId") },
                        { name: "AZURE_TENANT_ID", value: infraOut("tenantId") },
                        { name: "AZURE_SUBSCRIPTION_ID", value: infraOut("subscriptionId") },
                        { name: "AZURE_STORAGE_ACCOUNT", value: infraOut("storageAccountName") },
                        { name: "PULUMI_AZURE_KV_URI", value: infraOut("keyvaultUri") },
                        { name: "PULUMI_AZURE_KV_KEY_NAME", value: infraOut("keyvaultKeyName") },
                        { name: "PULUMI_AZURE_KV_KEY_VERSION", value: infraOut("keyvaultKeyVersion") },
                        { name: "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", value: pulumi.interpolate`azblob://${infraOut("checkpointBlobName")}` },
                        { name: "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", value: pulumi.interpolate`azblob://${infraOut("policyBlobName")}` },
                        { name: "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", value: pulumi.interpolate`azblob://${infraOut("escBlobName")}` },
                        { name: "PULUMI_ENGINE_EVENTS_SCHEMA_V2", value: config.get("engineEventsSchemaV2") ?? "true" },
                        { name: "PULUMI_ENGINE_EVENTS_LEGACY_WRITE", value: config.get("engineEventsLegacyWrite") ?? "false" },
                    ],
                }],
            },
        },
    },
}, k8sOpts);

const apiService = new k8s.core.v1.Service("pulumi-selfhosted-pulumi-api", {
    metadata: { namespace: ns, name: "pulumi-api-service" },
    spec: {
        ports: [{ port: 80, targetPort: 8080, name: "http" }],
        selector: apiLabels,
    },
}, k8sOpts);

const consoleLabels = { app: "pulumi-console" };
new k8s.apps.v1.Deployment("pulumi-selfhosted-pulumi-console", {
    metadata: { namespace: ns, name: "pulumi-console-deployment" },
    spec: {
        selector: { matchLabels: consoleLabels },
        replicas: config.getNumber("consoleReplicas") ?? 2,
        template: {
            metadata: { labels: consoleLabels },
            spec: {
                containers: [{
                    name: "pulumi-console",
                    image: `pulumi/console:${imageTag}`,
                    resources: { requests: { cpu: "1024m", memory: "512Mi" } },
                    ports: [{ containerPort: 3000, name: "http" }],
                    env: [
                        { name: "PULUMI_CONSOLE_DOMAIN", value: consoleDomain },
                        { name: "PULUMI_HOMEPAGE_DOMAIN", value: consoleDomain },
                        { name: "SAML_SSO_ENABLED", value: config.get("samlSsoEnabled") ?? "false" },
                        { name: "PULUMI_API", value: pulumi.interpolate`https://${apiDomain}` },
                        { name: "PULUMI_API_INTERNAL_ENDPOINT", value: pulumi.interpolate`http://${apiService.metadata.name}.${ns}:80` },
                        fromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
                        fromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"),
                    ],
                }],
            },
        },
    },
}, k8sOpts);

const consoleService = new k8s.core.v1.Service("pulumi-selfhosted-pulumi-console", {
    metadata: { namespace: ns, name: "pulumi-console-service" },
    spec: {
        ports: [{ port: 80, targetPort: 3000, name: "http" }],
        selector: consoleLabels,
    },
}, k8sOpts);

const issuer = new k8s.apiextensions.CustomResource("letsencrypt", {
    apiVersion: "cert-manager.io/v1",
    kind: "ClusterIssuer",
    metadata: { name: "letsencrypt" },
    spec: {
        acme: {
            server: "https://acme-v02.api.letsencrypt.org/directory",
            email: certManagerEmail,
            privateKeySecretRef: { name: "letsencrypt-account-key" },
            solvers: [{
                dns01: {
                    azureDNS: {
                        subscriptionID: infraOut("subscriptionId"),
                        resourceGroupName: clusterOut("azureDnsZoneResourceGroup"),
                        hostedZoneName: clusterOut("azureDnsZone"),
                        environment: "AzurePublicCloud",
                        managedIdentity: { clientID: clusterOut("managedClientId") },
                    },
                },
            }],
        },
    },
}, k8sOpts);

const tlsSecretName = "pulumi-selfhosted-tls";
new k8s.apiextensions.CustomResource("pulumi-selfhosted-cert", {
    apiVersion: "cert-manager.io/v1",
    kind: "Certificate",
    metadata: { namespace: ns },
    spec: {
        secretName: tlsSecretName,
        dnsNames: [apiDomain, consoleDomain],
        issuerRef: { name: issuer.metadata.name, kind: "ClusterIssuer" },
    },
}, k8sOpts);

const ingressAnnotations: Record<string, string> = {
    "nginx.ingress.kubernetes.io/proxy-body-size": "50m",
};
const ingressAllowList = config.get("ingressAllowList");
if (ingressAllowList) {
    ingressAnnotations["nginx.ingress.kubernetes.io/whitelist-source-range"] = ingressAllowList;
}

const rule = (host: pulumi.Input<string>, service: k8s.core.v1.Service) => ({
    host,
    http: {
        paths: [{
            path: "/",
            pathType: "Prefix",
            backend: { service: { name: service.metadata.name, port: { name: "http" } } },
        }],
    },
});

new k8s.networking.v1.Ingress("pulumi-selfhosted-ingress", {
    metadata: { namespace: ns, name: "pulumi-service-ingress", annotations: ingressAnnotations },
    spec: {
        ingressClassName: "nginx",
        tls: [{ hosts: [apiDomain, consoleDomain], secretName: tlsSecretName }],
        rules: [rule(apiDomain, apiService), rule(consoleDomain, consoleService)],
    },
}, k8sOpts);

export const serviceUrl = pulumi.interpolate`https://${apiDomain}`;
export const consoleUrl = pulumi.interpolate`https://${consoleDomain}`;
