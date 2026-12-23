package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.acm.Certificate;
import com.pulumi.aws.acm.CertificateArgs;
import com.pulumi.aws.acm.CertificateValidation;
import com.pulumi.aws.acm.CertificateValidationArgs;
import com.pulumi.aws.route53.Record;
import com.pulumi.aws.route53.RecordArgs;
import com.pulumi.aws.route53.Route53Functions;
import com.pulumi.aws.route53.inputs.GetZoneArgs;
import com.pulumi.core.Either;
import com.pulumi.core.Output;
import com.pulumi.kubernetes.Provider;
import com.pulumi.kubernetes.ProviderArgs;
import com.pulumi.kubernetes.apps.v1.Deployment;
import com.pulumi.kubernetes.apps.v1.DeploymentArgs;
import com.pulumi.kubernetes.apps.v1.inputs.DeploymentSpecArgs;
import com.pulumi.kubernetes.core.v1.Secret;
import com.pulumi.kubernetes.core.v1.SecretArgs;
import com.pulumi.kubernetes.core.v1.Service;
import com.pulumi.kubernetes.core.v1.ServiceArgs;
import com.pulumi.kubernetes.core.v1.inputs.ContainerArgs;
import com.pulumi.kubernetes.core.v1.inputs.ContainerPortArgs;
import com.pulumi.kubernetes.core.v1.inputs.EnvVarArgs;
import com.pulumi.kubernetes.core.v1.inputs.EnvVarSourceArgs;
import com.pulumi.kubernetes.core.v1.inputs.PodSpecArgs;
import com.pulumi.kubernetes.core.v1.inputs.PodTemplateSpecArgs;
import com.pulumi.kubernetes.core.v1.inputs.ResourceRequirementsArgs;
import com.pulumi.kubernetes.core.v1.inputs.SecretKeySelectorArgs;
import com.pulumi.kubernetes.core.v1.inputs.SecretVolumeSourceArgs;
import com.pulumi.kubernetes.core.v1.inputs.ServicePortArgs;
import com.pulumi.kubernetes.core.v1.inputs.ServiceSpecArgs;
import com.pulumi.kubernetes.core.v1.inputs.VolumeArgs;
import com.pulumi.kubernetes.core.v1.inputs.TolerationArgs;
import com.pulumi.kubernetes.core.v1.inputs.TopologySpreadConstraintArgs;
import com.pulumi.kubernetes.core.v1.inputs.VolumeMountArgs;
import com.pulumi.kubernetes.meta.v1.inputs.LabelSelectorArgs;
import com.pulumi.kubernetes.meta.v1.inputs.ObjectMetaArgs;
import com.pulumi.kubernetes.networking.v1.Ingress;
import com.pulumi.kubernetes.networking.v1.IngressArgs;
import com.pulumi.kubernetes.networking.v1.inputs.HTTPIngressPathArgs;
import com.pulumi.kubernetes.networking.v1.inputs.HTTPIngressRuleValueArgs;
import com.pulumi.kubernetes.networking.v1.inputs.IngressBackendArgs;
import com.pulumi.kubernetes.networking.v1.inputs.IngressRuleArgs;
import com.pulumi.kubernetes.networking.v1.inputs.IngressServiceBackendArgs;
import com.pulumi.kubernetes.networking.v1.inputs.IngressSpecArgs;
import com.pulumi.kubernetes.networking.v1.inputs.ServiceBackendPortArgs;
import com.pulumi.kubernetes.policy.v1.PodDisruptionBudget;
import com.pulumi.kubernetes.policy.v1.PodDisruptionBudgetArgs;
import com.pulumi.kubernetes.policy.v1.inputs.PodDisruptionBudgetSpecArgs;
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
import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class App {
    static final String NAMESPACE = "pulumi-service";

    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    static EnvVarArgs env(String name, Output<String> value) {
        return EnvVarArgs.builder().name(name).value(value).build();
    }

    static EnvVarArgs env(String name, String value) {
        return env(name, Output.of(value));
    }

    static EnvVarArgs fromSecret(String name, Secret secret, String key) {
        return EnvVarArgs.builder()
            .name(name)
            .valueFrom(EnvVarSourceArgs.builder()
                .secretKeyRef(SecretKeySelectorArgs.builder()
                    .name(secret.metadata().applyValue(m -> m.name().orElse("")))
                    .key(key)
                    .build())
                .build())
            .build();
    }

    static ObjectMetaArgs meta(String name) {
        var builder = ObjectMetaArgs.builder().namespace(NAMESPACE);
        return name == null ? builder.build() : builder.name(name).build();
    }

    @SuppressWarnings("unchecked")
    public static void stack(Context ctx) {
        var config = ctx.config();
        var hostedZoneDomainName = config.require("hostedZoneDomainName");
        var imageTag = config.require("imageTag");
        var awsKMSKeyArn = config.get("awsKMSKeyArn").orElse("");
        var encryptionKey = config.getSecret("encryptionKey");
        if (awsKMSKeyArn.isEmpty() && config.get("encryptionKey").isEmpty()) {
            throw new RuntimeException("Set either awsKMSKeyArn or encryptionKey.");
        }

        var domain = config.require("hostedZoneDomainSubdomain") + "." + hostedZoneDomainName;
        var apiEndpoint = "api." + domain;
        var consoleEndpoint = "app." + domain;

        var refs = new HashMap<String, StackReference>();
        for (var project : List.of("selfhosted-05-ekscluster", "selfhosted-10-cluster-services",
                "selfhosted-15-state-policies-mgmt", "selfhosted-20-database", "selfhosted-25-insights", "selfhosted-30-esc")) {
            refs.put(project, new StackReference(ctx.organizationName() + "/" + project + "/" + ctx.stackName()));
        }
        java.util.function.BiFunction<String, String, Output<String>> out =
            (project, key) -> refs.get(project).requireOutput(key).applyValue(Object::toString);
        var dbConn = refs.get("selfhosted-20-database").requireOutput("dbConn").applyValue(v -> (Map<String, Object>) v);
        java.util.function.Function<String, Output<String>> secretOr =
            key -> config.getSecret(key).applyValue(v -> v.orElse(""));

        var provider = new Provider("provider", ProviderArgs.builder()
            .kubeconfig(out.apply("selfhosted-05-ekscluster", "kubeconfig"))
            .deleteUnreachable(true)
            .build());
        var k8sOpts = CustomResourceOptions.builder().provider(provider).build();

        java.util.function.BiFunction<String, Map<String, Output<String>>, Secret> secret = (name, data) ->
            new Secret("pulumi-selfhosted-" + name, SecretArgs.builder()
                .metadata(meta(null))
                .stringData(Output.all(new ArrayList<>(data.values())).applyValue(values -> {
                    var keys = new ArrayList<>(data.keySet());
                    Map<String, String> result = new HashMap<>();
                    for (int i = 0; i < keys.size(); i++) {
                        result.put(keys.get(i), values.get(i));
                    }
                    return result;
                }))
                .build(), k8sOpts);

        var licenseSecret = secret.apply("license-key", Map.of("key", config.requireSecret("licenseKey")));
        var agGridSecret = secret.apply("ag-grid-license-key", Map.of("key", secretOr.apply("agGridLicenseKey")));
        var dbSecret = secret.apply("mysql-db-conn", Map.of(
            "host", dbConn.applyValue(db -> db.get("host").toString()),
            "endpoint", dbConn.applyValue(db -> db.get("host") + ":" + db.get("port")),
            "username", dbConn.applyValue(db -> db.get("username").toString()),
            "password", dbConn.applyValue(db -> db.get("password").toString()).asSecret()));
        var smtpSecret = secret.apply("smtp-secret", Map.of(
            "server", Output.of(config.get("smtpServer").orElse("")),
            "username", Output.of(config.get("smtpUsername").orElse("")),
            "password", secretOr.apply("smtpPassword"),
            "fromaddress", Output.of(config.get("smtpGenericSender").orElse(""))));
        var recaptchaSecret = secret.apply("recaptcha-secret", Map.of(
            "secretKey", secretOr.apply("recaptchaSecretKey"),
            "siteKey", Output.of(config.get("recaptchaSiteKey").orElse(""))));
        var openSearchSecret = secret.apply("opensearch-secrets", Map.of(
            "username", out.apply("selfhosted-25-insights", "openSearchUser"),
            "password", out.apply("selfhosted-25-insights", "openSearchPassword"),
            "endpoint", out.apply("selfhosted-25-insights", "openSearchEndpoint")));
        var githubSecret = secret.apply("github-secrets", Map.of(
            "oauthEndpoint", Output.of(config.get("github_oauth_endpoint").orElse("")),
            "oauthId", Output.of(config.get("github_oauth_id").orElse("")),
            "oauthSecret", secretOr.apply("github_oauth_secret")));

        var samlKey = new PrivateKey("ssoPrivateKey", PrivateKeyArgs.builder()
            .algorithm("RSA")
            .rsaBits(4096)
            .build());
        var samlCert = new SelfSignedCert("ssoCert", SelfSignedCertArgs.builder()
            .allowedUses("cert_signing")
            .privateKeyPem(samlKey.privateKeyPem())
            .subject(SelfSignedCertSubjectArgs.builder().commonName(apiEndpoint).build())
            .validityPeriodHours(365 * 24)
            .build());
        var samlSecret = secret.apply("saml-secrets", Map.of(
            "pubkey", samlCert.certPem(),
            "privatekey", samlKey.privateKeyPem()));

        java.util.function.Function<String, Output<String>> oidcKeySet = name -> {
            var protect = CustomResourceOptions.builder().protect(true).build();
            var keyId = new RandomId(name + "-key-id", RandomIdArgs.builder().byteLength(32).build(), protect);
            var key = new PrivateKey(name + "-key-pair", PrivateKeyArgs.builder()
                .algorithm("RSA")
                .rsaBits(4096)
                .build(), protect);
            return Output.tuple(keyId.hex(), key.privateKeyPem())
                .applyValue(t -> "[{\"kid\":\"" + t.t1 + "\",\"privateKeyPem\":" + quote(t.t2) + "}]")
                .asSecret();
        };
        var oidcSecret = secret.apply("oidc-keys", Map.of(
            "v1", oidcKeySet.apply("oidc-jwk-0"),
            "v2", oidcKeySet.apply("oidc-v2-jwk-0")));

        var encryptionEnv = env("PULUMI_KMS_KEY", awsKMSKeyArn);
        var volumes = new ArrayList<VolumeArgs>();
        var volumeMounts = new ArrayList<VolumeMountArgs>();
        if (awsKMSKeyArn.isEmpty()) {
            new Secret("pulumi-selfhosted-local-keys", SecretArgs.builder()
                .metadata(meta("pulumilocalkeys"))
                .stringData(encryptionKey.applyValue(k -> Map.of("pulumilocalkeys", k.orElseThrow())))
                .build(), k8sOpts);
            encryptionEnv = env("PULUMI_LOCAL_KEYS", "/encryptionservice/pulumilocalkeys");
            volumes.add(VolumeArgs.builder()
                .name("encryptionservice")
                .secret(SecretVolumeSourceArgs.builder().secretName("pulumilocalkeys").build())
                .build());
            volumeMounts.add(VolumeMountArgs.builder()
                .name("encryptionservice")
                .mountPath("/encryptionservice")
                .readOnly(true)
                .build());
        }

        java.util.function.BiFunction<String, String, Output<String>> s3 =
            (project, key) -> out.apply(project, key).applyValue(name -> "s3://" + name);
        var region = ctx.config("aws").require("region");

        var pulumiNodeSelector = Map.of("self-hosted-pulumi", "true");
        var pulumiToleration = TolerationArgs.builder()
            .key("self-hosted-pulumi")
            .operator("Equal")
            .value("true")
            .effect("NoSchedule")
            .build();

        var apiLabels = Map.of("app", "pulumi-api");
        new Deployment("pulumi-selfhosted-pulumi-api", DeploymentArgs.builder()
            .metadata(meta("pulumi-api-deployment"))
            .spec(DeploymentSpecArgs.builder()
                .selector(LabelSelectorArgs.builder().matchLabels(apiLabels).build())
                .replicas(config.getInteger("apiReplicas").orElse(2))
                .template(PodTemplateSpecArgs.builder()
                    .metadata(ObjectMetaArgs.builder().labels(apiLabels).build())
                    .spec(PodSpecArgs.builder()
                        .nodeSelector(pulumiNodeSelector)
                        .tolerations(pulumiToleration)
                        .topologySpreadConstraints(TopologySpreadConstraintArgs.builder()
                            .maxSkew(1)
                            .topologyKey("kubernetes.io/hostname")
                            .whenUnsatisfiable("ScheduleAnyway")
                            .labelSelector(LabelSelectorArgs.builder().matchLabels(apiLabels).build())
                            .build())
                        .initContainers(ContainerArgs.builder()
                            .name("pulumi-migration")
                            .image("pulumi/migrations:" + imageTag)
                            .resources(ResourceRequirementsArgs.builder()
                                .requests(Map.of("cpu", "128m", "memory", "128Mi"))
                                .build())
                            .env(
                                fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
                                fromSecret("MYSQL_ROOT_USERNAME", dbSecret, "username"),
                                fromSecret("MYSQL_ROOT_PASSWORD", dbSecret, "password"),
                                fromSecret("PULUMI_DATABASE_PING_ENDPOINT", dbSecret, "host"),
                                env("RUN_MIGRATIONS_EXTERNALLY", "true"))
                            .build())
                        .volumes(volumes)
                        .containers(ContainerArgs.builder()
                            .name("pulumi-api")
                            .image("pulumi/service:" + imageTag)
                            .resources(ResourceRequirementsArgs.builder()
                                .requests(Map.of("cpu", "2048m", "memory", "1024Mi"))
                                .build())
                            .ports(ContainerPortArgs.builder().containerPort(8080).name("http").build())
                            .volumeMounts(volumeMounts)
                            .env(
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
                                env("PULUMI_ENTERPRISE", "true"),
                                env("PULUMI_API_DOMAIN", apiEndpoint),
                                env("PULUMI_CONSOLE_DOMAIN", consoleEndpoint),
                                env("PULUMI_DATABASE_NAME", "pulumi"),
                                env("AWS_REGION", region),
                                env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", s3.apply("selfhosted-15-state-policies-mgmt", "policyPacksS3BucketName")),
                                env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", s3.apply("selfhosted-15-state-policies-mgmt", "checkpointsS3BucketName")),
                                env("PULUMI_ENGINE_EVENTS_BLOB_STORAGE_ENDPOINT", s3.apply("selfhosted-15-state-policies-mgmt", "eventsS3BucketName")),
                                env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", s3.apply("selfhosted-30-esc", "escBucketName")),
                                env("PULUMI_ENGINE_EVENTS_SCHEMA_V2", config.get("engineEventsSchemaV2").orElse("true")),
                                env("PULUMI_ENGINE_EVENTS_LEGACY_WRITE", config.get("engineEventsLegacyWrite").orElse("false")))
                            .build())
                        .build())
                    .build())
                .build())
            .build(), k8sOpts);

        var apiService = new Service("pulumi-selfhosted-pulumi-api", ServiceArgs.builder()
            .metadata(meta("pulumi-api-service"))
            .spec(ServiceSpecArgs.builder()
                .ports(ServicePortArgs.builder().port(80).targetPort(8080).name("api").build())
                .selector(apiLabels)
                .build())
            .build(), k8sOpts);

        var consoleLabels = Map.of("app", "pulumi-console");
        new Deployment("pulumi-selfhosted-pulumi-console", DeploymentArgs.builder()
            .metadata(meta("pulumi-console-deployment"))
            .spec(DeploymentSpecArgs.builder()
                .selector(LabelSelectorArgs.builder().matchLabels(consoleLabels).build())
                .replicas(config.getInteger("consoleReplicas").orElse(2))
                .template(PodTemplateSpecArgs.builder()
                    .metadata(ObjectMetaArgs.builder().labels(consoleLabels).build())
                    .spec(PodSpecArgs.builder()
                        .nodeSelector(pulumiNodeSelector)
                        .tolerations(pulumiToleration)
                        .topologySpreadConstraints(TopologySpreadConstraintArgs.builder()
                            .maxSkew(1)
                            .topologyKey("kubernetes.io/hostname")
                            .whenUnsatisfiable("ScheduleAnyway")
                            .labelSelector(LabelSelectorArgs.builder().matchLabels(consoleLabels).build())
                            .build())
                        .containers(ContainerArgs.builder()
                            .name("pulumi-console")
                            .image("pulumi/console:" + imageTag)
                            .resources(ResourceRequirementsArgs.builder()
                                .requests(Map.of("cpu", "512m", "memory", "512Mi"))
                                .build())
                            .ports(ContainerPortArgs.builder().containerPort(3000).name("http").build())
                            .env(
                                env("PULUMI_CONSOLE_DOMAIN", consoleEndpoint),
                                env("PULUMI_HOMEPAGE_DOMAIN", consoleEndpoint),
                                env("SAML_SSO_ENABLED", config.get("samlSsoEnabled").orElse("false")),
                                env("PULUMI_API", "https://" + apiEndpoint),
                                env("PULUMI_API_INTERNAL_ENDPOINT", apiService.metadata()
                                    .applyValue(m -> "http://" + m.name().orElse("") + "." + NAMESPACE + ":80")),
                                env("PULUMI_HIDE_EMAIL_LOGIN", config.get("consoleHideEmailLogin").orElse("false")),
                                env("PULUMI_HIDE_EMAIL_SIGNUP", config.get("consoleHideEmailSignup").orElse("false")),
                                fromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
                                fromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"),
                                fromSecret("GITHUB_OAUTH_ENDPOINT", githubSecret, "oauthEndpoint"),
                                fromSecret("GITHUB_OAUTH_ID", githubSecret, "oauthId"),
                                fromSecret("GITHUB_OAUTH_SECRET", githubSecret, "oauthSecret"))
                            .build())
                        .build())
                    .build())
                .build())
            .build(), k8sOpts);

        var consoleService = new Service("pulumi-selfhosted-pulumi-console", ServiceArgs.builder()
            .metadata(meta("pulumi-console-service"))
            .spec(ServiceSpecArgs.builder()
                .ports(ServicePortArgs.builder().port(80).targetPort(3000).name("console").build())
                .selector(consoleLabels)
                .build())
            .build(), k8sOpts);

        for (var entry : Map.of("pulumi-api", apiLabels, "pulumi-console", consoleLabels).entrySet()) {
            new PodDisruptionBudget(entry.getKey(), PodDisruptionBudgetArgs.builder()
                .metadata(ObjectMetaArgs.builder().namespace(NAMESPACE).labels(entry.getValue()).build())
                .spec(PodDisruptionBudgetSpecArgs.builder()
                    .maxUnavailable(1)
                    .selector(LabelSelectorArgs.builder().matchLabels(entry.getValue()).build())
                    .build())
                .build(), k8sOpts);
        }

        var certificate = new Certificate("cert", CertificateArgs.builder()
            .domainName("*." + domain)
            .subjectAlternativeNames(domain)
            .validationMethod("DNS")
            .keyAlgorithm("EC_secp384r1")
            .build());
        var zoneId = Route53Functions.getZone(GetZoneArgs.builder()
            .name(hostedZoneDomainName)
            .privateZone(false)
            .build()).applyValue(z -> z.zoneId());
        var validationOption = certificate.domainValidationOptions().applyValue(o -> o.get(0));
        var validationRecord = new Record("certValidation", RecordArgs.builder()
            .name(validationOption.applyValue(o -> o.resourceRecordName().orElse("")))
            .records(validationOption.applyValue(o -> List.of(o.resourceRecordValue().orElse(""))))
            .type(validationOption.applyValue(o -> Either.ofLeft(o.resourceRecordType().orElse(""))))
            .ttl(60)
            .zoneId(zoneId)
            .build());
        var certificateValidation = new CertificateValidation("cert", CertificateValidationArgs.builder()
            .certificateArn(certificate.arn())
            .validationRecordFqdns(validationRecord.fqdn().applyValue(f -> List.of(f)))
            .build());

        var albSecurityGroupId = out.apply("selfhosted-10-cluster-services", "albSecurityGroupId");
        var apiIngress = ingress("pulumi-api", apiEndpoint, apiService, "api", "/api/status",
            certificateValidation.certificateArn(), albSecurityGroupId, k8sOpts);
        var consoleIngress = ingress("pulumi-console", consoleEndpoint, consoleService, "console", null,
            certificateValidation.certificateArn(), albSecurityGroupId, k8sOpts);

        for (var entry : Map.of(
                "serviceEndDnsRecord", Map.entry(apiEndpoint, apiIngress),
                "consoleEndDnsRecord", Map.entry(consoleEndpoint, consoleIngress)).entrySet()) {
            new Record(entry.getKey(), RecordArgs.builder()
                .zoneId(zoneId)
                .name(entry.getValue().getKey())
                .type("CNAME")
                .ttl(300)
                .records(entry.getValue().getValue().status().applyValue(s ->
                    List.of(s.get().loadBalancer().get().ingress().get(0).hostname().orElse(""))))
                .build());
        }

        ctx.export("serviceUrl", Output.of("https://" + apiEndpoint));
        ctx.export("consoleUrl", Output.of("https://" + consoleEndpoint));
    }

    static Ingress ingress(String name, String host, Service service, String portName, String healthcheckPath,
                           Output<String> certificateArn, Output<String> securityGroupId,
                           CustomResourceOptions opts) {
        var annotations = Output.tuple(certificateArn, securityGroupId).applyValue(t -> {
            var map = new HashMap<String, String>();
            map.put("kubernetes.io/ingress.class", "alb");
            map.put("alb.ingress.kubernetes.io/target-type", "ip");
            map.put("alb.ingress.kubernetes.io/scheme", "internet-facing");
            map.put("alb.ingress.kubernetes.io/certificate-arn", t.t1);
            map.put("alb.ingress.kubernetes.io/listen-ports", "[{\"HTTP\": 80}, {\"HTTPS\": 443}]");
            map.put("alb.ingress.kubernetes.io/ssl-policy", "ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09");
            map.put("alb.ingress.kubernetes.io/security-groups", t.t2);
            if (healthcheckPath != null) {
                map.put("alb.ingress.kubernetes.io/healthcheck-path", healthcheckPath);
            }
            return (Map<String, String>) map;
        });
        return new Ingress(name, IngressArgs.builder()
            .metadata(ObjectMetaArgs.builder()
                .namespace(NAMESPACE)
                .labels(Map.of("app", "pulumi"))
                .annotations(annotations)
                .build())
            .spec(IngressSpecArgs.builder()
                .rules(IngressRuleArgs.builder()
                    .host(host)
                    .http(HTTPIngressRuleValueArgs.builder()
                        .paths(HTTPIngressPathArgs.builder()
                            .path("/")
                            .pathType("Prefix")
                            .backend(IngressBackendArgs.builder()
                                .service(IngressServiceBackendArgs.builder()
                                    .name(service.metadata().applyValue(m -> m.name().orElse("")))
                                    .port(ServiceBackendPortArgs.builder().name(portName).build())
                                    .build())
                                .build())
                            .build())
                        .build())
                    .build())
                .build())
            .build(), opts);
    }

    static String quote(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") + "\"";
    }
}
