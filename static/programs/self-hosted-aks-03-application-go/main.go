package main

import (
	"encoding/json"
	"fmt"

	"github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes"
	"github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/apiextensions"
	appsv1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/apps/v1"
	corev1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/core/v1"
	metav1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/meta/v1"
	networkingv1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/networking/v1"
	"github.com/pulumi/pulumi-random/sdk/v4/go/random"
	"github.com/pulumi/pulumi-tls/sdk/v5/go/tls"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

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
			SecretKeyRef: &corev1.SecretKeySelectorArgs{Name: s.Metadata.Name(), Key: pulumi.String(key)},
		},
	}
}

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		imageTag := cfg.Require("imageTag")
		certManagerEmail := cfg.Require("certManagerEmail")

		infra, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-aks-01-infrastructure/%s", ctx.Organization(), ctx.Stack()), nil)
		if err != nil {
			return err
		}
		cluster, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-aks-02-kubernetes/%s", ctx.Organization(), ctx.Stack()), nil)
		if err != nil {
			return err
		}
		infraOut := func(key string) pulumi.StringOutput { return infra.GetStringOutput(pulumi.String(key)) }
		clusterOut := func(key string) pulumi.StringOutput { return cluster.GetStringOutput(pulumi.String(key)) }
		apiDomain := clusterOut("apiDomain")
		consoleDomain := clusterOut("consoleDomain")

		provider, err := kubernetes.NewProvider(ctx, "provider", &kubernetes.ProviderArgs{
			Kubeconfig:        clusterOut("kubeconfig"),
			DeleteUnreachable: pulumi.Bool(true),
		})
		if err != nil {
			return err
		}
		k8sOpts := pulumi.Provider(provider)

		namespace, err := corev1.NewNamespace(ctx, "pulumi-service", &corev1.NamespaceArgs{
			Metadata: &metav1.ObjectMetaArgs{Name: pulumi.String("pulumi-service")},
		}, k8sOpts)
		if err != nil {
			return err
		}
		ns := namespace.Metadata.Name().Elem()

		secret := func(name string, data pulumi.StringMap) (*corev1.Secret, error) {
			return corev1.NewSecret(ctx, "pulumi-selfhosted-"+name, &corev1.SecretArgs{
				Metadata:   &metav1.ObjectMetaArgs{Namespace: ns},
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
			"host":     infraOut("dbEndpoint"),
			"username": infraOut("dbLogin"),
			"password": infraOut("dbPassword"),
		})
		if err != nil {
			return err
		}
		azureSecret, err := secret("azure-credentials", pulumi.StringMap{
			"clientSecret": infraOut("adApplicationSecret"),
			"storageKey":   infraOut("storageKey"),
		})
		if err != nil {
			return err
		}
		smtpSecret, err := secret("smtp-secret", pulumi.StringMap{
			"server":      pulumi.String(cfg.Get("smtpServer")),
			"username":    pulumi.String(cfg.Get("smtpUsername")),
			"password":    secretOr("smtpPassword"),
			"fromaddress": pulumi.String(getOr(cfg, "smtpFromAddress", "message@pulumi.com")),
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
			Subject:             &tls.SelfSignedCertSubjectArgs{CommonName: apiDomain},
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

		blob := func(key string) pulumi.StringOutput { return pulumi.Sprintf("azblob://%s", infraOut(key)) }
		apiReplicas, err := cfg.TryInt("apiReplicas")
		if err != nil {
			apiReplicas = 2
		}
		consoleReplicas, err := cfg.TryInt("consoleReplicas")
		if err != nil {
			consoleReplicas = 2
		}

		apiLabels := pulumi.StringMap{"app": pulumi.String("pulumi-api")}
		if _, err := appsv1.NewDeployment(ctx, "pulumi-selfhosted-pulumi-api", &appsv1.DeploymentArgs{
			Metadata: &metav1.ObjectMetaArgs{Namespace: ns, Name: pulumi.String("pulumi-api-deployment")},
			Spec: &appsv1.DeploymentSpecArgs{
				Selector: &metav1.LabelSelectorArgs{MatchLabels: apiLabels},
				Replicas: pulumi.Int(apiReplicas),
				Template: &corev1.PodTemplateSpecArgs{
					Metadata: &metav1.ObjectMetaArgs{Labels: apiLabels},
					Spec: &corev1.PodSpecArgs{
						InitContainers: corev1.ContainerArray{&corev1.ContainerArgs{
							Name:  pulumi.String("pulumi-migration"),
							Image: pulumi.String("pulumi/migrations:" + imageTag),
							Resources: &corev1.ResourceRequirementsArgs{
								Requests: pulumi.StringMap{"cpu": pulumi.String("128m"), "memory": pulumi.String("128Mi")},
							},
							Env: corev1.EnvVarArray{
								fromSecret("PULUMI_DATABASE_ENDPOINT", dbSecret, "host"),
								fromSecret("MYSQL_ROOT_USERNAME", dbSecret, "username"),
								fromSecret("MYSQL_ROOT_PASSWORD", dbSecret, "password"),
								fromSecret("PULUMI_DATABASE_PING_ENDPOINT", dbSecret, "host"),
								env("RUN_MIGRATIONS_EXTERNALLY", pulumi.String("true")),
							},
						}},
						Containers: corev1.ContainerArray{&corev1.ContainerArgs{
							Name:  pulumi.String("pulumi-api"),
							Image: pulumi.String("pulumi/service:" + imageTag),
							Resources: &corev1.ResourceRequirementsArgs{
								Requests: pulumi.StringMap{"cpu": pulumi.String("2048m"), "memory": pulumi.String("1024Mi")},
							},
							Ports: corev1.ContainerPortArray{&corev1.ContainerPortArgs{ContainerPort: pulumi.Int(8080), Name: pulumi.String("http")}},
							Env: corev1.EnvVarArray{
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
								env("PULUMI_ENTERPRISE", pulumi.String("true")),
								env("PULUMI_API_DOMAIN", apiDomain),
								env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
								env("PULUMI_DATABASE_NAME", pulumi.String("pulumi")),
								env("AZURE_CLIENT_ID", infraOut("adApplicationId")),
								env("AZURE_TENANT_ID", infraOut("tenantId")),
								env("AZURE_SUBSCRIPTION_ID", infraOut("subscriptionId")),
								env("AZURE_STORAGE_ACCOUNT", infraOut("storageAccountName")),
								env("PULUMI_AZURE_KV_URI", infraOut("keyvaultUri")),
								env("PULUMI_AZURE_KV_KEY_NAME", infraOut("keyvaultKeyName")),
								env("PULUMI_AZURE_KV_KEY_VERSION", infraOut("keyvaultKeyVersion")),
								env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", blob("checkpointBlobName")),
								env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", blob("policyBlobName")),
								env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", blob("escBlobName")),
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
			Metadata: &metav1.ObjectMetaArgs{Namespace: ns, Name: pulumi.String("pulumi-api-service")},
			Spec: &corev1.ServiceSpecArgs{
				Ports:    corev1.ServicePortArray{&corev1.ServicePortArgs{Port: pulumi.Int(80), TargetPort: pulumi.Int(8080), Name: pulumi.String("http")}},
				Selector: apiLabels,
			},
		}, k8sOpts)
		if err != nil {
			return err
		}

		consoleLabels := pulumi.StringMap{"app": pulumi.String("pulumi-console")}
		if _, err := appsv1.NewDeployment(ctx, "pulumi-selfhosted-pulumi-console", &appsv1.DeploymentArgs{
			Metadata: &metav1.ObjectMetaArgs{Namespace: ns, Name: pulumi.String("pulumi-console-deployment")},
			Spec: &appsv1.DeploymentSpecArgs{
				Selector: &metav1.LabelSelectorArgs{MatchLabels: consoleLabels},
				Replicas: pulumi.Int(consoleReplicas),
				Template: &corev1.PodTemplateSpecArgs{
					Metadata: &metav1.ObjectMetaArgs{Labels: consoleLabels},
					Spec: &corev1.PodSpecArgs{
						Containers: corev1.ContainerArray{&corev1.ContainerArgs{
							Name:  pulumi.String("pulumi-console"),
							Image: pulumi.String("pulumi/console:" + imageTag),
							Resources: &corev1.ResourceRequirementsArgs{
								Requests: pulumi.StringMap{"cpu": pulumi.String("1024m"), "memory": pulumi.String("512Mi")},
							},
							Ports: corev1.ContainerPortArray{&corev1.ContainerPortArgs{ContainerPort: pulumi.Int(3000), Name: pulumi.String("http")}},
							Env: corev1.EnvVarArray{
								env("PULUMI_CONSOLE_DOMAIN", consoleDomain),
								env("PULUMI_HOMEPAGE_DOMAIN", consoleDomain),
								env("SAML_SSO_ENABLED", pulumi.String(getOr(cfg, "samlSsoEnabled", "false"))),
								env("PULUMI_API", pulumi.Sprintf("https://%s", apiDomain)),
								env("PULUMI_API_INTERNAL_ENDPOINT", pulumi.Sprintf("http://%s.%s:80", apiService.Metadata.Name().Elem(), ns)),
								fromSecret("RECAPTCHA_SITE_KEY", recaptchaSecret, "siteKey"),
								fromSecret("AG_GRID_LICENSE_KEY", agGridSecret, "key"),
							},
						}},
					},
				},
			},
		}, k8sOpts); err != nil {
			return err
		}

		consoleService, err := corev1.NewService(ctx, "pulumi-selfhosted-pulumi-console", &corev1.ServiceArgs{
			Metadata: &metav1.ObjectMetaArgs{Namespace: ns, Name: pulumi.String("pulumi-console-service")},
			Spec: &corev1.ServiceSpecArgs{
				Ports:    corev1.ServicePortArray{&corev1.ServicePortArgs{Port: pulumi.Int(80), TargetPort: pulumi.Int(3000), Name: pulumi.String("http")}},
				Selector: consoleLabels,
			},
		}, k8sOpts)
		if err != nil {
			return err
		}

		if _, err := apiextensions.NewCustomResource(ctx, "letsencrypt", &apiextensions.CustomResourceArgs{
			ApiVersion: pulumi.String("cert-manager.io/v1"),
			Kind:       pulumi.String("ClusterIssuer"),
			Metadata:   &metav1.ObjectMetaArgs{Name: pulumi.String("letsencrypt")},
			OtherFields: map[string]interface{}{
				"spec": pulumi.Map{
					"acme": pulumi.Map{
						"server":              pulumi.String("https://acme-v02.api.letsencrypt.org/directory"),
						"email":               pulumi.String(certManagerEmail),
						"privateKeySecretRef": pulumi.Map{"name": pulumi.String("letsencrypt-account-key")},
						"solvers": pulumi.Array{pulumi.Map{
							"dns01": pulumi.Map{
								"azureDNS": pulumi.Map{
									"subscriptionID":    infraOut("subscriptionId"),
									"resourceGroupName": clusterOut("azureDnsZoneResourceGroup"),
									"hostedZoneName":    clusterOut("azureDnsZone"),
									"environment":       pulumi.String("AzurePublicCloud"),
									"managedIdentity":   pulumi.Map{"clientID": clusterOut("managedClientId")},
								},
							},
						}},
					},
				},
			},
		}, k8sOpts); err != nil {
			return err
		}

		tlsSecretName := "pulumi-selfhosted-tls"
		if _, err := apiextensions.NewCustomResource(ctx, "pulumi-selfhosted-cert", &apiextensions.CustomResourceArgs{
			ApiVersion: pulumi.String("cert-manager.io/v1"),
			Kind:       pulumi.String("Certificate"),
			Metadata:   &metav1.ObjectMetaArgs{Namespace: ns},
			OtherFields: map[string]interface{}{
				"spec": pulumi.Map{
					"secretName": pulumi.String(tlsSecretName),
					"dnsNames":   pulumi.Array{apiDomain, consoleDomain},
					"issuerRef":  pulumi.Map{"name": pulumi.String("letsencrypt"), "kind": pulumi.String("ClusterIssuer")},
				},
			},
		}, k8sOpts); err != nil {
			return err
		}

		annotations := pulumi.StringMap{"nginx.ingress.kubernetes.io/proxy-body-size": pulumi.String("50m")}
		if allowList := cfg.Get("ingressAllowList"); allowList != "" {
			annotations["nginx.ingress.kubernetes.io/whitelist-source-range"] = pulumi.String(allowList)
		}
		rule := func(host pulumi.StringInput, service *corev1.Service) networkingv1.IngressRuleInput {
			return &networkingv1.IngressRuleArgs{
				Host: host,
				Http: &networkingv1.HTTPIngressRuleValueArgs{
					Paths: networkingv1.HTTPIngressPathArray{&networkingv1.HTTPIngressPathArgs{
						Path:     pulumi.String("/"),
						PathType: pulumi.String("Prefix"),
						Backend: &networkingv1.IngressBackendArgs{
							Service: &networkingv1.IngressServiceBackendArgs{
								Name: service.Metadata.Name().Elem(),
								Port: &networkingv1.ServiceBackendPortArgs{Name: pulumi.String("http")},
							},
						},
					}},
				},
			}
		}
		if _, err := networkingv1.NewIngress(ctx, "pulumi-selfhosted-ingress", &networkingv1.IngressArgs{
			Metadata: &metav1.ObjectMetaArgs{
				Namespace:   ns,
				Name:        pulumi.String("pulumi-service-ingress"),
				Annotations: annotations,
			},
			Spec: &networkingv1.IngressSpecArgs{
				IngressClassName: pulumi.String("nginx"),
				Tls: networkingv1.IngressTLSArray{&networkingv1.IngressTLSArgs{
					Hosts:      pulumi.StringArray{apiDomain, consoleDomain},
					SecretName: pulumi.String(tlsSecretName),
				}},
				Rules: networkingv1.IngressRuleArray{rule(apiDomain, apiService), rule(consoleDomain, consoleService)},
			},
		}, k8sOpts); err != nil {
			return err
		}

		ctx.Export("serviceUrl", pulumi.Sprintf("https://%s", apiDomain))
		ctx.Export("consoleUrl", pulumi.Sprintf("https://%s", consoleDomain))
		return nil
	})
}
