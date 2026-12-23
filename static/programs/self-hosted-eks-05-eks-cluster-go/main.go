package main

import (
	"fmt"
	"strconv"

	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/ec2"
	awseks "github.com/pulumi/pulumi-aws/sdk/v7/go/aws/eks"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/iam"
	"github.com/pulumi/pulumi-eks/sdk/v4/go/eks"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func getIntOr(cfg *config.Config, key string, fallback int) int {
	if v, err := cfg.TryInt(key); err == nil {
		return v
	}
	return fallback
}

func getOr(cfg *config.Config, key, fallback string) string {
	if v := cfg.Get(key); v != "" {
		return v
	}
	return fallback
}

func toID(s pulumi.StringOutput) pulumi.IDOutput {
	return s.ApplyT(func(v string) pulumi.ID { return pulumi.ID(v) }).(pulumi.IDOutput)
}

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		baseName := cfg.Require("baseName")
		standardInstanceType := getOr(cfg, "standardNodeGroupInstanceType", "t3.xlarge")
		pulumiInstanceType := getOr(cfg, "pulumiNodeGroupInstanceType", "t3.xlarge")

		org, stack := ctx.Organization(), ctx.Stack()
		iamRef, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-01-iam/%s", org, stack), nil)
		if err != nil {
			return err
		}
		network, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-02-networking/%s", org, stack), nil)
		if err != nil {
			return err
		}

		eksServiceRole, err := iam.GetRole(ctx, "eksServiceRole",
			toID(iamRef.GetStringOutput(pulumi.String("eksServiceRoleName"))), nil)
		if err != nil {
			return err
		}
		eksInstanceRole, err := iam.GetRole(ctx, "eksInstanceRole",
			toID(iamRef.GetStringOutput(pulumi.String("eksInstanceRoleName"))), nil)
		if err != nil {
			return err
		}

		privateSubnetIds := pulumi.StringArrayOutput(network.GetOutput(pulumi.String("privateSubnetIds")))
		tags := pulumi.StringMap{"Project": pulumi.String("pulumi-k8s-aws-cluster"), "Owner": pulumi.String("pulumi")}

		authenticationMode := eks.AuthenticationModeApi
		cluster, err := eks.NewCluster(ctx, baseName, &eks.ClusterArgs{
			Name:                         network.GetStringOutput(pulumi.String("clusterName")),
			AuthenticationMode:           &authenticationMode,
			ServiceRole:                  eksServiceRole,
			InstanceRole:                 eksInstanceRole,
			VpcId:                        network.GetStringOutput(pulumi.String("vpcId")),
			PublicSubnetIds:              pulumi.StringArrayOutput(network.GetOutput(pulumi.String("publicSubnetIds"))),
			PrivateSubnetIds:             privateSubnetIds,
			NodeAssociatePublicIpAddress: pulumi.BoolRef(false),
			SkipDefaultNodeGroup:         pulumi.BoolRef(true),
			Version:                      pulumi.String(getOr(cfg, "clusterVersion", "1.36")),
			CreateOidcProvider:           pulumi.Bool(false),
			EnabledClusterLogTypes: pulumi.StringArray{
				pulumi.String("api"), pulumi.String("audit"), pulumi.String("authenticator"),
				pulumi.String("controllerManager"), pulumi.String("scheduler"),
			},
			Tags: tags,
		}, pulumi.Protect(true))
		if err != nil {
			return err
		}

		launchTemplate, err := ec2.NewLaunchTemplate(ctx, baseName+"-ng-managed-launch-template", &ec2.LaunchTemplateArgs{
			VpcSecurityGroupIds: pulumi.StringArray{cluster.NodeSecurityGroupId},
			MetadataOptions: &ec2.LaunchTemplateMetadataOptionsArgs{
				HttpTokens:              pulumi.String(getOr(cfg, "httpTokens", "required")),
				HttpPutResponseHopLimit: pulumi.Int(getIntOr(cfg, "httpPutResponseHopLimit", 2)),
			},
		})
		if err != nil {
			return err
		}

		launchTemplateSpec := &awseks.NodeGroupLaunchTemplateArgs{
			Id:      launchTemplate.ID(),
			Version: launchTemplate.LatestVersion.ApplyT(func(v int) string { return strconv.Itoa(v) }).(pulumi.StringOutput),
		}

		_, err = eks.NewManagedNodeGroup(ctx, baseName+"-ng-managed-standard", &eks.ManagedNodeGroupArgs{
			Cluster:        cluster,
			InstanceTypes:  pulumi.StringArray{pulumi.String(standardInstanceType)},
			LaunchTemplate: launchTemplateSpec,
			NodeRoleArn:    eksInstanceRole.Arn,
			SubnetIds:      privateSubnetIds,
			ScalingConfig: &awseks.NodeGroupScalingConfigArgs{
				DesiredSize: pulumi.Int(getIntOr(cfg, "standardNodeGroupDesiredCapacity", 2)),
				MinSize:     pulumi.Int(getIntOr(cfg, "standardNodeGroupMinSize", 2)),
				MaxSize:     pulumi.Int(getIntOr(cfg, "standardNodeGroupMaxSize", 5)),
			},
			Tags: tags,
		})
		if err != nil {
			return err
		}

		_, err = eks.NewManagedNodeGroup(ctx, baseName+"-ng-managed-pulumi", &eks.ManagedNodeGroupArgs{
			Cluster:        cluster,
			InstanceTypes:  pulumi.StringArray{pulumi.String(pulumiInstanceType)},
			LaunchTemplate: launchTemplateSpec,
			NodeRoleArn:    eksInstanceRole.Arn,
			SubnetIds:      privateSubnetIds,
			ScalingConfig: &awseks.NodeGroupScalingConfigArgs{
				DesiredSize: pulumi.Int(getIntOr(cfg, "pulumiNodeGroupDesiredCapacity", 3)),
				MinSize:     pulumi.Int(getIntOr(cfg, "pulumiNodeGroupMinSize", 3)),
				MaxSize:     pulumi.Int(getIntOr(cfg, "pulumiNodeGroupMaxSize", 5)),
			},
			Labels: pulumi.StringMap{"self-hosted-pulumi": pulumi.String("true")},
			Taints: awseks.NodeGroupTaintArray{
				&awseks.NodeGroupTaintArgs{
					Key:    pulumi.String("self-hosted-pulumi"),
					Value:  pulumi.String("true"),
					Effect: pulumi.String("NO_SCHEDULE"),
				},
			},
			Tags: tags,
		})
		if err != nil {
			return err
		}

		ctx.Export("kubeconfig", pulumi.ToSecret(cluster.KubeconfigJson))
		ctx.Export("clusterName", cluster.EksCluster.Name())
		ctx.Export("region", pulumi.String(config.New(ctx, "aws").Get("region")))
		ctx.Export("nodeSecurityGroupId", cluster.NodeSecurityGroupId)
		ctx.Export("nodeGroupInstanceType", pulumi.String(pulumiInstanceType))
		return nil
	})
}
