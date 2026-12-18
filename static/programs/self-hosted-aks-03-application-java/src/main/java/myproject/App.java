package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.core.Output;
import com.pulumi.kubernetes.Provider;
import com.pulumi.kubernetes.ProviderArgs;
import com.pulumi.kubernetes.apiextensions.CustomResource;
import com.pulumi.kubernetes.apiextensions.CustomResourceArgs;
import com.pulumi.kubernetes.apps.v1.Deployment;
import com.pulumi.kubernetes.apps.v1.DeploymentArgs;
import com.pulumi.kubernetes.apps.v1.inputs.DeploymentSpecArgs;
import com.pulumi.kubernetes.core.v1.Namespace;
import com.pulumi.kubernetes.core.v1.NamespaceArgs;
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
import com.pulumi.kubernetes.core.v1.inputs.ServicePortArgs;
import com.pulumi.kubernetes.core.v1.inputs.ServiceSpecArgs;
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
import com.pulumi.kubernetes.networking.v1.inputs.IngressTLSArgs;
import com.pulumi.kubernetes.networking.v1.inputs.ServiceBackendPortArgs;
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
import java.util.function.Function;

public class App {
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

    static IngressRuleArgs rule(Output<String> host, Service service) {
        return IngressRuleArgs.builder()
            .host(host)
            .http(HTTPIngressRuleValueArgs.builder()
                .paths(HTTPIngressPathArgs.builder()
                    .path("/")
                    .pathType("Prefix")
                    .backend(IngressBackendArgs.builder()
                        .service(IngressServiceBackendArgs.builder()
                            .name(service.metadata().applyValue(m -> m.name().orElse("")))
                            .port(ServiceBackendPortArgs.builder().name("http").build())
                            .build())
                        .build())
                    .build())
                .build())
            .build();
    }

    static String quote(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") + "\"";
    }

    public static void stack(Context ctx) {
        var config = ctx.config();
        var imageTag = config.require("imageTag");
        var certManagerEmail = config.require("certManagerEmail");

        var org = ctx.organizationName();
        var stackName = ctx.stackName();
        var infra = new StackReference(org + "/selfhosted-aks-01-infrastructure/" + stackName);
        var cluster = new StackReference(org + "/selfhosted-aks-02-kubernetes/" + stackName);
        Function<String, Output<String>> infraOut = key -> infra.requireOutput(key).applyValue(Object::toString);
        Function<String, Output<String>> clusterOut = key -> cluster.requireOutput(key).applyValue(Object::toString);
        Function<String, Output<String>> secretOr = key -> config.getSecret(key).orElse(Output.of(""));

        var apiDomain = clusterOut.apply("apiDomain");
        var consoleDomain = clusterOut.apply("consoleDomain");

        var provider = new Provider("provider", ProviderArgs.builder()
            .kubeconfig(clusterOut.apply("kubeconfig"))
            .deleteUnreachable(true)
            .build());
        var k8sOpts = CustomResourceOptions.builder().provider(provider).build();

        var namespace = new Namespace("pulumi-service", NamespaceArgs.builder()
            .metadata(ObjectMetaArgs.builder().name("pulumi-service").build())
            .build(), k8sOpts);
        var ns = namespace.metadata().applyValue(m -> m.name().orElse(""));

        java.util.function.BiFunction<String, Map<String, Output<String>>, Secret> secret = (name, data) ->
            new Secret("pulumi-selfhosted-" + name, SecretArgs.builder()
                .metadata(ObjectMetaArgs.builder().namespace(ns).build())
                .stringData(Output.all(new ArrayList<>(data.values())).applyValue(values -> {
                    var keys = new ArrayList<>(data.keySet());
                    var result = new HashMap<String, String>();
                    for (int i = 0; i < keys.size(); i++) {
                        result.put(keys.get(i), values.get(i));
                    }
                    return result;
                }))
                .build(), k8sOpts);

        var licenseSecret = secret.apply("license-key", Map.of("key", config.requireSecret("licenseKey")));
        var agGridSecret = secret.apply("ag-grid-license-key", Map.of("key", secretOr.apply("agGridLicenseKey")));
        var dbSecret = secret.apply("mysql-db-conn", Map.of(
            "host", infraOut.apply("dbEndpoint"),
            "username", infraOut.apply("dbLogin"),
            "password", infraOut.apply("dbPassword")));
        var azureSecret = secret.apply("azure-credentials", Map.of(
            "clientSecret", infraOut.apply("adApplicationSecret"),
            "storageKey", infraOut.apply("storageKey")));
        var smtpSecret = secret.apply("smtp-secret", Map.of(
            "server", Output.of(config.get("smtpServer").orElse("")),
            "username", Output.of(config.get("smtpUsername").orElse("")),
            "password", secretOr.apply("smtpPassword"),
            "fromaddress", Output.of(config.get("smtpFromAddress").orElse("message@pulumi.com"))));
        var recaptchaSecret = secret.apply("recaptcha-secret", Map.of(
            "secretKey", secretOr.apply("recaptchaSecretKey"),
            "siteKey", Output.of(config.get("recaptchaSiteKey").orElse(""))));

        var samlKey = new PrivateKey("ssoPrivateKey", PrivateKeyArgs.builder()
            .algorithm("RSA")
            .rsaBits(4096)
            .build());
        var samlCert = new SelfSignedCert("ssoCert", SelfSignedCertArgs.builder()
            .allowedUses("cert_signing")
            .privateKeyPem(samlKey.privateKeyPem())
            .subject(SelfSignedCertSubjectArgs.builder().commonName(apiDomain).build())
            .validityPeriodHours(365 * 24)
            .build());
        var samlSecret = secret.apply("saml-secrets", Map.of(
            "pubkey", samlCert.certPem(),
            "privatekey", samlKey.privateKeyPem()));

        Function<String, Output<String>> oidcKeySet = name -> {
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

        Function<String, Output<String>> blob = key -> infraOut.apply(key).applyValue(name -> "azblob://" + name);

        var apiLabels = Map.of("app", "pulumi-api");
        new Deployment("pulumi-selfhosted-pulumi-api", DeploymentArgs.builder()
            .metadata(ObjectMetaArgs.builder().namespace(ns).name("pulumi-api-deployment").build())
            .spec(DeploymentSpecArgs.builder()
                .selector(LabelSelectorArgs.builder().matchLabels(apiLabels).build())
                .replicas(config.getInteger("apiReplicas").orElse(2))
                .template(PodTemplateSpecArgs.builder()
                    .metadata(ObjectMetaArgs.builder().labels(apiLabels).build())
                    .spec(PodSpecArgs.builder()
                        .initContainers(ContainerArgs.builder()
                            .name("pulumi-migration")
                            .image("pulumi/migrations:" + imageTag)
                            .resources(ResourceRequirementsArgs.builder()
                                .requests(Map.of("cpu", "128m", "memory", "128Mi"))
                                .build())
                            .env(
                                fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "host"),
                                fromSecret("MYSQL_ROOT_USERNAME", dbSecret, "username"),
                                fromSecret("MYSQL_ROOT_PASSWORD", dbSecret, "password"),
                                fromSecret("PULUMI_DATABASE_PING_ENDPOINT", dbSecret, "host"),
                                env("RUN_MIGRATIONS_EXTERNALLY", "true"))
                            .build())
                        .containers(ContainerArgs.builder()
                            .name("pulumi-api")
                            .image("pulumi/service:" + imageTag)
                            .resources(ResourceRequirementsArgs.builder()
                                .requests(Map.of("cpu", "2048m", "memory", "1024Mi"))
                                .build())
                            .ports(ContainerPortArgs.builder().containerPort(8080).name("http").build())
                            .env(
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
                                env("PULUMI_ENTERPRISE", "true"),
                                env("PULUMI_API_DOMAIN", apiDomain),
                                env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                                env("PULUMI_DATABASE_NAME", "pulumi"),
                                env("AZURE_CLIENT_ID", infraOut.apply("adApplicationId")),
                                env("AZURE_TENANT_ID", infraOut.apply("tenantId")),
                                env("AZURE_SUBSCRIPTION_ID", infraOut.apply("subscriptionId")),
                                env("AZURE_STORAGE_ACCOUNT", infraOut.apply("storageAccountName")),
                                env("PULUMI_AZURE_KV_URI", infraOut.apply("keyvaultUri")),
                                env("PULUMI_AZURE_KV_KEY_NAME", infraOut.apply("keyvaultKeyName")),
                                env("PULUMI_AZURE_KV_KEY_VERSION", infraOut.apply("keyvaultKeyVersion")),
                                env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", blob.apply("checkpointBlobName")),
                                env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", blob.apply("policyBlobName")),
                                env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", blob.apply("escBlobName")),
                                env("PULUMI_ENGINE_EVENTS_SCHEMA_V2", config.get("engineEventsSchemaV2").orElse("true")),
                                env("PULUMI_ENGINE_EVENTS_LEGACY_WRITE", config.get("engineEventsLegacyWrite").orElse("false")))
                            .build())
                        .build())
                    .build())
                .build())
            .build(), k8sOpts);

        var apiService = new Service("pulumi-selfhosted-pulumi-api", ServiceArgs.builder()
            .metadata(ObjectMetaArgs.builder().namespace(ns).name("pulumi-api-service").build())
            .spec(ServiceSpecArgs.builder()
                .ports(ServicePortArgs.builder().port(80).targetPort(8080).name("http").build())
                .selector(apiLabels)
                .build())
            .build(), k8sOpts);

        var consoleLabels = Map.of("app", "pulumi-console");
        new Deployment("pulumi-selfhosted-pulumi-console", DeploymentArgs.builder()
            .metadata(ObjectMetaArgs.builder().namespace(ns).name("pulumi-console-deployment").build())
            .spec(DeploymentSpecArgs.builder()
                .selector(LabelSelectorArgs.builder().matchLabels(consoleLabels).build())
                .replicas(config.getInteger("consoleReplicas").orElse(2))
                .template(PodTemplateSpecArgs.builder()
                    .metadata(ObjectMetaArgs.builder().labels(consoleLabels).build())
                    .spec(PodSpecArgs.builder()
                        .containers(ContainerArgs.builder()
                            .name("pulumi-console")
                            .image("pulumi/console:" + imageTag)
                            .resources(ResourceRequirementsArgs.builder()
                                .requests(Map.of("cpu", "1024m", "memory", "512Mi"))
                                .build())
                            .ports(ContainerPortArgs.builder().containerPort(3000).name("http").build())
                            .env(
                                env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                                env("PULUMI_HOMEPAGE_DOMAIN", consoleDomain),
                                env("SAML_SSO_ENABLED", config.get("samlSsoEnabled").orElse("false")),
                                env("PULUMI_API", apiDomain.applyValue(d -> "https://" + d)),
                                env("PULUMI_API_INTERNAL_ENDPOINT", Output.tuple(apiService.metadata(), ns)
                                    .applyValue(t -> "http://" + t.t1.name().orElse("") + "." + t.t2 + ":80")),
                                fromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
                                fromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"))
                            .build())
                        .build())
                    .build())
                .build())
            .build(), k8sOpts);

        var consoleService = new Service("pulumi-selfhosted-pulumi-console", ServiceArgs.builder()
            .metadata(ObjectMetaArgs.builder().namespace(ns).name("pulumi-console-service").build())
            .spec(ServiceSpecArgs.builder()
                .ports(ServicePortArgs.builder().port(80).targetPort(3000).name("http").build())
                .selector(consoleLabels)
                .build())
            .build(), k8sOpts);

        var issuerSpec = Output.tuple(infraOut.apply("subscriptionId"), clusterOut.apply("azureDnsZoneResourceGroup"),
                clusterOut.apply("azureDnsZone"), clusterOut.apply("managedClientId"))
            .applyValue(t -> (Object) Map.of("acme", Map.of(
                "server", "https://acme-v02.api.letsencrypt.org/directory",
                "email", certManagerEmail,
                "privateKeySecretRef", Map.of("name", "letsencrypt-account-key"),
                "solvers", List.of(Map.of("dns01", Map.of("azureDNS", Map.of(
                    "subscriptionID", t.t1,
                    "resourceGroupName", t.t2,
                    "hostedZoneName", t.t3,
                    "environment", "AzurePublicCloud",
                    "managedIdentity", Map.of("clientID", t.t4))))))));
        new CustomResource("letsencrypt", CustomResourceArgs.builder()
            .apiVersion("cert-manager.io/v1")
            .kind("ClusterIssuer")
            .metadata(ObjectMetaArgs.builder().name("letsencrypt").build())
            .otherFields(Map.of("spec", issuerSpec))
            .build(), k8sOpts);

        var tlsSecretName = "pulumi-selfhosted-tls";
        var certSpec = Output.tuple(apiDomain, consoleDomain).applyValue(t -> (Object) Map.of(
            "secretName", tlsSecretName,
            "dnsNames", List.of(t.t1, t.t2),
            "issuerRef", Map.of("name", "letsencrypt", "kind", "ClusterIssuer")));
        new CustomResource("pulumi-selfhosted-cert", CustomResourceArgs.builder()
            .apiVersion("cert-manager.io/v1")
            .kind("Certificate")
            .metadata(ObjectMetaArgs.builder().namespace(ns).build())
            .otherFields(Map.of("spec", certSpec))
            .build(), k8sOpts);

        var annotations = new HashMap<String, String>();
        annotations.put("nginx.ingress.kubernetes.io/proxy-body-size", "50m");
        config.get("ingressAllowList").ifPresent(allowList ->
            annotations.put("nginx.ingress.kubernetes.io/whitelist-source-range", allowList));

        new Ingress("pulumi-selfhosted-ingress", IngressArgs.builder()
            .metadata(ObjectMetaArgs.builder()
                .namespace(ns)
                .name("pulumi-service-ingress")
                .annotations(annotations)
                .build())
            .spec(IngressSpecArgs.builder()
                .ingressClassName("nginx")
                .tls(IngressTLSArgs.builder()
                    .hosts(Output.tuple(apiDomain, consoleDomain).applyValue(t -> List.of(t.t1, t.t2)))
                    .secretName(tlsSecretName)
                    .build())
                .rules(rule(apiDomain, apiService), rule(consoleDomain, consoleService))
                .build())
            .build(), k8sOpts);

        ctx.export("serviceUrl", apiDomain.applyValue(d -> "https://" + d));
        ctx.export("consoleUrl", consoleDomain.applyValue(d -> "https://" + d));
    }
}
