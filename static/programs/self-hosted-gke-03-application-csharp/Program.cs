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
    var apiDomain = config.Require("apiDomain");
    var consoleDomain = config.Require("consoleDomain");

    var org = Deployment.Instance.OrganizationName;
    var stack = Deployment.Instance.StackName;
    var infra = new StackReference($"{org}/selfhosted-gke-01-infrastructure/{stack}");
    var cluster = new StackReference($"{org}/selfhosted-gke-02-kubernetes/{stack}");
    Output<string> InfraOut(string key) => infra.RequireOutput(key).Apply(v => (string)v);
    Input<string> SecretOr(string key) => config.GetSecret(key) ?? Output.Create("");

    var provider = new K8s.Provider("provider", new()
    {
        KubeConfig = cluster.RequireOutput("kubeconfig").Apply(v => (string)v),
        DeleteUnreachable = true,
    });
    var k8sOpts = new CustomResourceOptions { Provider = provider };

    var namespaceResource = new K8s.Core.V1.Namespace("pulumi-service", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Name = "pulumi-service" },
    }, k8sOpts);
    var ns = namespaceResource.Metadata.Apply(m => m.Name);

    K8s.Core.V1.Secret Secret(string name, InputMap<string> data, string? type = null) => new($"pulumi-selfhosted-{name}", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns },
        Type = type!,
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
        ["endpoint"] = Output.Format($"{InfraOut("dbHost")}:3306"),
        ["host"] = InfraOut("dbHost"),
        ["username"] = InfraOut("dbLogin"),
        ["password"] = InfraOut("dbPassword"),
    });
    var storageSecret = Secret("storage", new()
    {
        ["accessKeyId"] = InfraOut("storageAccessKeyId"),
        ["secretAccessKey"] = InfraOut("storageSecretAccessKey"),
    });
    var tlsSecret = Secret("tls", new()
    {
        ["tls.crt"] = config.RequireSecret("tlsCert"),
        ["tls.key"] = config.RequireSecret("tlsKey"),
    }, "kubernetes.io/tls");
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

    var localKey = new Random.RandomString("pulumi-local-key", new() { Length = 32, Special = false },
        new CustomResourceOptions { Protect = true });
    var localKeysSecret = new K8s.Core.V1.Secret("pulumi-selfhosted-local-keys", new()
    {
        Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns, Name = "pulumilocalkeys" },
        StringData = { ["pulumilocalkeys"] = localKey.Result },
    }, k8sOpts);

    Output<string> Bucket(string key) =>
        Output.Format($"s3://{InfraOut(key)}?endpoint=storage.googleapis.com:443&s3ForcePathStyle=true");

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
                                FromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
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
                            VolumeMounts = { new CoreV1.VolumeMountArgs { Name = "local-keys", MountPath = "/encryptionservice", ReadOnly = true } },
                            Env =
                            {
                                FromSecret("PULUMI_LICENSE_KEY", licenseSecret, "key"),
                                FromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
                                FromSecret("PULUMI_DATABASE_USER_NAME", dbSecret, "username"),
                                FromSecret("PULUMI_DATABASE_USER_PASSWORD", dbSecret, "password"),
                                FromSecret("SAML_CERTIFICATE_PUBLIC_KEY", samlSecret, "pubkey"),
                                FromSecret("SAML_CERTIFICATE_PRIVATE_KEY", samlSecret, "privatekey"),
                                FromSecret("OIDC_KEYS", oidcSecret, "v1"),
                                FromSecret("OIDC_KEYS_V2", oidcSecret, "v2"),
                                FromSecret("AWS_ACCESS_KEY_ID", storageSecret, "accessKeyId"),
                                FromSecret("AWS_SECRET_ACCESS_KEY", storageSecret, "secretAccessKey"),
                                FromSecret("SMTP_SERVER", smtpSecret, "server"),
                                FromSecret("SMTP_USERNAME", smtpSecret, "username"),
                                FromSecret("SMTP_PASSWORD", smtpSecret, "password"),
                                FromSecret("SMTP_GENERIC_SENDER", smtpSecret, "fromaddress"),
                                FromSecret("RECAPTCHA_SECRET_KEY", recaptchaSecret, "secretKey"),
                                Env("PULUMI_ENTERPRISE", "true"),
                                Env("PULUMI_API_DOMAIN", apiDomain),
                                Env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
                                Env("PULUMI_DATABASE_NAME", "pulumi"),
                                Env("PULUMI_LOCAL_KEYS", "/encryptionservice/pulumilocalkeys"),
                                Env("AWS_REGION", "us-east-1"),
                                Env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", Bucket("checkpointBucketName")),
                                Env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", Bucket("policyBucketName")),
                                Env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", Bucket("escBucketName")),
                                Env("PULUMI_ENGINE_EVENTS_SCHEMA_V2", config.Get("engineEventsSchemaV2") ?? "true"),
                                Env("PULUMI_ENGINE_EVENTS_LEGACY_WRITE", config.Get("engineEventsLegacyWrite") ?? "false"),
                            },
                        },
                    },
                    Volumes =
                    {
                        new CoreV1.VolumeArgs
                        {
                            Name = "local-keys",
                            Secret = new CoreV1.SecretVolumeSourceArgs { SecretName = localKeysSecret.Metadata.Apply(m => m.Name) },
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
                                Env("PULUMI_API", $"https://{apiDomain}"),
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
            Tls = { new NetV1.IngressTLSArgs { Hosts = { apiDomain, consoleDomain }, SecretName = tlsSecret.Metadata.Apply(m => m.Name) } },
            Rules = { Rule(apiDomain, apiService), Rule(consoleDomain, consoleService) },
        },
    }, k8sOpts);

    return new Dictionary<string, object?>
    {
        ["serviceUrl"] = $"https://{apiDomain}",
        ["consoleUrl"] = $"https://{consoleDomain}",
    };
});
