package main

import (
	"fmt"

	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/ec2"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/eks"
	"github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes"
	corev1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/core/v1"
	helmv3 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/helm/v3"
	metav1 "github.com/pulumi/pulumi-kubernetes/sdk/v4/go/kubernetes/meta/v1"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		baseName := cfg.Require("baseName")

		org, stack := ctx.Organization(), ctx.Stack()
		network, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-02-networking/%s", org, stack), nil)
		if err != nil {
			return err
		}
		cluster, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-05-ekscluster/%s", org, stack), nil)
		if err != nil {
			return err
		}

		clusterName := cluster.GetStringOutput(pulumi.String("clusterName"))
		vpcId := network.GetStringOutput(pulumi.String("vpcId"))
		nodeSecurityGroupId := cluster.GetStringOutput(pulumi.String("nodeSecurityGroupId"))

		provider, err := kubernetes.NewProvider(ctx, "provider", &kubernetes.ProviderArgs{
			Kubeconfig:        cluster.GetStringOutput(pulumi.String("kubeconfig")),
			DeleteUnreachable: pulumi.Bool(true),
		})
		if err != nil {
			return err
		}

		if _, err := eks.NewAddon(ctx, "coreDns", &eks.AddonArgs{
			AddonName:    pulumi.String("coredns"),
			ClusterName:  clusterName,
			AddonVersion: pulumi.String("v1.11.4-eksbuild.2"),
		}); err != nil {
			return err
		}

		albSecurityGroup, err := ec2.NewSecurityGroup(ctx, baseName+"-albSecurityGroup", &ec2.SecurityGroupArgs{
			VpcId:               vpcId,
			RevokeRulesOnDelete: pulumi.Bool(true),
			Tags: clusterName.ApplyT(func(name string) map[string]string {
				return map[string]string{
					"Name":                          baseName + "-albSecurityGroup",
					"kubernetes.io/cluster/" + name: "owned",
				}
			}).(pulumi.StringMapOutput),
		})
		if err != nil {
			return err
		}

		if _, err := ec2.NewSecurityGroupRule(ctx, baseName+"-nodeAlbIngressRule", &ec2.SecurityGroupRuleArgs{
			Description:           pulumi.String("Allow ALBs to communicate with workers"),
			Type:                  pulumi.String("ingress"),
			FromPort:              pulumi.Int(0),
			ToPort:                pulumi.Int(65535),
			Protocol:              pulumi.String("tcp"),
			SecurityGroupId:       nodeSecurityGroupId,
			SourceSecurityGroupId: albSecurityGroup.ID(),
		}); err != nil {
			return err
		}

		if _, err := ec2.NewSecurityGroupRule(ctx, baseName+"-albInternetEgressRule", &ec2.SecurityGroupRuleArgs{
			Description:     pulumi.String("Allow external internet access"),
			Type:            pulumi.String("egress"),
			FromPort:        pulumi.Int(0),
			ToPort:          pulumi.Int(0),
			Protocol:        pulumi.String("-1"),
			CidrBlocks:      pulumi.StringArray{pulumi.String("0.0.0.0/0")},
			SecurityGroupId: albSecurityGroup.ID(),
		}); err != nil {
			return err
		}

		for _, port := range []int{80, 443} {
			if _, err := ec2.NewSecurityGroupRule(ctx, fmt.Sprintf("%s-albInternetIngressRule-%d", baseName, port), &ec2.SecurityGroupRuleArgs{
				Description:     pulumi.Sprintf("Allow internet clients to reach the ALBs on port %d", port),
				Type:            pulumi.String("ingress"),
				FromPort:        pulumi.Int(port),
				ToPort:          pulumi.Int(port),
				Protocol:        pulumi.String("tcp"),
				CidrBlocks:      pulumi.StringArray{pulumi.String("0.0.0.0/0")},
				SecurityGroupId: albSecurityGroup.ID(),
			}); err != nil {
				return err
			}
		}

		albServiceAccount, err := corev1.NewServiceAccount(ctx, "albServiceAccount", &corev1.ServiceAccountArgs{
			Metadata: &metav1.ObjectMetaArgs{
				Name:      pulumi.String("aws-load-balancer-controller"),
				Namespace: pulumi.String("kube-system"),
			},
		}, pulumi.Provider(provider))
		if err != nil {
			return err
		}

		if _, err := helmv3.NewRelease(ctx, "albhelm", &helmv3.ReleaseArgs{
			Chart:     pulumi.String("aws-load-balancer-controller"),
			Version:   pulumi.String("1.10.1"),
			Namespace: pulumi.String("kube-system"),
			RepositoryOpts: &helmv3.RepositoryOptsArgs{
				Repo: pulumi.String("https://aws.github.io/eks-charts"),
			},
			Values: pulumi.Map{
				"clusterName": clusterName,
				"vpcId":       vpcId,
				"serviceAccount": pulumi.Map{
					"create": pulumi.Bool(false),
					"name":   albServiceAccount.Metadata.Name(),
				},
			},
		}, pulumi.Provider(provider)); err != nil {
			return err
		}

		ctx.Export("albSecurityGroupId", albSecurityGroup.ID())
		return nil
	})
}
