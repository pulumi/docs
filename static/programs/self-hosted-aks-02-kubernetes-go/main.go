package main

import (
	"encoding/base64"
	"fmt"

	"github.com/pulumi/pulumi-azure-native-sdk/authorization/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/containerservice/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/dns/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/managedidentity/v3"
	"github.com/pulumi/pulumi-azure-native-sdk/network/v3"
	"github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes"
	corev1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/core/v1"
	helmv3 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/helm/v3"
	metav1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/meta/v1"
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

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		baseName := cfg.Require("baseName")
		dnsZoneName := cfg.Require("azureDnsZoneName")
		dnsZoneResourceGroup := cfg.Require("azureDnsZoneResourceGroupName")
		kubernetesVersion := getOr(cfg, "kubernetesVersion", "1.32")
		nodeVMSize := getOr(cfg, "nodeVmSize", "Standard_DS3_v2")
		subdomain := getOr(cfg, "subdomain", "pulumi")
		nodeCount, err := cfg.TryInt("nodeCount")
		if err != nil {
			nodeCount = 2
		}

		infra, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-aks-01-infrastructure/%s", ctx.Organization(), ctx.Stack()), nil)
		if err != nil {
			return err
		}
		out := func(key string) pulumi.StringOutput {
			return infra.GetStringOutput(pulumi.String(key))
		}
		resourceGroupName := out("resourceGroupName")
		tags := pulumi.StringMap{"project": pulumi.String(ctx.Project()), "stack": pulumi.String(ctx.Stack())}

		sshKey, err := tls.NewPrivateKey(ctx, baseName+"-ssh-key", &tls.PrivateKeyArgs{
			Algorithm: pulumi.String("RSA"),
			RsaBits:   pulumi.Int(4096),
		})
		if err != nil {
			return err
		}

		cluster, err := containerservice.NewManagedCluster(ctx, baseName+"-aks", &containerservice.ManagedClusterArgs{
			ResourceGroupName: resourceGroupName,
			DnsPrefix:         pulumi.String(baseName),
			KubernetesVersion: pulumi.String(kubernetesVersion),
			NodeResourceGroup: pulumi.String(baseName + "-aks-nodes-rg"),
			EnableRBAC:        pulumi.Bool(true),
			ServicePrincipalProfile: &containerservice.ManagedClusterServicePrincipalProfileArgs{
				ClientId: out("adApplicationId"),
				Secret:   out("adApplicationSecret"),
			},
			AadProfile: &containerservice.ManagedClusterAADProfileArgs{
				Managed:             pulumi.Bool(true),
				AdminGroupObjectIDs: pulumi.StringArray{out("adGroupId")},
			},
			AgentPoolProfiles: containerservice.ManagedClusterAgentPoolProfileArray{&containerservice.ManagedClusterAgentPoolProfileArgs{
				Name:         pulumi.String("agentpool"),
				Mode:         pulumi.String("System"),
				Count:        pulumi.Int(nodeCount),
				VmSize:       pulumi.String(nodeVMSize),
				OsType:       pulumi.String("Linux"),
				OsDiskSizeGB: pulumi.Int(30),
				Type:         pulumi.String("VirtualMachineScaleSets"),
				VnetSubnetID: out("aksSubnet"),
			}},
			LinuxProfile: &containerservice.ContainerServiceLinuxProfileArgs{
				AdminUsername: pulumi.String("adminpulumi"),
				Ssh: &containerservice.ContainerServiceSshConfigurationArgs{
					PublicKeys: containerservice.ContainerServiceSshPublicKeyArray{
						&containerservice.ContainerServiceSshPublicKeyArgs{KeyData: sshKey.PublicKeyOpenssh},
					},
				},
			},
			NetworkProfile:    &containerservice.ContainerServiceNetworkProfileArgs{NetworkPlugin: pulumi.String("azure")},
			OidcIssuerProfile: &containerservice.ManagedClusterOIDCIssuerProfileArgs{Enabled: pulumi.Bool(true)},
			SecurityProfile: &containerservice.ManagedClusterSecurityProfileArgs{
				WorkloadIdentity: &containerservice.ManagedClusterSecurityProfileWorkloadIdentityArgs{Enabled: pulumi.Bool(true)},
			},
			Tags: tags,
		}, pulumi.Protect(true))
		if err != nil {
			return err
		}

		credentials := containerservice.ListManagedClusterAdminCredentialsOutput(ctx, containerservice.ListManagedClusterAdminCredentialsOutputArgs{
			ResourceGroupName: resourceGroupName,
			ResourceName:      cluster.Name,
		})
		kubeconfig := pulumi.ToSecret(credentials.Kubeconfigs().Index(pulumi.Int(0)).Value().ApplyT(func(v string) (string, error) {
			b, err := base64.StdEncoding.DecodeString(v)
			return string(b), err
		})).(pulumi.StringOutput)

		publicIP, err := network.NewPublicIPAddress(ctx, baseName+"-ingress-ip", &network.PublicIPAddressArgs{
			ResourceGroupName:        cluster.NodeResourceGroup.Elem(),
			PublicIPAllocationMethod: pulumi.String("Static"),
			Sku:                      &network.PublicIPAddressSkuArgs{Name: pulumi.String("Standard")},
			Tags:                     tags,
		})
		if err != nil {
			return err
		}
		ipAddress := publicIP.IpAddress.Elem()

		provider, err := kubernetes.NewProvider(ctx, "provider", &kubernetes.ProviderArgs{
			Kubeconfig:        kubeconfig,
			DeleteUnreachable: pulumi.Bool(true),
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
			Version:        pulumi.String("4.6.1"),
			RepositoryOpts: &helmv3.RepositoryOptsArgs{Repo: pulumi.String("https://kubernetes.github.io/ingress-nginx")},
			Namespace:      ingressNamespace.Metadata.Name(),
			Values: pulumi.Map{
				"controller": pulumi.Map{
					"replicaCount": pulumi.Int(2),
					"nodeSelector": pulumi.Map{"kubernetes.io/os": pulumi.String("linux")},
					"service": pulumi.Map{
						"externalTrafficPolicy": pulumi.String("Local"),
						"loadBalancerIP":        ipAddress,
					},
				},
			},
		}, k8sOpts); err != nil {
			return err
		}

		certManagerNamespace, err := corev1.NewNamespace(ctx, "cert-manager", &corev1.NamespaceArgs{
			Metadata: &metav1.ObjectMetaArgs{Name: pulumi.String("cert-manager")},
		}, k8sOpts)
		if err != nil {
			return err
		}
		workloadIdentityLabel := pulumi.Map{"azure.workload.identity/use": pulumi.String("true")}
		if _, err := helmv3.NewRelease(ctx, "cert-manager", &helmv3.ReleaseArgs{
			Name:           pulumi.String("cert-manager"),
			Chart:          pulumi.String("cert-manager"),
			Version:        pulumi.String("1.12.1"),
			RepositoryOpts: &helmv3.RepositoryOptsArgs{Repo: pulumi.String("https://charts.jetstack.io")},
			Namespace:      certManagerNamespace.Metadata.Name(),
			Values: pulumi.Map{
				"installCRDs":    pulumi.Bool(true),
				"podLabels":      workloadIdentityLabel,
				"serviceAccount": pulumi.Map{"labels": workloadIdentityLabel},
			},
		}, k8sOpts); err != nil {
			return err
		}

		dnsZone := dns.LookupZoneOutput(ctx, dns.LookupZoneOutputArgs{
			ZoneName:          pulumi.String(dnsZoneName),
			ResourceGroupName: pulumi.String(dnsZoneResourceGroup),
		})

		identity, err := managedidentity.NewUserAssignedIdentity(ctx, baseName+"-cert-manager", &managedidentity.UserAssignedIdentityArgs{
			ResourceGroupName: resourceGroupName,
			Tags:              tags,
		})
		if err != nil {
			return err
		}
		if _, err := authorization.NewRoleAssignment(ctx, baseName+"-dns-zone-contributor", &authorization.RoleAssignmentArgs{
			RoleDefinitionId: pulumi.String("/providers/Microsoft.Authorization/roleDefinitions/befefa01-2a29-4197-83a8-272ff33ce314"),
			Scope:            dnsZone.Id(),
			PrincipalId:      identity.PrincipalId,
			PrincipalType:    pulumi.String("ServicePrincipal"),
		}); err != nil {
			return err
		}
		if _, err := managedidentity.NewFederatedIdentityCredential(ctx, baseName+"-cert-manager", &managedidentity.FederatedIdentityCredentialArgs{
			ResourceGroupName: resourceGroupName,
			ResourceName:      identity.Name,
			Issuer:            cluster.OidcIssuerProfile.IssuerURL().Elem(),
			Subject:           pulumi.String("system:serviceaccount:cert-manager:cert-manager"),
			Audiences:         pulumi.StringArray{pulumi.String("api://AzureADTokenExchange")},
		}); err != nil {
			return err
		}

		for _, host := range []string{"api", "app"} {
			if _, err := dns.NewRecordSet(ctx, baseName+"-"+host, &dns.RecordSetArgs{
				ResourceGroupName:     pulumi.String(dnsZoneResourceGroup),
				ZoneName:              pulumi.String(dnsZoneName),
				RelativeRecordSetName: pulumi.String(host + "." + subdomain),
				RecordType:            pulumi.String("A"),
				Ttl:                   pulumi.Float64(300),
				ARecords:              dns.ARecordArray{&dns.ARecordArgs{Ipv4Address: ipAddress}},
			}); err != nil {
				return err
			}
		}

		ctx.Export("kubeconfig", kubeconfig)
		ctx.Export("ingressIp", ipAddress)
		ctx.Export("managedClientId", identity.ClientId)
		ctx.Export("azureDnsZone", pulumi.String(dnsZoneName))
		ctx.Export("azureDnsZoneResourceGroup", pulumi.String(dnsZoneResourceGroup))
		ctx.Export("apiDomain", pulumi.String("api."+subdomain+"."+dnsZoneName))
		ctx.Export("consoleDomain", pulumi.String("app."+subdomain+"."+dnsZoneName))
		return nil
	})
}
