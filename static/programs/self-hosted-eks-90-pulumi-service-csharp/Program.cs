using System;
using System.Collections.Generic;
using System.Collections.Immutable;
using System.Text.Json;
using Pulumi;
using Aws = Pulumi.Aws;
using K8s = Pulumi.Kubernetes;
using Random = Pulumi.Random;
using Tls = Pulumi.Tls;
using CoreV1 = Pulumi.Kubernetes.Types.Inputs.Core.V1;
using MetaV1 = Pulumi.Kubernetes.Types.Inputs.Meta.V1;
using AppsV1 = Pulumi.Kubernetes.Types.Inputs.Apps.V1;
using NetV1 = Pulumi.Kubernetes.Types.Inputs.Networking.V1;
using PolicyV1 = Pulumi.Kubernetes.Types.Inputs.Policy.V1;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var hostedZoneDomainName = config.Require("hostedZoneDomainName");
    var imageTag = config.Require("imageTag");
    var awsKMSKeyArn = config.Get("awsKMSKeyArn");
    var encryptionKey = config.GetSecret("encryptionKey");
    if (string.IsNullOrEmpty(awsKMSKeyArn) && encryptionKey == null)
    {
        throw new Exception("Set either awsKMSKeyArn or encryptionKey.");
    }

    const string ns = "pulumi-service";
    var domain = $"{config.Require("hostedZoneDomainSubdomain")}.{hostedZoneDomainName}";
    var apiEndpoint = $"api.{domain}";
    var consoleEndpoint = $"app.{domain}";

    StackReference Ref(string project) =>
        new($"{Deployment.Instance.OrganizationName}/{project}/{Deployment.Instance.StackName}");
    var cluster = Ref("selfhosted-05-ekscluster");
    var clusterSvcs = Ref("selfhosted-10-cluster-services");
    var storage = Ref("selfhosted-15-state-policies-mgmt");
    var database = Ref("selfhosted-20-database");
    var insights = Ref("selfhosted-25-insights");
    var esc = Ref("selfhosted-30-esc");

    Output<string> Str(StackReference r, string key) => r.RequireOutput(key).Apply(v => (string)v);
    var dbConn = database.RequireOutput("dbConn").Apply(v => (ImmutableDictionary<string, object>)v);
    Output<string> Db(Func<ImmutableDictionary<string, object>, string> f) => dbConn.Apply(f);
    Input<string> SecretOr(string key) => config.GetSecret(key) ?? Output.Create("");

    var provider = new K8s.Provider("provider", new()
    {
        KubeConfig = Str(cluster, "kubeconfig"),
        DeleteUnreachable = true,
    });
    var k8sOpts = new CustomResourceOptions { Provider = provider };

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
        ["host"] = Db(db => (string)db["host"]),
        ["endpoint"] = Db(db => $"{db["host"]}:{db["port"]}"),
        ["username"] = Db(db => (string)db["username"]),
        ["password"] = Output.CreateSecret(Db(db => (string)db["password"])),
    });
    var smtpSecret = Secret("smtp-secret", new()
    {
        ["server"] = config.Get("smtpServer") ?? "",
        ["username"] = config.Get("smtpUsername") ?? "",
        ["password"] = SecretOr("smtpPassword"),
        ["fromaddress"] = config.Get("smtpGenericSender") ?? "",
    });
    var recaptchaSecret = Secret("recaptcha-secret", new()
    {
        ["secretKey"] = SecretOr("recaptchaSecretKey"),
        ["siteKey"] = config.Get("recaptchaSiteKey") ?? "",
    });
    var openSearchSecret = Secret("opensearch-secrets", new()
    {
        ["username"] = Str(insights, "openSearchUser"),
        ["password"] = Str(insights, "openSearchPassword"),
        ["endpoint"] = Str(insights, "openSearchEndpoint"),
    });
    var githubSecret = Secret("github-secrets", new()
    {
        ["oauthEndpoint"] = config.Get("github_oauth_endpoint") ?? "",
        ["oauthId"] = config.Get("github_oauth_id") ?? "",
        ["oauthSecret"] = SecretOr("github_oauth_secret"),
    });

    var samlKey = new Tls.PrivateKey("ssoPrivateKey", new() { Algorithm = "RSA", RsaBits = 4096 });
    var samlCert = new Tls.SelfSignedCert("ssoCert", new()
    {
        AllowedUses = { "cert_signing" },
        PrivateKeyPem = samlKey.PrivateKeyPem,
        Subject = new Tls.Inputs.SelfSignedCertSubjectArgs { CommonName = apiEndpoint },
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

    var encryptionEnv = Env("PULUMI_KMS_KEY", awsKMSKeyArn ?? "");
    var volumes = new InputList<CoreV1.VolumeArgs>();
    var volumeMounts = new InputList<CoreV1.VolumeMountArgs>();
    if (string.IsNullOrEmpty(awsKMSKeyArn))
    {
        new K8s.Core.V1.Secret("pulumi-selfhosted-local-keys", new()
        {
            Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns, Name = "pulumilocalkeys" },
            StringData = { ["pulumilocalkeys"] = encryptionKey! },
        }, k8sOpts);
        encryptionEnv = Env("PULUMI_LOCAL_KEYS", "/encryptionservice/pulumilocalkeys");
        volumes.Add(new CoreV1.VolumeArgs
        {
            Name = "encryptionservice",
            Secret = new CoreV1.SecretVolumeSourceArgs { SecretName = "pulumilocalkeys" },
        });
        volumeMounts.Add(new CoreV1.VolumeMountArgs
        {
            Name = "encryptionservice",
            MountPath = "/encryptionservice",
            ReadOnly = true,
        });
    }

    Output<string> S3(StackReference r, string key) => Output.Format($"s3://{Str(r, key)}");

    var pulumiNodeSelector = new InputMap<string> { ["self-hosted-pulumi"] = "true" };
    var pulumiTolerations = new InputList<CoreV1.TolerationArgs>
    {
        new CoreV1.TolerationArgs { Key = "self-hosted-pulumi", Operator = "Equal", Value = "true", Effect = "NoSchedule" },
    };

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
                    NodeSelector = pulumiNodeSelector,
                    Tolerations = pulumiTolerations,
                    TopologySpreadConstraints =
                    {
                        new CoreV1.TopologySpreadConstraintArgs
                        {
                            MaxSkew = 1,
                            TopologyKey = "kubernetes.io/hostname",
                            WhenUnsatisfiable = "ScheduleAnyway",
                            LabelSelector = new MetaV1.LabelSelectorArgs { MatchLabels = apiLabels },
                        },
                    },
                    InitContainers =
                    {
                        new CoreV1.ContainerArgs
                        {
                            Name = "pulumi-migration",
                            Image = $"pulumi/migrations:{imageTag}",
                            Resources = new CoreV1.ResourceRequirementsArgs
                            {
                                Requests = { ["cpu"] = "128m", ["memory"] = "128Mi" },
                            },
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
                    Volumes = volumes,
                    Containers =
                    {
                        new CoreV1.ContainerArgs
                        {
                            Name = "pulumi-api",
                            Image = $"pulumi/service:{imageTag}",
                            Resources = new CoreV1.ResourceRequirementsArgs
                            {
                                Requests = { ["cpu"] = "2048m", ["memory"] = "1024Mi" },
                            },
                            Ports = { new CoreV1.ContainerPortArgs { ContainerPortValue = 8080, Name = "http" } },
                            VolumeMounts = volumeMounts,
                            Env =
                            {
                                encryptionEnv,
                                FromSecret("PULUMI_LICENSE_KEY", licenseSecret, "key"),
                                FromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
                                FromSecret("PULUMI_DATABASE_USER_NAME", dbSecret, "username"),
                                FromSecret("PULUMI_DATABASE_USER_PASSWORD", dbSecret, "password"),
                                FromSecret("SAML_CERTIFICATE_PUBLIC_KEY", samlSecret, "pubkey"),
                                FromSecret("SAML_CERTIFICATE_PRIVATE_KEY", samlSecret, "privatekey"),
                                FromSecret("OIDC_KEYS", oidcSecret, "v1"),
                                FromSecret("OIDC_KEYS_V2", oidcSecret, "v2"),
                                FromSecret("SMTP_SERVER", smtpSecret, "server"),
                                FromSecret("SMTP_USERNAME", smtpSecret, "username"),
                                FromSecret("SMTP_PASSWORD", smtpSecret, "password"),
                                FromSecret("SMTP_GENERIC_SENDER", smtpSecret, "fromaddress"),
                                FromSecret("RECAPTCHA_SECRET_KEY", recaptchaSecret, "secretKey"),
                                FromSecret("PULUMI_SEARCH_PASSWORD", openSearchSecret, "password"),
                                FromSecret("PULUMI_SEARCH_USER", openSearchSecret, "username"),
                                FromSecret("PULUMI_SEARCH_DOMAIN", openSearchSecret, "endpoint"),
                                Env("PULUMI_ENTERPRISE", "true"),
                                Env("PULUMI_API_DOMAIN", apiEndpoint),
                                Env("PULUMI_CONSOLE_DOMAIN", consoleEndpoint),
                                Env("PULUMI_DATABASE_NAME", "pulumi"),
                                Env("AWS_REGION", new Config("aws").Require("region")),
                                Env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", S3(storage, "policyPacksS3BucketName")),
                                Env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", S3(storage, "checkpointsS3BucketName")),
                                Env("PULUMI_ENGINE_EVENTS_BLOB_STORAGE_ENDPOINT", S3(storage, "eventsS3BucketName")),
                                Env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", S3(esc, "escBucketName")),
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
            Ports = { new CoreV1.ServicePortArgs { Port = 80, TargetPort = 8080, Name = "api" } },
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
                    NodeSelector = pulumiNodeSelector,
                    Tolerations = pulumiTolerations,
                    TopologySpreadConstraints =
                    {
                        new CoreV1.TopologySpreadConstraintArgs
                        {
                            MaxSkew = 1,
                            TopologyKey = "kubernetes.io/hostname",
                            WhenUnsatisfiable = "ScheduleAnyway",
                            LabelSelector = new MetaV1.LabelSelectorArgs { MatchLabels = consoleLabels },
                        },
                    },
                    Containers =
                    {
                        new CoreV1.ContainerArgs
                        {
                            Name = "pulumi-console",
                            Image = $"pulumi/console:{imageTag}",
                            Resources = new CoreV1.ResourceRequirementsArgs
                            {
                                Requests = { ["cpu"] = "512m", ["memory"] = "512Mi" },
                            },
                            Ports = { new CoreV1.ContainerPortArgs { ContainerPortValue = 3000, Name = "http" } },
                            Env =
                            {
                                Env("PULUMI_CONSOLE_DOMAIN", consoleEndpoint),
                                Env("PULUMI_HOMEPAGE_DOMAIN", consoleEndpoint),
                                Env("SAML_SSO_ENABLED", config.Get("samlSsoEnabled") ?? "false"),
                                Env("PULUMI_API", $"https://{apiEndpoint}"),
                                Env("PULUMI_API_INTERNAL_ENDPOINT", apiService.Metadata.Apply(m => $"http://{m.Name}.{ns}:80")),
                                Env("PULUMI_HIDE_EMAIL_LOGIN", config.Get("consoleHideEmailLogin") ?? "false"),
                                Env("PULUMI_HIDE_EMAIL_SIGNUP", config.Get("consoleHideEmailSignup") ?? "false"),
                                FromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
                                FromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"),
                                FromSecret("GITHUB_OAUTH_ENDPOINT", githubSecret, "oauthEndpoint"),
                                FromSecret("GITHUB_OAUTH_ID", githubSecret, "oauthId"),
                                FromSecret("GITHUB_OAUTH_SECRET", githubSecret, "oauthSecret"),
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
            Ports = { new CoreV1.ServicePortArgs { Port = 80, TargetPort = 3000, Name = "console" } },
            Selector = consoleLabels,
        },
    }, k8sOpts);

    foreach (var (name, labels) in new[] { ("pulumi-api", apiLabels), ("pulumi-console", consoleLabels) })
    {
        new K8s.Policy.V1.PodDisruptionBudget(name, new()
        {
            Metadata = new MetaV1.ObjectMetaArgs { Namespace = ns, Labels = labels },
            Spec = new PolicyV1.PodDisruptionBudgetSpecArgs
            {
                MaxUnavailable = 1,
                Selector = new MetaV1.LabelSelectorArgs { MatchLabels = labels },
            },
        }, k8sOpts);
    }

    var certificate = new Aws.Acm.Certificate("cert", new()
    {
        DomainName = $"*.{domain}",
        SubjectAlternativeNames = { domain },
        ValidationMethod = "DNS",
        KeyAlgorithm = "EC_secp384r1",
    });
    var zoneId = Aws.Route53.GetZone.Invoke(new() { Name = hostedZoneDomainName, PrivateZone = false })
        .Apply(z => z.ZoneId);
    var validationOption = certificate.DomainValidationOptions.Apply(o => o[0]);
    var validationRecord = new Aws.Route53.Record("certValidation", new()
    {
        Name = validationOption.Apply(o => o.ResourceRecordName!),
        Records = { validationOption.Apply(o => o.ResourceRecordValue!) },
        Type = validationOption.Apply(o => o.ResourceRecordType!),
        Ttl = 60,
        ZoneId = zoneId,
    });
    var certificateValidation = new Aws.Acm.CertificateValidation("cert", new()
    {
        CertificateArn = certificate.Arn,
        ValidationRecordFqdns = { validationRecord.Fqdn },
    });

    K8s.Networking.V1.Ingress Ingress(string name, string host, K8s.Core.V1.Service service, string portName, string? healthcheckPath = null)
    {
        var annotations = new InputMap<string>
        {
            ["kubernetes.io/ingress.class"] = "alb",
            ["alb.ingress.kubernetes.io/target-type"] = "ip",
            ["alb.ingress.kubernetes.io/scheme"] = "internet-facing",
            ["alb.ingress.kubernetes.io/certificate-arn"] = certificateValidation.CertificateArn,
            ["alb.ingress.kubernetes.io/listen-ports"] = "[{\"HTTP\": 80}, {\"HTTPS\": 443}]",
            ["alb.ingress.kubernetes.io/ssl-policy"] = "ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09",
            ["alb.ingress.kubernetes.io/security-groups"] = Str(clusterSvcs, "albSecurityGroupId"),
        };
        if (healthcheckPath != null)
        {
            annotations["alb.ingress.kubernetes.io/healthcheck-path"] = healthcheckPath;
        }
        return new K8s.Networking.V1.Ingress(name, new()
        {
            Metadata = new MetaV1.ObjectMetaArgs
            {
                Namespace = ns,
                Labels = { ["app"] = "pulumi" },
                Annotations = annotations,
            },
            Spec = new NetV1.IngressSpecArgs
            {
                Rules =
                {
                    new NetV1.IngressRuleArgs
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
                                            Port = new NetV1.ServiceBackendPortArgs { Name = portName },
                                        },
                                    },
                                },
                            },
                        },
                    },
                },
            },
        }, k8sOpts);
    }

    var apiIngress = Ingress("pulumi-api", apiEndpoint, apiService, "api", "/api/status");
    var consoleIngress = Ingress("pulumi-console", consoleEndpoint, consoleService, "console");

    foreach (var (name, host, ing) in new[]
    {
        ("serviceEndDnsRecord", apiEndpoint, apiIngress),
        ("consoleEndDnsRecord", consoleEndpoint, consoleIngress),
    })
    {
        new Aws.Route53.Record(name, new()
        {
            ZoneId = zoneId,
            Name = host,
            Type = "CNAME",
            Ttl = 300,
            Records = { ing.Status.Apply(s => s.LoadBalancer.Ingress[0].Hostname) },
        });
    }

    return new Dictionary<string, object?>
    {
        ["serviceUrl"] = $"https://{apiEndpoint}",
        ["consoleUrl"] = $"https://{consoleEndpoint}",
    };
});
