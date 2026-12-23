import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";
import * as k8s from "@pulumi/kubernetes";
import * as random from "@pulumi/random";
import * as tls from "@pulumi/tls";

const config = new pulumi.Config();
const hostedZoneDomainName = config.require("hostedZoneDomainName");
const hostedZoneDomainSubdomain = config.require("hostedZoneDomainSubdomain");
const imageTag = config.require("imageTag");
const awsKMSKeyArn = config.get("awsKMSKeyArn");
const encryptionKey = config.getSecret("encryptionKey");
if (!awsKMSKeyArn && !encryptionKey) {
    throw new Error("Set either awsKMSKeyArn or encryptionKey.");
}

const org = pulumi.getOrganization();
const stack = pulumi.getStack();
const ref = (project: string) => new pulumi.StackReference(`${org}/${project}/${stack}`);
const cluster = ref("selfhosted-05-ekscluster");
const clusterSvcs = ref("selfhosted-10-cluster-services");
const storage = ref("selfhosted-15-state-policies-mgmt");
const database = ref("selfhosted-20-database");
const insights = ref("selfhosted-25-insights");
const esc = ref("selfhosted-30-esc");

const dbConn = database.requireOutput("dbConn");
const namespace = "pulumi-service";
const domain = `${hostedZoneDomainSubdomain}.${hostedZoneDomainName}`;
const apiEndpoint = `api.${domain}`;
const consoleEndpoint = `app.${domain}`;

const provider = new k8s.Provider("provider", {
    kubeconfig: cluster.requireOutput("kubeconfig"),
    deleteUnreachable: true,
});
const k8sOpts = { provider: provider };

function secret(name: string, data: Record<string, pulumi.Input<string>>): k8s.core.v1.Secret {
    return new k8s.core.v1.Secret(`pulumi-selfhosted-${name}`, {
        metadata: { namespace: namespace },
        stringData: data,
    }, k8sOpts);
}

function fromSecret(envName: string, s: k8s.core.v1.Secret, key: string): k8s.types.input.core.v1.EnvVar {
    return { name: envName, valueFrom: { secretKeyRef: { name: s.metadata.name, key: key } } };
}

const licenseSecret = secret("license-key", { key: config.requireSecret("licenseKey") });
const agGridSecret = secret("ag-grid-license-key", { key: config.getSecret("agGridLicenseKey") ?? "" });
const dbSecret = secret("mysql-db-conn", {
    host: dbConn.apply(db => db.host),
    endpoint: dbConn.apply(db => `${db.host}:${db.port}`),
    username: dbConn.apply(db => db.username),
    password: dbConn.apply(db => db.password),
});
const smtpSecret = secret("smtp-secret", {
    server: config.get("smtpServer") ?? "",
    username: config.get("smtpUsername") ?? "",
    password: config.getSecret("smtpPassword") ?? "",
    fromaddress: config.get("smtpGenericSender") ?? "",
});
const recaptchaSecret = secret("recaptcha-secret", {
    secretKey: config.getSecret("recaptchaSecretKey") ?? "",
    siteKey: config.get("recaptchaSiteKey") ?? "",
});
const openSearchSecret = secret("opensearch-secrets", {
    username: insights.requireOutput("openSearchUser"),
    password: insights.requireOutput("openSearchPassword"),
    endpoint: insights.requireOutput("openSearchEndpoint"),
});
const githubSecret = secret("github-secrets", {
    oauthEndpoint: config.get("github_oauth_endpoint") ?? "",
    oauthId: config.get("github_oauth_id") ?? "",
    oauthSecret: config.getSecret("github_oauth_secret") ?? "",
});

const samlKey = new tls.PrivateKey("ssoPrivateKey", { algorithm: "RSA", rsaBits: 4096 });
const samlCert = new tls.SelfSignedCert("ssoCert", {
    allowedUses: ["cert_signing"],
    privateKeyPem: samlKey.privateKeyPem,
    subject: { commonName: apiEndpoint },
    validityPeriodHours: 365 * 24,
});
const samlSecret = secret("saml-secrets", {
    pubkey: samlCert.certPem,
    privatekey: samlKey.privateKeyPem,
});

function oidcKeySet(name: string): pulumi.Output<string> {
    const keyId = new random.RandomId(`${name}-key-id`, { byteLength: 32 }, { protect: true });
    const key = new tls.PrivateKey(`${name}-key-pair`, { algorithm: "RSA", rsaBits: 4096 }, { protect: true });
    return pulumi.secret(pulumi.jsonStringify([{ kid: keyId.hex, privateKeyPem: key.privateKeyPem }]));
}
const oidcSecret = secret("oidc-keys", {
    v1: oidcKeySet("oidc-jwk-0"),
    v2: oidcKeySet("oidc-v2-jwk-0"),
});

let encryptionEnv: k8s.types.input.core.v1.EnvVar;
let volumes: k8s.types.input.core.v1.Volume[] = [];
let volumeMounts: k8s.types.input.core.v1.VolumeMount[] = [];
if (awsKMSKeyArn) {
    encryptionEnv = { name: "PULUMI_KMS_KEY", value: awsKMSKeyArn };
} else {
    new k8s.core.v1.Secret("pulumi-selfhosted-local-keys", {
        metadata: { namespace: namespace, name: "pulumilocalkeys" },
        stringData: { pulumilocalkeys: encryptionKey! },
    }, k8sOpts);
    encryptionEnv = { name: "PULUMI_LOCAL_KEYS", value: "/encryptionservice/pulumilocalkeys" };
    volumes = [{ name: "encryptionservice", secret: { secretName: "pulumilocalkeys" } }];
    volumeMounts = [{ name: "encryptionservice", mountPath: "/encryptionservice", readOnly: true }];
}

const pulumiNodePlacement = {
    nodeSelector: { "self-hosted-pulumi": "true" },
    tolerations: [{ key: "self-hosted-pulumi", operator: "Equal", value: "true", effect: "NoSchedule" }],
};

const apiLabels = { app: "pulumi-api" };
const apiDeployment = new k8s.apps.v1.Deployment("pulumi-selfhosted-pulumi-api", {
    metadata: { namespace: namespace, name: "pulumi-api-deployment" },
    spec: {
        selector: { matchLabels: apiLabels },
        replicas: config.getNumber("apiReplicas") ?? 2,
        template: {
            metadata: { labels: apiLabels },
            spec: {
                ...pulumiNodePlacement,
                topologySpreadConstraints: [{
                    maxSkew: 1,
                    topologyKey: "kubernetes.io/hostname",
                    whenUnsatisfiable: "ScheduleAnyway",
                    labelSelector: { matchLabels: apiLabels },
                }],
                initContainers: [{
                    name: "pulumi-migration",
                    image: `pulumi/migrations:${imageTag}`,
                    resources: { requests: { cpu: "128m", memory: "128Mi" } },
                    env: [
                        fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
                        fromSecret("MYSQL_ROOT_USERNAME", dbSecret, "username"),
                        fromSecret("MYSQL_ROOT_PASSWORD", dbSecret, "password"),
                        fromSecret("PULUMI_DATABASE_PING_ENDPOINT", dbSecret, "host"),
                        { name: "RUN_MIGRATIONS_EXTERNALLY", value: "true" },
                    ],
                }],
                volumes: volumes,
                containers: [{
                    name: "pulumi-api",
                    image: `pulumi/service:${imageTag}`,
                    resources: { requests: { cpu: "2048m", memory: "1024Mi" } },
                    ports: [{ containerPort: 8080, name: "http" }],
                    volumeMounts: volumeMounts,
                    env: [
                        encryptionEnv,
                        fromSecret("PULUMI_LICENSE_KEY", licenseSecret, "key"),
                        fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
                        fromSecret("PULUMI_DATABASE_USER_NAME", dbSecret, "username"),
                        fromSecret("PULUMI_DATABASE_USER_PASSWORD", dbSecret, "password"),
                        fromSecret("SAML_CERTIFICATE_PUBLIC_KEY", samlSecret, "pubkey"),
                        fromSecret("SAML_CERTIFICATE_PRIVATE_KEY", samlSecret, "privatekey"),
                        fromSecret("OIDC_KEYS", oidcSecret, "v1"),
                        fromSecret("OIDC_KEYS_V2", oidcSecret, "v2"),
                        fromSecret("SMTP_SERVER", smtpSecret, "server"),
                        fromSecret("SMTP_USERNAME", smtpSecret, "username"),
                        fromSecret("SMTP_PASSWORD", smtpSecret, "password"),
                        fromSecret("SMTP_GENERIC_SENDER", smtpSecret, "fromaddress"),
                        fromSecret("RECAPTCHA_SECRET_KEY", recaptchaSecret, "secretKey"),
                        fromSecret("PULUMI_SEARCH_PASSWORD", openSearchSecret, "password"),
                        fromSecret("PULUMI_SEARCH_USER", openSearchSecret, "username"),
                        fromSecret("PULUMI_SEARCH_DOMAIN", openSearchSecret, "endpoint"),
                        { name: "PULUMI_ENTERPRISE", value: "true" },
                        { name: "PULUMI_API_DOMAIN", value: apiEndpoint },
                        { name: "PULUMI_CONSOLE_DOMAIN", value: consoleEndpoint },
                        { name: "PULUMI_DATABASE_NAME", value: "pulumi" },
                        { name: "AWS_REGION", value: aws.config.requireRegion() },
                        { name: "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", value: pulumi.interpolate`s3://${storage.requireOutput("policyPacksS3BucketName")}` },
                        { name: "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", value: pulumi.interpolate`s3://${storage.requireOutput("checkpointsS3BucketName")}` },
                        { name: "PULUMI_ENGINE_EVENTS_BLOB_STORAGE_ENDPOINT", value: pulumi.interpolate`s3://${storage.requireOutput("eventsS3BucketName")}` },
                        { name: "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", value: pulumi.interpolate`s3://${esc.requireOutput("escBucketName")}` },
                        { name: "PULUMI_ENGINE_EVENTS_SCHEMA_V2", value: config.get("engineEventsSchemaV2") ?? "true" },
                        { name: "PULUMI_ENGINE_EVENTS_LEGACY_WRITE", value: config.get("engineEventsLegacyWrite") ?? "false" },
                    ],
                }],
            },
        },
    },
}, k8sOpts);

const apiService = new k8s.core.v1.Service("pulumi-selfhosted-pulumi-api", {
    metadata: { namespace: namespace, name: "pulumi-api-service" },
    spec: {
        ports: [{ port: 80, targetPort: 8080, name: "api" }],
        selector: apiLabels,
    },
}, k8sOpts);

const consoleLabels = { app: "pulumi-console" };
const consoleDeployment = new k8s.apps.v1.Deployment("pulumi-selfhosted-pulumi-console", {
    metadata: { namespace: namespace, name: "pulumi-console-deployment" },
    spec: {
        selector: { matchLabels: consoleLabels },
        replicas: config.getNumber("consoleReplicas") ?? 2,
        template: {
            metadata: { labels: consoleLabels },
            spec: {
                ...pulumiNodePlacement,
                topologySpreadConstraints: [{
                    maxSkew: 1,
                    topologyKey: "kubernetes.io/hostname",
                    whenUnsatisfiable: "ScheduleAnyway",
                    labelSelector: { matchLabels: consoleLabels },
                }],
                containers: [{
                    name: "pulumi-console",
                    image: `pulumi/console:${imageTag}`,
                    resources: { requests: { cpu: "512m", memory: "512Mi" } },
                    ports: [{ containerPort: 3000, name: "http" }],
                    env: [
                        { name: "PULUMI_CONSOLE_DOMAIN", value: consoleEndpoint },
                        { name: "PULUMI_HOMEPAGE_DOMAIN", value: consoleEndpoint },
                        { name: "SAML_SSO_ENABLED", value: config.get("samlSsoEnabled") ?? "false" },
                        { name: "PULUMI_API", value: `https://${apiEndpoint}` },
                        { name: "PULUMI_API_INTERNAL_ENDPOINT", value: pulumi.interpolate`http://${apiService.metadata.name}.${namespace}:80` },
                        { name: "PULUMI_HIDE_EMAIL_LOGIN", value: config.get("consoleHideEmailLogin") ?? "false" },
                        { name: "PULUMI_HIDE_EMAIL_SIGNUP", value: config.get("consoleHideEmailSignup") ?? "false" },
                        fromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
                        fromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"),
                        fromSecret("GITHUB_OAUTH_ENDPOINT", githubSecret, "oauthEndpoint"),
                        fromSecret("GITHUB_OAUTH_ID", githubSecret, "oauthId"),
                        fromSecret("GITHUB_OAUTH_SECRET", githubSecret, "oauthSecret"),
                    ],
                }],
            },
        },
    },
}, k8sOpts);

const consoleService = new k8s.core.v1.Service("pulumi-selfhosted-pulumi-console", {
    metadata: { namespace: namespace, name: "pulumi-console-service" },
    spec: {
        ports: [{ port: 80, targetPort: 3000, name: "console" }],
        selector: consoleLabels,
    },
}, k8sOpts);

for (const [name, labels] of [["pulumi-api", apiLabels], ["pulumi-console", consoleLabels]] as const) {
    new k8s.policy.v1.PodDisruptionBudget(name, {
        metadata: { namespace: namespace, labels: labels },
        spec: { maxUnavailable: 1, selector: { matchLabels: labels } },
    }, k8sOpts);
}

const certificate = new aws.acm.Certificate("cert", {
    domainName: `*.${domain}`,
    subjectAlternativeNames: [domain],
    validationMethod: "DNS",
    keyAlgorithm: "EC_secp384r1",
});
const zoneId = aws.route53.getZoneOutput({ name: hostedZoneDomainName, privateZone: false }).zoneId;
const validationRecord = new aws.route53.Record("certValidation", {
    name: certificate.domainValidationOptions[0].resourceRecordName,
    records: [certificate.domainValidationOptions[0].resourceRecordValue],
    type: certificate.domainValidationOptions[0].resourceRecordType,
    ttl: 60,
    zoneId: zoneId,
});
const certificateValidation = new aws.acm.CertificateValidation("cert", {
    certificateArn: certificate.arn,
    validationRecordFqdns: [validationRecord.fqdn],
});

function ingress(name: string, host: string, service: k8s.core.v1.Service, portName: string, healthcheckPath?: string) {
    return new k8s.networking.v1.Ingress(name, {
        metadata: {
            namespace: namespace,
            labels: { app: "pulumi" },
            annotations: {
                "kubernetes.io/ingress.class": "alb",
                "alb.ingress.kubernetes.io/target-type": "ip",
                "alb.ingress.kubernetes.io/scheme": "internet-facing",
                "alb.ingress.kubernetes.io/certificate-arn": certificateValidation.certificateArn,
                "alb.ingress.kubernetes.io/listen-ports": '[{"HTTP": 80}, {"HTTPS": 443}]',
                "alb.ingress.kubernetes.io/ssl-policy": "ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09",
                "alb.ingress.kubernetes.io/security-groups": clusterSvcs.requireOutput("albSecurityGroupId"),
                ...(healthcheckPath ? { "alb.ingress.kubernetes.io/healthcheck-path": healthcheckPath } : {}),
            },
        },
        spec: {
            rules: [{
                host: host,
                http: {
                    paths: [{
                        path: "/",
                        pathType: "Prefix",
                        backend: { service: { name: service.metadata.name, port: { name: portName } } },
                    }],
                },
            }],
        },
    }, k8sOpts);
}

const apiIngress = ingress("pulumi-api", apiEndpoint, apiService, "api", "/api/status");
const consoleIngress = ingress("pulumi-console", consoleEndpoint, consoleService, "console");

new aws.route53.Record("serviceEndDnsRecord", {
    zoneId: zoneId,
    name: apiEndpoint,
    type: "CNAME",
    ttl: 300,
    records: [apiIngress.status.loadBalancer.ingress[0].hostname],
});
new aws.route53.Record("consoleEndDnsRecord", {
    zoneId: zoneId,
    name: consoleEndpoint,
    type: "CNAME",
    ttl: 300,
    records: [consoleIngress.status.loadBalancer.ingress[0].hostname],
});

export const serviceUrl = `https://${apiEndpoint}`;
export const consoleUrl = `https://${consoleEndpoint}`;
