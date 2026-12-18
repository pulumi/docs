using System.Collections.Generic;
using System.Text.Json;
using Pulumi;
using K8s = Pulumi.Kubernetes;
using Random = Pulumi.Random;
using Tls = Pulumi.Tls;
using CoreV1 = Pulumi.Kubernetes.Types.Inputs.Core.V1;
using MetaV1 = Pulumi.Kubernetes.Types.Inputs.Meta.V1;
using AppsV1 = Pulumi.Kubernetes.Types.Inputs.Apps.V1;
using NetV1 = Pulumi.Kubernetes.Types.Inputs.Networking.V1;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var imageTag = config.Require("imageTag");
    var certManagerEmail = config.Require("certManagerEmail");

    var org = Deployment.Instance.OrganizationName;
    var stack = Deployment.Instance.StackName;
    var infra = new StackReference($"{org}/selfhosted-aks-01-infrastructure/{stack}");
    var cluster = new StackReference($"{org}/selfhosted-aks-02-kubernetes/{stack}");
    Output<string> InfraOut(string key) => infra.RequireOutput(key).Apply(v => (string)v);
    Output<string> ClusterOut(string key) => cluster.RequireOutput(key).Apply(v => (string)v);
    Input<string> SecretOr(string key) => config.GetSecret(key) ?? Output.Create("");

    var apiDomain = ClusterOut("apiDomain");
    var consoleDomain = ClusterOut("consoleDomain");

    var provider = new K8s.Provider("provider", new()
    {
        KubeConfig = ClusterOut("kubeconfig"),
        DeleteUnreachable = true,
    });
    var k8sOpts = new CustomResourceOptions { Provider = provider };

    var namespaceResource = new K8s.Core.V1.Namespace("pulumi-service", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Name = "pulumi-service" },
    }, k8sOpts);
    var ns = namespaceResource.Metadata.Apply(m => m.Name);

    K8s.Core.V1.Secret Secret(string name, InputMap<string> data) => new($"pulumi-selfhosted-{name}", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns },
        StringData = data,
    }, k8sOpts);

    CoreV1.EnvVarArgs Env(string name, Input<string> value) => new() { Name = name, Value = value };
    CoreV1.EnvVarArgs FromSecret(string name, K8s.Core.V1.Secret s, string key) => new()
    {
        Name = name,
        ValueFrom = new CoreV1.EnvVarSourceArgs
        {
            SecretKeyRef = new CoreV1.SecretKeySelectorArgs { Name = s.Metadata.Apply(m => m.Name), Key = key },
        },
    };

    var licenseSecret = Secret("license-key", new() { ["key"] = config.RequireSecret("licenseKey") });
    var agGridSecret = Secret("ag-grid-license-key", new() { ["key"] = SecretOr("agGridLicenseKey") });
    var dbSecret = Secret("mysql-db-conn", new()
    {
        ["host"] = InfraOut("dbEndpoint"),
        ["username"] = InfraOut("dbLogin"),
        ["password"] = InfraOut("dbPassword"),
    });
    var azureSecret = Secret("azure-credentials", new()
    {
        ["clientSecret"] = InfraOut("adApplicationSecret"),
        ["storageKey"] = InfraOut("storageKey"),
    });
    var smtpSecret = Secret("smtp-secret", new()
    {
        ["server"] = config.Get("smtpServer") ?? "",
        ["username"] = config.Get("smtpUsername") ?? "",
        ["password"] = SecretOr("smtpPassword"),
        ["fromaddress"] = config.Get("smtpFromAddress") ?? "message@pulumi.com",
    });
    var recaptchaSecret = Secret("recaptcha-secret", new()
    {
        ["secretKey"] = SecretOr("recaptchaSecretKey"),
        ["siteKey"] = config.Get("recaptchaSiteKey") ?? "",
    });

    var samlKey = new Tls.PrivateKey("ssoPrivateKey", new() { Algorithm = "RSA", RsaBits = 4096 });
    var samlCert = new Tls.SelfSignedCert("ssoCert", new()
    {
        AllowedUses = { "cert_signing" },
        PrivateKeyPem = samlKey.PrivateKeyPem,
        Subject = new Tls.Inputs.SelfSignedCertSubjectArgs { CommonName = apiDomain },
        ValidityPeriodHours = 365 * 24,
    });
    var samlSecret = Secret("saml-secrets", new()
    {
        ["pubkey"] = samlCert.CertPem,
        ["privatekey"] = samlKey.PrivateKeyPem,
    });

    Output<string> OidcKeySet(string name)
    {
        var protect = new CustomResourceOptions { Protect = true };
        var keyId = new Random.RandomId($"{name}-key-id", new() { ByteLength = 32 }, protect);
        var key = new Tls.PrivateKey($"{name}-key-pair", new() { Algorithm = "RSA", RsaBits = 4096 }, protect);
        return Output.CreateSecret(Output.Tuple(keyId.Hex, key.PrivateKeyPem).Apply(t =>
            JsonSerializer.Serialize(new[] { new Dictionary<string, string> { ["kid"] = t.Item1, ["privateKeyPem"] = t.Item2 } })));
    }
    var oidcSecret = Secret("oidc-keys", new()
    {
        ["v1"] = OidcKeySet("oidc-jwk-0"),
        ["v2"] = OidcKeySet("oidc-v2-jwk-0"),
    });

    Output<string> Blob(string key) => Output.Format($"azblob://{InfraOut(key)}");

    var apiLabels = new InputMap<string> { ["app"] = "pulumi-api" };
    new K8s.Apps.V1.Deployment("pulumi-selfhosted-pulumi-api", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns, Name = "pulumi-api-deployment" },
        Spec = new AppsV1.DeploymentSpecArgs
        {
            Selector = new MetaV1.LabelSelectorArgs { MatchLabels = apiLabels },
            Replicas = config.GetInt32("apiReplicas") ?? 2,
            Template = new CoreV1.PodTemplateSpecArgs
            {
                Metadata = new MetaV1.ObjectMetaArgs { Labels = apiLabels },
                Spec = new CoreV1.PodSpecArgs
                {
                    InitContainers =
                    {
                        new CoreV1.ContainerArgs
                        {
                            Name = "pulumi-migration",
                            Image = $"pulumi/migrations:{imageTag}",
                            Resources = new CoreV1.ResourceRequirementsArgs { Requests = { ["cpu"] = "128m", ["memory"] = "128Mi" } },
                            Env =
                            {
                                FromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "host"),
                                FromSecret("MYSQL_ROOT_USERNAME", dbSecret, "username"),
                                FromSecret("MYSQL_ROOT_PASSWORD", dbSecret, "password"),
                                FromSecret("PULUMI_DATABASE_PING_ENDPOINT", dbSecret, "host"),
                                Env("RUN_MIGRATIONS_EXTERNALLY", "true"),
                            },
                        },
                    },
                    Containers =
                    {
                        new CoreV1.ContainerArgs
                        {
                            Name = "pulumi-api",
                            Image = $"pulumi/service:{imageTag}",
                            Resources = new CoreV1.ResourceRequirementsArgs { Requests = { ["cpu"] = "2048m", ["memory"] = "1024Mi" } },
                            Ports = { new CoreV1.ContainerPortArgs { ContainerPortValue = 8080, Name = "http" } },
                            Env =
                            {
                                FromSecret("PULUMI_LICENSE_KEY", licenseSecret, "key"),
                                FromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "host"),
                                FromSecret("PULUMI_DATABASE_USER_NAME", dbSecret, "username"),
                                FromSecret("PULUMI_DATABASE_USER_PASSWORD", dbSecret, "password"),
                                FromSecret("SAML_CERTIFICATE_PUBLIC_KEY", samlSecret, "pubkey"),
                                FromSecret("SAML_CERTIFICATE_PRIVATE_KEY", samlSecret, "privatekey"),
                                FromSecret("OIDC_KEYS", oidcSecret, "v1"),
                                FromSecret("OIDC_KEYS_V2", oidcSecret, "v2"),
                                FromSecret("AZURE_CLIENT_SECRET", azureSecret, "clientSecret"),
                                FromSecret("AZURE_STORAGE_KEY", azureSecret, "storageKey"),
                                FromSecret("SMTP_SERVER", smtpSecret, "server"),
                                FromSecret("SMTP_USERNAME", smtpSecret, "username"),
                                FromSecret("SMTP_PASSWORD", smtpSecret, "password"),
                                FromSecret("SMTP_GENERIC_SENDER", smtpSecret, "fromaddress"),
                                FromSecret("RECAPTCHA_SECRET_KEY", recaptchaSecret, "secretKey"),
                                Env("PULUMI_ENTERPRISE", "true"),
                                Env("PULUMI_API_DOMAIN", apiDomain),
                                Env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                                Env("PULUMI_DATABASE_NAME", "pulumi"),
                                Env("AZURE_CLIENT_ID", InfraOut("adApplicationId")),
                                Env("AZURE_TENANT_ID", InfraOut("tenantId")),
                                Env("AZURE_SUBSCRIPTION_ID", InfraOut("subscriptionId")),
                                Env("AZURE_STORAGE_ACCOUNT", InfraOut("storageAccountName")),
                                Env("PULUMI_AZURE_KV_URI", InfraOut("keyvaultUri")),
                                Env("PULUMI_AZURE_KV_KEY_NAME", InfraOut("keyvaultKeyName")),
                                Env("PULUMI_AZURE_KV_KEY_VERSION", InfraOut("keyvaultKeyVersion")),
                                Env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", Blob("checkpointBlobName")),
                                Env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", Blob("policyBlobName")),
                                Env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", Blob("escBlobName")),
                                Env("PULUMI_ENGINE_EVENTS_SCHEMA_V2", config.Get("engineEventsSchemaV2") ?? "true"),
                                Env("PULUMI_ENGINE_EVENTS_LEGACY_WRITE", config.Get("engineEventsLegacyWrite") ?? "false"),
                            },
                        },
                    },
                },
            },
        },
    }, k8sOpts);

    var apiService = new K8s.Core.V1.Service("pulumi-selfhosted-pulumi-api", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns, Name = "pulumi-api-service" },
        Spec = new CoreV1.ServiceSpecArgs
        {
            Ports = { new CoreV1.ServicePortArgs { Port = 80, TargetPort = 8080, Name = "http" } },
            Selector = apiLabels,
        },
    }, k8sOpts);

    var consoleLabels = new InputMap<string> { ["app"] = "pulumi-console" };
    new K8s.Apps.V1.Deployment("pulumi-selfhosted-pulumi-console", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns, Name = "pulumi-console-deployment" },
        Spec = new AppsV1.DeploymentSpecArgs
        {
            Selector = new MetaV1.LabelSelectorArgs { MatchLabels = consoleLabels },
            Replicas = config.GetInt32("consoleReplicas") ?? 2,
            Template = new CoreV1.PodTemplateSpecArgs
            {
                Metadata = new MetaV1.ObjectMetaArgs { Labels = consoleLabels },
                Spec = new CoreV1.PodSpecArgs
                {
                    Containers =
                    {
                        new CoreV1.ContainerArgs
                        {
                            Name = "pulumi-console",
                            Image = $"pulumi/console:{imageTag}",
                            Resources = new CoreV1.ResourceRequirementsArgs { Requests = { ["cpu"] = "1024m", ["memory"] = "512Mi" } },
                            Ports = { new CoreV1.ContainerPortArgs { ContainerPortValue = 3000, Name = "http" } },
                            Env =
                            {
                                Env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                                Env("PULUMI_HOMEPAGE_DOMAIN", consoleDomain),
                                Env("SAML_SSO_ENABLED", config.Get("samlSsoEnabled") ?? "false"),
                                Env("PULUMI_API", Output.Format($"https://{apiDomain}")),
                                Env("PULUMI_API_INTERNAL_ENDPOINT", Output.Format($"http://{apiService.Metadata.Apply(m => m.Name)}.{ns}:80")),
                                FromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
                                FromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"),
                            },
                        },
                    },
                },
            },
        },
    }, k8sOpts);

    var consoleService = new K8s.Core.V1.Service("pulumi-selfhosted-pulumi-console", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns, Name = "pulumi-console-service" },
        Spec = new CoreV1.ServiceSpecArgs
        {
            Ports = { new CoreV1.ServicePortArgs { Port = 80, TargetPort = 3000, Name = "http" } },
            Selector = consoleLabels,
        },
    }, k8sOpts);

    new K8s.ApiExtensions.CustomResource("letsencrypt", new IssuerArgs
    {
        ApiVersion = "cert-manager.io/v1",
        Kind = "ClusterIssuer",
        Metadata = new MetaV1.ObjectMetaArgs { Name = "letsencrypt" },
        Spec = Output.Tuple(InfraOut("subscriptionId"), ClusterOut("azureDnsZoneResourceGroup"), ClusterOut("azureDnsZone"), ClusterOut("managedClientId"))
            .Apply(t => (object)new Dictionary<string, object>
            {
                ["acme"] = new Dictionary<string, object>
                {
                    ["server"] = "https://acme-v02.api.letsencrypt.org/directory",
                    ["email"] = certManagerEmail,
                    ["privateKeySecretRef"] = new Dictionary<string, object> { ["name"] = "letsencrypt-account-key" },
                    ["solvers"] = new[]
                    {
                        new Dictionary<string, object>
                        {
                            ["dns01"] = new Dictionary<string, object>
                            {
                                ["azureDNS"] = new Dictionary<string, object>
                                {
                                    ["subscriptionID"] = t.Item1,
                                    ["resourceGroupName"] = t.Item2,
                                    ["hostedZoneName"] = t.Item3,
                                    ["environment"] = "AzurePublicCloud",
                                    ["managedIdentity"] = new Dictionary<string, object> { ["clientID"] = t.Item4 },
                                },
                            },
                        },
                    },
                },
            }),
    }, k8sOpts);

    const string tlsSecretName = "pulumi-selfhosted-tls";
    new K8s.ApiExtensions.CustomResource("pulumi-selfhosted-cert", new IssuerArgs
    {
        ApiVersion = "cert-manager.io/v1",
        Kind = "Certificate",
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns },
        Spec = Output.Tuple(apiDomain, consoleDomain).Apply(t => (object)new Dictionary<string, object>
        {
            ["secretName"] = tlsSecretName,
            ["dnsNames"] = new[] { t.Item1, t.Item2 },
            ["issuerRef"] = new Dictionary<string, object> { ["name"] = "letsencrypt", ["kind"] = "ClusterIssuer" },
        }),
    }, k8sOpts);

    var annotations = new InputMap<string> { ["nginx.ingress.kubernetes.io/proxy-body-size"] = "50m" };
    var ingressAllowList = config.Get("ingressAllowList");
    if (!string.IsNullOrEmpty(ingressAllowList))
    {
        annotations["nginx.ingress.kubernetes.io/whitelist-source-range"] = ingressAllowList;
    }

    NetV1.IngressRuleArgs Rule(Input<string> host, K8s.Core.V1.Service service) => new()
    {
        Host = host,
        Http = new NetV1.HTTPIngressRuleValueArgs
        {
            Paths =
            {
                new NetV1.HTTPIngressPathArgs
                {
                    Path = "/",
                    PathType = "Prefix",
                    Backend = new NetV1.IngressBackendArgs
                    {
                        Service = new NetV1.IngressServiceBackendArgs
                        {
                            Name = service.Metadata.Apply(m => m.Name),
                            Port = new NetV1.ServiceBackendPortArgs { Name = "http" },
                        },
                    },
                },
            },
        },
    };

    new K8s.Networking.V1.Ingress("pulumi-selfhosted-ingress", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns, Name = "pulumi-service-ingress", Annotations = annotations },
        Spec = new NetV1.IngressSpecArgs
        {
            IngressClassName = "nginx",
            Tls = { new NetV1.IngressTLSArgs { Hosts = { apiDomain, consoleDomain }, SecretName = tlsSecretName } },
            Rules = { Rule(apiDomain, apiService), Rule(consoleDomain, consoleService) },
        },
    }, k8sOpts);

    return new Dictionary<string, object?>
    {
        ["serviceUrl"] = Output.Format($"https://{apiDomain}"),
        ["consoleUrl"] = Output.Format($"https://{consoleDomain}"),
    };
});

class IssuerArgs : K8s.ApiExtensions.CustomResourceArgs
{
    [Input("spec")]
    public Input<object>? Spec { get; set; }
}
