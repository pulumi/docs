package main

import (
	"fmt"

	"github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes"
	corev1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/core/v1"
	helmv3 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/helm/v3"
	metav1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/meta/v1"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

const openSearchVersion = "3.7.0"

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		baseName := cfg.Require("baseName")
		adminPassword := cfg.RequireSecret("opensearchPassword")

		org, stack := ctx.Organization(), ctx.Stack()
		iam, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-01-iam/%s", org, stack), nil)
		if err != nil {
			return err
		}
		cluster, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-05-ekscluster/%s", org, stack), nil)
		if err != nil {
			return err
		}
		serviceAccount := iam.GetStringOutput(pulumi.String("eksServiceRoleName"))

		provider, err := kubernetes.NewProvider(ctx, "k8s-provider", &kubernetes.ProviderArgs{
			Kubeconfig: cluster.GetStringOutput(pulumi.String("kubeconfig")),
		})
		if err != nil {
			return err
		}

		namespace, err := corev1.NewNamespace(ctx, baseName+"-opensearch-ns", &corev1.NamespaceArgs{
			Metadata: &metav1.ObjectMetaArgs{Name: pulumi.String("pulumi-service")},
		}, pulumi.Provider(provider))
		if err != nil {
			return err
		}

		values := func(extra pulumi.Map) pulumi.Map {
			m := pulumi.Map{
				"imageTag": pulumi.String(openSearchVersion),
				"image":    pulumi.Map{"tag": pulumi.String(openSearchVersion)},
				"extraEnvs": pulumi.Array{pulumi.Map{
					"name":  pulumi.String("OPENSEARCH_INITIAL_ADMIN_PASSWORD"),
					"value": adminPassword,
				}},
				"rbac": pulumi.Map{
					"serviceAccountName":           serviceAccount,
					"automountServiceAccountToken": pulumi.Bool(true),
				},
				"serviceAccountName": serviceAccount,
			}
			for k, v := range extra {
				m[k] = v
			}
			return m
		}
		repo := &helmv3.RepositoryOptsArgs{Repo: pulumi.String("https://opensearch-project.github.io/helm-charts/")}

		if _, err := helmv3.NewRelease(ctx, "opensearch", &helmv3.ReleaseArgs{
			Chart:          pulumi.String("opensearch"),
			Version:        pulumi.String(openSearchVersion),
			Namespace:      namespace.Metadata.Name(),
			RepositoryOpts: repo,
			Values: values(pulumi.Map{
				"roles":              pulumi.ToStringArray([]string{"master", "ingest", "data", "remote_cluster_client"}),
				"replicas":           pulumi.Int(3),
				"opensearchJavaOpts": pulumi.String("-Xmx1024M -Xms1024M"),
				"persistence":        pulumi.Map{"enabled": pulumi.Bool(false)},
				"resources": pulumi.Map{
					"requests": pulumi.StringMap{"memory": pulumi.String("2Gi"), "cpu": pulumi.String("1000m")},
					"limits":   pulumi.StringMap{"memory": pulumi.String("2Gi"), "cpu": pulumi.String("1000m")},
				},
				"sysctlInit": pulumi.Map{"enabled": pulumi.Bool(true)},
			}),
		}, pulumi.Provider(provider)); err != nil {
			return err
		}

		if _, err := helmv3.NewRelease(ctx, "opensearch-dashboards", &helmv3.ReleaseArgs{
			Chart:          pulumi.String("opensearch-dashboards"),
			Version:        pulumi.String(openSearchVersion),
			Namespace:      namespace.Metadata.Name(),
			RepositoryOpts: repo,
			Values: values(pulumi.Map{
				"replicas": pulumi.Int(1),
				"resources": pulumi.Map{
					"requests": pulumi.StringMap{"memory": pulumi.String("1Gi"), "cpu": pulumi.String("500m")},
					"limits":   pulumi.StringMap{"memory": pulumi.String("1Gi"), "cpu": pulumi.String("500m")},
				},
				"service": pulumi.Map{"type": pulumi.String("NodePort")},
			}),
		}, pulumi.Provider(provider)); err != nil {
			return err
		}

		ctx.Export("openSearchEndpoint", pulumi.String("https://opensearch-cluster-master:9200"))
		ctx.Export("openSearchUser", pulumi.String("admin"))
		ctx.Export("openSearchPassword", adminPassword)
		ctx.Export("openSearchNamespaceName", namespace.Metadata.Name())
		return nil
	})
}
