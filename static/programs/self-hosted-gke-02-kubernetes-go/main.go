package main

import (
	"github.com/pulumi/pulumi-gcp/sdk/v9/go/gcp/compute"
	"github.com/pulumi/pulumi-gcp/sdk/v9/go/gcp/container"
	"github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes"
	corev1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/core/v1"
	helmv3 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/helm/v3"
	metav1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/meta/v1"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

const kubeconfigTemplate = `apiVersion: v1
kind: Config
clusters:
- name: %[1]s
  cluster:
    certificate-authority-data: %[2]s
    server: https://%[3]s
contexts:
- name: %[1]s
  context:
    cluster: %[1]s
    user: %[1]s
current-context: %[1]s
users:
- name: %[1]s
  user:
    exec:
      apiVersion: client.authentication.k8s.io/v1beta1
      command: gke-gcloud-auth-plugin
      provideClusterInfo: true
`

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		releaseChannel := cfg.Get("releaseChannel")
		if releaseChannel == "" {
			releaseChannel = "REGULAR"
		}
		region := config.Require(ctx, "gcp:region")

		cluster, err := container.NewCluster(ctx, "pulumi-selfhosted", &container.ClusterArgs{
			Location:           pulumi.String(region),
			Network:            pulumi.String(cfg.Require("networkName")),
			Subnetwork:         pulumi.String(cfg.Require("subnetworkName")),
			EnableAutopilot:    pulumi.Bool(true),
			IpAllocationPolicy: &container.ClusterIpAllocationPolicyArgs{},
			ReleaseChannel: &container.ClusterReleaseChannelArgs{
				Channel: pulumi.String(releaseChannel),
			},
			DeletionProtection: pulumi.Bool(false),
		}, pulumi.Protect(true))
		if err != nil {
			return err
		}

		kubeconfig := pulumi.ToSecret(pulumi.Sprintf(kubeconfigTemplate,
			cluster.Name,
			cluster.MasterAuth.ClusterCaCertificate().Elem(),
			cluster.Endpoint)).(pulumi.StringOutput)

		ingressIP, err := compute.NewAddress(ctx, "ingress-ip", &compute.AddressArgs{
			Region:      pulumi.String(region),
			AddressType: pulumi.String("EXTERNAL"),
		})
		if err != nil {
			return err
		}

		provider, err := kubernetes.NewProvider(ctx, "provider", &kubernetes.ProviderArgs{
			Kubeconfig: kubeconfig,
		})
		if err != nil {
			return err
		}
		k8sOpts := pulumi.Provider(provider)

		ingressNamespace, err := corev1.NewNamespace(ctx, "ingress-nginx", &corev1.NamespaceArgs{
			Metadata: &metav1.ObjectMetaArgs{Name: pulumi.String("ingress-nginx")},
		}, k8sOpts)
		if err != nil {
			return err
		}

		if _, err := helmv3.NewRelease(ctx, "ingress-nginx", &helmv3.ReleaseArgs{
			Chart:          pulumi.String("ingress-nginx"),
			Version:        pulumi.String("4.11.3"),
			Namespace:      ingressNamespace.Metadata.Name(),
			RepositoryOpts: &helmv3.RepositoryOptsArgs{Repo: pulumi.String("https://kubernetes.github.io/ingress-nginx")},
			Values: pulumi.Map{
				"controller": pulumi.Map{
					"replicaCount": pulumi.Int(2),
					"service": pulumi.Map{
						"externalTrafficPolicy": pulumi.String("Local"),
						"loadBalancerIP":        ingressIP.Address,
					},
				},
			},
		}, k8sOpts); err != nil {
			return err
		}

		ctx.Export("kubeconfig", kubeconfig)
		ctx.Export("ingressAddress", ingressIP.Address)
		return nil
	})
}
