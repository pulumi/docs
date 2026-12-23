package main

import (
	"encoding/json"
	"errors"
	"fmt"

	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/acm"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/route53"
	"github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes"
	appsv1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/apps/v1"
	corev1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/core/v1"
	metav1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/meta/v1"
	networkingv1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/networking/v1"
	policyv1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/policy/v1"
	"github.com/pulumi/pulumi-random/sdk/v4/go/random"
	"github.com/pulumi/pulumi-tls/sdk/v5/go/tls"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

const namespace = "pulumi-service"

func getOr(cfg *config.Config, key, fallback string) string {
	if v := cfg.Get(key); v != "" {
		return v
	}
	return fallback
}

func env(name string, value pulumi.StringInput) corev1.EnvVarInput {
	return &corev1.EnvVarArgs{Name: pulumi.String(name), Value: value}
}

func fromSecret(name string, s *corev1.Secret, key string) corev1.EnvVarInput {
	return &corev1.EnvVarArgs{
		Name: pulumi.String(name),
		ValueFrom: &corev1.EnvVarSourceArgs{
			SecretKeyRef: &corev1.SecretKeySelectorArgs{
				Name: s.Metadata.Name(),
				Key:  pulumi.String(key),
			},
		},
	}
}

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		hostedZoneDomainName := cfg.Require("hostedZoneDomainName")
		imageTag := cfg.Require("imageTag")
		awsKMSKeyArn := cfg.Get("awsKMSKeyArn")
		encryptionKey := cfg.GetSecret("encryptionKey")
		if awsKMSKeyArn == "" && cfg.Get("encryptionKey") == "" {
			return errors.New("set either awsKMSKeyArn or encryptionKey")
		}

		domain := cfg.Require("hostedZoneDomainSubdomain") + "." + hostedZoneDomainName
		apiEndpoint := "api." + domain
		consoleEndpoint := "app." + domain

		refs := map[string]*pulumi.StackReference{}
		for _, project := range []string{
			"selfhosted-05-ekscluster", "selfhosted-10-cluster-services", "selfhosted-15-state-policies-mgmt",
			"selfhosted-20-database", "selfhosted-25-insights", "selfhosted-30-esc",
		} {
			ref, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/%s/%s", ctx.Organization(), project, ctx.Stack()), nil)
			if err != nil {
				return err
			}
			refs[project] = ref
		}
		out := func(project, key string) pulumi.StringOutput {
			return refs[project].GetStringOutput(pulumi.String(key))
		}
		dbConn := refs["selfhosted-20-database"].GetOutput(pulumi.String("dbConn")).ApplyT(func(v interface{}) map[string]interface{} {
			return v.(map[string]interface{})
		}).(pulumi.MapOutput)
		dbField := func(f func(map[string]interface{}) string) pulumi.StringOutput {
			return dbConn.ApplyT(func(db map[string]interface{}) string { return f(db) }).(pulumi.StringOutput)
		}

		provider, err := kubernetes.NewProvider(ctx, "provider", &kubernetes.ProviderArgs{
			Kubeconfig:        out("selfhosted-05-ekscluster", "kubeconfig"),
			DeleteUnreachable: pulumi.Bool(true),
		})
		if err != nil {
			return err
		}
		k8sOpts := pulumi.Provider(provider)

		secret := func(name string, data pulumi.StringMap) (*corev1.Secret, error) {
			return corev1.NewSecret(ctx, "pulumi-selfhosted-"+name, &corev1.SecretArgs{
				Metadata:   &metav1.ObjectMetaArgs{Namespace: pulumi.String(namespace)},
				StringData: data,
			}, k8sOpts)
		}
		secretOr := func(key string) pulumi.StringInput {
			if cfg.Get(key) == "" {
				return pulumi.String("")
			}
			return cfg.GetSecret(key)
		}

		licenseSecret, err := secret("license-key", pulumi.StringMap{"key": cfg.RequireSecret("licenseKey")})
		if err != nil {
			return err
		}
		agGridSecret, err := secret("ag-grid-license-key", pulumi.StringMap{"key": secretOr("agGridLicenseKey")})
		if err != nil {
			return err
		}
		dbSecret, err := secret("mysql-db-conn", pulumi.StringMap{
			"host":     dbField(func(db map[string]interface{}) string { return fmt.Sprint(db["host"]) }),
			"endpoint": dbField(func(db map[string]interface{}) string { return fmt.Sprintf("%v:%v", db["host"], db["port"]) }),
			"username": dbField(func(db map[string]interface{}) string { return fmt.Sprint(db["username"]) }),
			"password": pulumi.ToSecret(dbField(func(db map[string]interface{}) string { return fmt.Sprint(db["password"]) })).(pulumi.StringOutput),
		})
		if err != nil {
			return err
		}
		smtpSecret, err := secret("smtp-secret", pulumi.StringMap{
			"server":      pulumi.String(cfg.Get("smtpServer")),
			"username":    pulumi.String(cfg.Get("smtpUsername")),
			"password":    secretOr("smtpPassword"),
			"fromaddress": pulumi.String(cfg.Get("smtpGenericSender")),
		})
		if err != nil {
			return err
		}
		recaptchaSecret, err := secret("recaptcha-secret", pulumi.StringMap{
			"secretKey": secretOr("recaptchaSecretKey"),
			"siteKey":   pulumi.String(cfg.Get("recaptchaSiteKey")),
		})
		if err != nil {
			return err
		}
		openSearchSecret, err := secret("opensearch-secrets", pulumi.StringMap{
			"username": out("selfhosted-25-insights", "openSearchUser"),
			"password": out("selfhosted-25-insights", "openSearchPassword"),
			"endpoint": out("selfhosted-25-insights", "openSearchEndpoint"),
		})
		if err != nil {
			return err
		}
		githubSecret, err := secret("github-secrets", pulumi.StringMap{
			"oauthEndpoint": pulumi.String(cfg.Get("github_oauth_endpoint")),
			"oauthId":       pulumi.String(cfg.Get("github_oauth_id")),
			"oauthSecret":   secretOr("github_oauth_secret"),
		})
		if err != nil {
			return err
		}

		samlKey, err := tls.NewPrivateKey(ctx, "ssoPrivateKey", &tls.PrivateKeyArgs{
			Algorithm: pulumi.String("RSA"),
			RsaBits:   pulumi.Int(4096),
		})
		if err != nil {
			return err
		}
		samlCert, err := tls.NewSelfSignedCert(ctx, "ssoCert", &tls.SelfSignedCertArgs{
			AllowedUses:         pulumi.StringArray{pulumi.String("cert_signing")},
			PrivateKeyPem:       samlKey.PrivateKeyPem,
			Subject:             &tls.SelfSignedCertSubjectArgs{CommonName: pulumi.String(apiEndpoint)},
			ValidityPeriodHours: pulumi.Int(365 * 24),
		})
		if err != nil {
			return err
		}
		samlSecret, err := secret("saml-secrets", pulumi.StringMap{
			"pubkey":     samlCert.CertPem,
			"privatekey": samlKey.PrivateKeyPem,
		})
		if err != nil {
			return err
		}

		oidcKeySet := func(name string) (pulumi.StringOutput, error) {
			keyID, err := random.NewRandomId(ctx, name+"-key-id", &random.RandomIdArgs{
				ByteLength: pulumi.Int(32),
			}, pulumi.Protect(true))
			if err != nil {
				return pulumi.StringOutput{}, err
			}
			key, err := tls.NewPrivateKey(ctx, name+"-key-pair", &tls.PrivateKeyArgs{
				Algorithm: pulumi.String("RSA"),
				RsaBits:   pulumi.Int(4096),
			}, pulumi.Protect(true))
			if err != nil {
				return pulumi.StringOutput{}, err
			}
			keySet := pulumi.All(keyID.Hex, key.PrivateKeyPem).ApplyT(func(args []interface{}) (string, error) {
				b, err := json.Marshal([]map[string]string{{"kid": args[0].(string), "privateKeyPem": args[1].(string)}})
				return string(b), err
			}).(pulumi.StringOutput)
			return pulumi.ToSecret(keySet).(pulumi.StringOutput), nil
		}
		oidcV1, err := oidcKeySet("oidc-jwk-0")
		if err != nil {
			return err
		}
		oidcV2, err := oidcKeySet("oidc-v2-jwk-0")
		if err != nil {
			return err
		}
		oidcSecret, err := secret("oidc-keys", pulumi.StringMap{"v1": oidcV1, "v2": oidcV2})
		if err != nil {
			return err
		}

		encryptionEnv := env("PULUMI_KMS_KEY", pulumi.String(awsKMSKeyArn))
		volumes := corev1.VolumeArray{}
		volumeMounts := corev1.VolumeMountArray{}
		if awsKMSKeyArn == "" {
			if _, err := corev1.NewSecret(ctx, "pulumi-selfhosted-local-keys", &corev1.SecretArgs{
				Metadata:   &metav1.ObjectMetaArgs{Namespace: pulumi.String(namespace), Name: pulumi.String("pulumilocalkeys")},
				StringData: pulumi.StringMap{"pulumilocalkeys": encryptionKey},
			}, k8sOpts); err != nil {
				return err
			}
			encryptionEnv = env("PULUMI_LOCAL_KEYS", pulumi.String("/encryptionservice/pulumilocalkeys"))
			volumes = corev1.VolumeArray{&corev1.VolumeArgs{
				Name:   pulumi.String("encryptionservice"),
				Secret: &corev1.SecretVolumeSourceArgs{SecretName: pulumi.String("pulumilocalkeys")},
			}}
			volumeMounts = corev1.VolumeMountArray{&corev1.VolumeMountArgs{
				Name:      pulumi.String("encryptionservice"),
				MountPath: pulumi.String("/encryptionservice"),
				ReadOnly:  pulumi.Bool(true),
			}}
		}

		s3 := func(project, key string) pulumi.StringOutput {
			return pulumi.Sprintf("s3://%s", out(project, key))
		}
		apiReplicas, err := cfg.TryInt("apiReplicas")
		if err != nil {
			apiReplicas = 2
		}
		consoleReplicas, err := cfg.TryInt("consoleReplicas")
		if err != nil {
			consoleReplicas = 2
		}

		pulumiNodeSelector := pulumi.StringMap{"self-hosted-pulumi": pulumi.String("true")}
		pulumiTolerations := corev1.TolerationArray{&corev1.TolerationArgs{
			Key:      pulumi.String("self-hosted-pulumi"),
			Operator: pulumi.String("Equal"),
			Value:    pulumi.String("true"),
			Effect:   pulumi.String("NoSchedule"),
		}}

		apiLabels := pulumi.StringMap{"app": pulumi.String("pulumi-api")}
		if _, err := appsv1.NewDeployment(ctx, "pulumi-selfhosted-pulumi-api", &appsv1.DeploymentArgs{
			Metadata: &metav1.ObjectMetaArgs{Namespace: pulumi.String(namespace), Name: pulumi.String("pulumi-api-deployment")},
			Spec: &appsv1.DeploymentSpecArgs{
				Selector: &metav1.LabelSelectorArgs{MatchLabels: apiLabels},
				Replicas: pulumi.Int(apiReplicas),
				Template: &corev1.PodTemplateSpecArgs{
					Metadata: &metav1.ObjectMetaArgs{Labels: apiLabels},
					Spec: &corev1.PodSpecArgs{
						NodeSelector: pulumiNodeSelector,
						Tolerations:  pulumiTolerations,
						TopologySpreadConstraints: corev1.TopologySpreadConstraintArray{&corev1.TopologySpreadConstraintArgs{
							MaxSkew:           pulumi.Int(1),
							TopologyKey:       pulumi.String("kubernetes.io/hostname"),
							WhenUnsatisfiable: pulumi.String("ScheduleAnyway"),
							LabelSelector:     &metav1.LabelSelectorArgs{MatchLabels: apiLabels},
						}},
						InitContainers: corev1.ContainerArray{&corev1.ContainerArgs{
							Name:  pulumi.String("pulumi-migration"),
							Image: pulumi.String("pulumi/migrations:" + imageTag),
							Resources: &corev1.ResourceRequirementsArgs{
								Requests: pulumi.StringMap{"cpu": pulumi.String("128m"), "memory": pulumi.String("128Mi")},
							},
							Env: corev1.EnvVarArray{
								fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "endpoint"),
								fromSecret("MYSQL_ROOT_USERNAME", dbSecret, "username"),
								fromSecret("MYSQL_ROOT_PASSWORD", dbSecret, "password"),
								fromSecret("PULUMI_DATABASE_PING_ENDPOINT", dbSecret, "host"),
								env("RUN_MIGRATIONS_EXTERNALLY", pulumi.String("true")),
							},
						}},
						Volumes: volumes,
						Containers: corev1.ContainerArray{&corev1.ContainerArgs{
							Name:  pulumi.String("pulumi-api"),
							Image: pulumi.String("pulumi/service:" + imageTag),
							Resources: &corev1.ResourceRequirementsArgs{
								Requests: pulumi.StringMap{"cpu": pulumi.String("2048m"), "memory": pulumi.String("1024Mi")},
							},
							Ports:        corev1.ContainerPortArray{&corev1.ContainerPortArgs{ContainerPort: pulumi.Int(8080), Name: pulumi.String("http")}},
							VolumeMounts: volumeMounts,
							Env: corev1.EnvVarArray{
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
								env("PULUMI_ENTERPRISE", pulumi.String("true")),
								env("PULUMI_API_DOMAIN", pulumi.String(apiEndpoint)),
								env("PULUMI_CONSOLE_DOMAIN", pulumi.String(consoleEndpoint)),
								env("PULUMI_DATABASE_NAME", pulumi.String("pulumi")),
								env("AWS_REGION", pulumi.String(config.New(ctx, "aws").Require("region"))),
								env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", s3("selfhosted-15-state-policies-mgmt", "policyPacksS3BucketName")),
								env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", s3("selfhosted-15-state-policies-mgmt", "checkpointsS3BucketName")),
								env("PULUMI_ENGINE_EVENTS_BLOB_STORAGE_ENDPOINT", s3("selfhosted-15-state-policies-mgmt", "eventsS3BucketName")),
								env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", s3("selfhosted-30-esc", "escBucketName")),
								env("PULUMI_ENGINE_EVENTS_SCHEMA_V2", pulumi.String(getOr(cfg, "engineEventsSchemaV2", "true"))),
								env("PULUMI_ENGINE_EVENTS_LEGACY_WRITE", pulumi.String(getOr(cfg, "engineEventsLegacyWrite", "false"))),
							},
						}},
					},
				},
			},
		}, k8sOpts); err != nil {
			return err
		}

		apiService, err := corev1.NewService(ctx, "pulumi-selfhosted-pulumi-api", &corev1.ServiceArgs{
			Metadata: &metav1.ObjectMetaArgs{Namespace: pulumi.String(namespace), Name: pulumi.String("pulumi-api-service")},
			Spec: &corev1.ServiceSpecArgs{
				Ports:    corev1.ServicePortArray{&corev1.ServicePortArgs{Port: pulumi.Int(80), TargetPort: pulumi.Int(8080), Name: pulumi.String("api")}},
				Selector: apiLabels,
			},
		}, k8sOpts)
		if err != nil {
			return err
		}

		consoleLabels := pulumi.StringMap{"app": pulumi.String("pulumi-console")}
		if _, err := appsv1.NewDeployment(ctx, "pulumi-selfhosted-pulumi-console", &appsv1.DeploymentArgs{
			Metadata: &metav1.ObjectMetaArgs{Namespace: pulumi.String(namespace), Name: pulumi.String("pulumi-console-deployment")},
			Spec: &appsv1.DeploymentSpecArgs{
				Selector: &metav1.LabelSelectorArgs{MatchLabels: consoleLabels},
				Replicas: pulumi.Int(consoleReplicas),
				Template: &corev1.PodTemplateSpecArgs{
					Metadata: &metav1.ObjectMetaArgs{Labels: consoleLabels},
					Spec: &corev1.PodSpecArgs{
						NodeSelector: pulumiNodeSelector,
						Tolerations:  pulumiTolerations,
						TopologySpreadConstraints: corev1.TopologySpreadConstraintArray{&corev1.TopologySpreadConstraintArgs{
							MaxSkew:           pulumi.Int(1),
							TopologyKey:       pulumi.String("kubernetes.io/hostname"),
							WhenUnsatisfiable: pulumi.String("ScheduleAnyway"),
							LabelSelector:     &metav1.LabelSelectorArgs{MatchLabels: consoleLabels},
						}},
						Containers: corev1.ContainerArray{&corev1.ContainerArgs{
							Name:  pulumi.String("pulumi-console"),
							Image: pulumi.String("pulumi/console:" + imageTag),
							Resources: &corev1.ResourceRequirementsArgs{
								Requests: pulumi.StringMap{"cpu": pulumi.String("512m"), "memory": pulumi.String("512Mi")},
							},
							Ports: corev1.ContainerPortArray{&corev1.ContainerPortArgs{ContainerPort: pulumi.Int(3000), Name: pulumi.String("http")}},
							Env: corev1.EnvVarArray{
								env("PULUMI_CONSOLE_DOMAIN", pulumi.String(consoleEndpoint)),
								env("PULUMI_HOMEPAGE_DOMAIN", pulumi.String(consoleEndpoint)),
								env("SAML_SSO_ENABLED", pulumi.String(getOr(cfg, "samlSsoEnabled", "false"))),
								env("PULUMI_API", pulumi.String("https://"+apiEndpoint)),
								env("PULUMI_API_INTERNAL_ENDPOINT", pulumi.Sprintf("http://%s.%s:80", apiService.Metadata.Name().Elem(), namespace)),
								env("PULUMI_HIDE_EMAIL_LOGIN", pulumi.String(getOr(cfg, "consoleHideEmailLogin", "false"))),
								env("PULUMI_HIDE_EMAIL_SIGNUP", pulumi.String(getOr(cfg, "consoleHideEmailSignup", "false"))),
								fromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
								fromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"),
								fromSecret("GITHUB_OAUTH_ENDPOINT", githubSecret, "oauthEndpoint"),
								fromSecret("GITHUB_OAUTH_ID", githubSecret, "oauthId"),
								fromSecret("GITHUB_OAUTH_SECRET", githubSecret, "oauthSecret"),
							},
						}},
					},
				},
			},
		}, k8sOpts); err != nil {
			return err
		}

		consoleService, err := corev1.NewService(ctx, "pulumi-selfhosted-pulumi-console", &corev1.ServiceArgs{
			Metadata: &metav1.ObjectMetaArgs{Namespace: pulumi.String(namespace), Name: pulumi.String("pulumi-console-service")},
			Spec: &corev1.ServiceSpecArgs{
				Ports:    corev1.ServicePortArray{&corev1.ServicePortArgs{Port: pulumi.Int(80), TargetPort: pulumi.Int(3000), Name: pulumi.String("console")}},
				Selector: consoleLabels,
			},
		}, k8sOpts)
		if err != nil {
			return err
		}

		for name, labels := range map[string]pulumi.StringMap{"pulumi-api": apiLabels, "pulumi-console": consoleLabels} {
			if _, err := policyv1.NewPodDisruptionBudget(ctx, name, &policyv1.PodDisruptionBudgetArgs{
				Metadata: &metav1.ObjectMetaArgs{Namespace: pulumi.String(namespace), Labels: labels},
				Spec: &policyv1.PodDisruptionBudgetSpecArgs{
					MaxUnavailable: pulumi.Int(1),
					Selector:       &metav1.LabelSelectorArgs{MatchLabels: labels},
				},
			}, k8sOpts); err != nil {
				return err
			}
		}

		certificate, err := acm.NewCertificate(ctx, "cert", &acm.CertificateArgs{
			DomainName:              pulumi.String("*." + domain),
			SubjectAlternativeNames: pulumi.StringArray{pulumi.String(domain)},
			ValidationMethod:        pulumi.String("DNS"),
			KeyAlgorithm:            pulumi.String("EC_secp384r1"),
		})
		if err != nil {
			return err
		}
		zoneID := route53.LookupZoneOutput(ctx, route53.LookupZoneOutputArgs{
			Name:        pulumi.String(hostedZoneDomainName),
			PrivateZone: pulumi.Bool(false),
		}).ZoneId()
		validationOption := certificate.DomainValidationOptions.Index(pulumi.Int(0))
		validationRecord, err := route53.NewRecord(ctx, "certValidation", &route53.RecordArgs{
			Name:    validationOption.ResourceRecordName().Elem(),
			Records: pulumi.StringArray{validationOption.ResourceRecordValue().Elem()},
			Type:    validationOption.ResourceRecordType().Elem(),
			Ttl:     pulumi.Int(60),
			ZoneId:  zoneID,
		})
		if err != nil {
			return err
		}
		certificateValidation, err := acm.NewCertificateValidation(ctx, "cert", &acm.CertificateValidationArgs{
			CertificateArn:        certificate.Arn,
			ValidationRecordFqdns: pulumi.StringArray{validationRecord.Fqdn},
		})
		if err != nil {
			return err
		}

		ingress := func(name, host string, service *corev1.Service, portName, healthcheckPath string) (*networkingv1.Ingress, error) {
			annotations := pulumi.StringMap{
				"kubernetes.io/ingress.class":               pulumi.String("alb"),
				"alb.ingress.kubernetes.io/target-type":     pulumi.String("ip"),
				"alb.ingress.kubernetes.io/scheme":          pulumi.String("internet-facing"),
				"alb.ingress.kubernetes.io/certificate-arn": certificateValidation.CertificateArn,
				"alb.ingress.kubernetes.io/listen-ports":    pulumi.String(`[{"HTTP": 80}, {"HTTPS": 443}]`),
				"alb.ingress.kubernetes.io/ssl-policy":      pulumi.String("ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09"),
				"alb.ingress.kubernetes.io/security-groups": out("selfhosted-10-cluster-services", "albSecurityGroupId"),
			}
			if healthcheckPath != "" {
				annotations["alb.ingress.kubernetes.io/healthcheck-path"] = pulumi.String(healthcheckPath)
			}
			return networkingv1.NewIngress(ctx, name, &networkingv1.IngressArgs{
				Metadata: &metav1.ObjectMetaArgs{
					Namespace:   pulumi.String(namespace),
					Labels:      pulumi.StringMap{"app": pulumi.String("pulumi")},
					Annotations: annotations,
				},
				Spec: &networkingv1.IngressSpecArgs{
					Rules: networkingv1.IngressRuleArray{&networkingv1.IngressRuleArgs{
						Host: pulumi.String(host),
						Http: &networkingv1.HTTPIngressRuleValueArgs{
							Paths: networkingv1.HTTPIngressPathArray{&networkingv1.HTTPIngressPathArgs{
								Path:     pulumi.String("/"),
								PathType: pulumi.String("Prefix"),
								Backend: &networkingv1.IngressBackendArgs{
									Service: &networkingv1.IngressServiceBackendArgs{
										Name: service.Metadata.Name().Elem(),
										Port: &networkingv1.ServiceBackendPortArgs{Name: pulumi.String(portName)},
									},
								},
							}},
						},
					}},
				},
			}, k8sOpts)
		}

		apiIngress, err := ingress("pulumi-api", apiEndpoint, apiService, "api", "/api/status")
		if err != nil {
			return err
		}
		consoleIngress, err := ingress("pulumi-console", consoleEndpoint, consoleService, "console", "")
		if err != nil {
			return err
		}

		for name, record := range map[string]struct {
			host string
			ing  *networkingv1.Ingress
		}{
			"serviceEndDnsRecord": {apiEndpoint, apiIngress},
			"consoleEndDnsRecord": {consoleEndpoint, consoleIngress},
		} {
			hostname := record.ing.Status.LoadBalancer().Ingress().Index(pulumi.Int(0)).Hostname().Elem()
			if _, err := route53.NewRecord(ctx, name, &route53.RecordArgs{
				ZoneId:  zoneID,
				Name:    pulumi.String(record.host),
				Type:    pulumi.String("CNAME"),
				Ttl:     pulumi.Int(300),
				Records: pulumi.StringArray{hostname},
			}); err != nil {
				return err
			}
		}

		ctx.Export("serviceUrl", pulumi.String("https://"+apiEndpoint))
		ctx.Export("consoleUrl", pulumi.String("https://"+consoleEndpoint))
		return nil
	})
}
