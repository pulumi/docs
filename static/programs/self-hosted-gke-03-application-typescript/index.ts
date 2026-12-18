import * as pulumi from "@pulumi/pulumi";
import * as k8s from "@pulumi/kubernetes";
import * as random from "@pulumi/random";
import * as tls from "@pulumi/tls";

const config = new pulumi.Config();
const imageTag = config.require("imageTag");
const apiDomain = config.require("apiDomain");
const consoleDomain = config.require("consoleDomain");

const org = pulumi.getOrganization();
const stack = pulumi.getStack();
const infra = new pulumi.StackReference(`${org}/selfhosted-gke-01-infrastructure/${stack}`);
const cluster = new pulumi.StackReference(`${org}/selfhosted-gke-02-kubernetes/${stack}`);
const infraOut = (key: string) => infra.requireOutput(key) as pulumi.Output<string>;

const provider = new k8s.Provider("provider", {
    kubeconfig: cluster.requireOutput("kubeconfig"),
    deleteUnreachable: true,
});

const namespace = new k8s.core.v1.Namespace("pulumi-service", {
    metadata: { name: "pulumi-service" },
}, { provider });
const ns = namespace.metadata.name;

const secret = (name: string, stringData: Record<string, pulumi.Input<string>>, type?: string) =>
    new k8s.core.v1.Secret(`pulumi-selfhosted-${name}`, {
        metadata: { namespace: ns },
        type: type,
        stringData,
    }, { provider });

const licenseSecret = secret("license-key", { key: config.requireSecret("licenseKey") });
const agGridSecret = secret("ag-grid-license-key", { key: config.getSecret("agGridLicenseKey") ?? "" });
const dbSecret = secret("mysql-db-conn", {
    endpoint: pulumi.interpolate`${infraOut("dbHost")}:3306`,
    host: infraOut("dbHost"),
    username: infraOut("dbLogin"),
    password: infraOut("dbPassword"),
});
const storageSecret = secret("storage", {
    accessKeyId: infraOut("storageAccessKeyId"),
    secretAccessKey: infraOut("storageSecretAccessKey"),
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
const tlsSecret = secret("tls", {
    "tls.crt": config.requireSecret("tlsCert"),
    "tls.key": config.requireSecret("tlsKey"),
}, "kubernetes.io/tls");

const samlKey = new tls.PrivateKey("ssoPrivateKey", { algorithm: "RSA", rsaBits: 4096 });
const samlCert = new tls.SelfSignedCert("ssoCert", {
    allowedUses: ["cert_signing"],
    privateKeyPem: samlKey.privateKeyPem,
    subject: { commonName: apiDomain },
    validityPeriodHours: 365 * 24,
});
const samlSecret = secret("saml-secrets", { pubkey: samlCert.certPem, privatekey: samlKey.privateKeyPem });

const oidcKeySet = (name: string) => {
    const keyId = new random.RandomId(`${name}-key-id`, { byteLength: 32 }, { protect: true });
    const key = new tls.PrivateKey(`${name}-key-pair`, { algorithm: "RSA", rsaBits: 4096 }, { protect: true });
    return pulumi.secret(pulumi.jsonStringify([{ kid: keyId.hex, privateKeyPem: key.privateKeyPem }]));
};
const oidcSecret = secret("oidc-keys", { v1: oidcKeySet("oidc-jwk-0"), v2: oidcKeySet("oidc-v2-jwk-0") });

const localKey = new random.RandomString("pulumi-local-key", { length: 32, special: false }, { protect: true });
const localKeysSecret = new k8s.core.v1.Secret("pulumi-selfhosted-local-keys", {
    metadata: { namespace: ns, name: "pulumilocalkeys" },
    stringData: { pulumilocalkeys: localKey.result },
}, { provider });

const env = (name: string, value: pulumi.Input<string>) => ({ name, value });
const fromSecret = (name: string, s: k8s.core.v1.Secret, key: string) => ({
    name,
    valueFrom: { secretKeyRef: { name: s.metadata.name, key } },
});
const bucket = (key: string) =>
    pulumi.interpolate`s3://${infraOut(key)}?endpoint=storage.googleapis.com:443&s3ForcePathStyle=true`;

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
                        fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
                        fromSecret("MYSQL_ROOT_USERNAME", dbSecret, "username"),
                        fromSecret("MYSQL_ROOT_PASSWORD", dbSecret, "password"),
                        fromSecret("PULUMI_DATABASE_PING_ENDPOINT", dbSecret, "host"),
                        env("RUN_MIGRATIONS_EXTERNALLY", "true"),
                    ],
                }],
                containers: [{
                    name: "pulumi-api",
                    image: `pulumi/service:${imageTag}`,
                    resources: { requests: { cpu: "2048m", memory: "1024Mi" } },
                    ports: [{ containerPort: 8080, name: "http" }],
                    volumeMounts: [{ name: "local-keys", mountPath: "/encryptionservice", readOnly: true }],
                    env: [
                        fromSecret("PULUMI_LICENSE_KEY", licenseSecret, "key"),
                        fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
                        fromSecret("PULUMI_DATABASE_USER_NAME", dbSecret, "username"),
                        fromSecret("PULUMI_DATABASE_USER_PASSWORD", dbSecret, "password"),
                        fromSecret("SAML_CERTIFICATE_PUBLIC_KEY", samlSecret, "pubkey"),
                        fromSecret("SAML_CERTIFICATE_PRIVATE_KEY", samlSecret, "privatekey"),
                        fromSecret("OIDC_KEYS", oidcSecret, "v1"),
                        fromSecret("OIDC_KEYS_V2", oidcSecret, "v2"),
                        fromSecret("AWS_ACCESS_KEY_ID", storageSecret, "accessKeyId"),
                        fromSecret("AWS_SECRET_ACCESS_KEY", storageSecret, "secretAccessKey"),
                        fromSecret("SMTP_SERVER", smtpSecret, "server"),
                        fromSecret("SMTP_USERNAME", smtpSecret, "username"),
                        fromSecret("SMTP_PASSWORD", smtpSecret, "password"),
                        fromSecret("SMTP_GENERIC_SENDER", smtpSecret, "fromaddress"),
                        fromSecret("RECAPTCHA_SECRET_KEY", recaptchaSecret, "secretKey"),
                        env("PULUMI_ENTERPRISE", "true"),
                        env("PULUMI_API_DOMAIN", apiDomain),
                        env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                        env("PULUMI_DATABASE_NAME", "pulumi"),
                        env("PULUMI_LOCAL_KEYS", "/encryptionservice/pulumilocalkeys"),
                        env("AWS_REGION", "us-east-1"),
                        env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", bucket("checkpointBucketName")),
                        env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", bucket("policyBucketName")),
                        env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", bucket("escBucketName")),
                        env("PULUMI_ENGINE_EVENTS_SCHEMA_V2", config.get("engineEventsSchemaV2") ?? "true"),
                        env("PULUMI_ENGINE_EVENTS_LEGACY_WRITE", config.get("engineEventsLegacyWrite") ?? "false"),
                    ],
                }],
                volumes: [{ name: "local-keys", secret: { secretName: localKeysSecret.metadata.name } }],
            },
        },
    },
}, { provider });

const apiService = new k8s.core.v1.Service("pulumi-selfhosted-pulumi-api", {
    metadata: { namespace: ns, name: "pulumi-api-service" },
    spec: {
        ports: [{ port: 80, targetPort: 8080, name: "http" }],
        selector: apiLabels,
    },
}, { provider });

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
                        env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                        env("PULUMI_HOMEPAGE_DOMAIN", consoleDomain),
                        env("SAML_SSO_ENABLED", config.get("samlSsoEnabled") ?? "false"),
                        env("PULUMI_API", `https://${apiDomain}`),
                        env("PULUMI_API_INTERNAL_ENDPOINT", pulumi.interpolate`http://${apiService.metadata.name}.${ns}:80`),
                        fromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
                        fromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"),
                    ],
                }],
            },
        },
    },
}, { provider });

const consoleService = new k8s.core.v1.Service("pulumi-selfhosted-pulumi-console", {
    metadata: { namespace: ns, name: "pulumi-console-service" },
    spec: {
        ports: [{ port: 80, targetPort: 3000, name: "http" }],
        selector: consoleLabels,
    },
}, { provider });

const ingressAllowList = config.get("ingressAllowList");
const rule = (host: string, service: k8s.core.v1.Service) => ({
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
    metadata: {
        namespace: ns,
        name: "pulumi-service-ingress",
        annotations: {
            "nginx.ingress.kubernetes.io/proxy-body-size": "50m",
            ...(ingressAllowList ? { "nginx.ingress.kubernetes.io/whitelist-source-range": ingressAllowList } : {}),
        },
    },
    spec: {
        ingressClassName: "nginx",
        tls: [{ hosts: [apiDomain, consoleDomain], secretName: tlsSecret.metadata.name }],
        rules: [rule(apiDomain, apiService), rule(consoleDomain, consoleService)],
    },
}, { provider });

export const serviceUrl = `https://${apiDomain}`;
export const consoleUrl = `https://${consoleDomain}`;
