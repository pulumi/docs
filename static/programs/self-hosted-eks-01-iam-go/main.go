package main

import (
	"fmt"
	"os"

	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/iam"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func assumeRolePolicy(service string) string {
	return fmt.Sprintf(`{
		"Version": "2012-10-17",
		"Statement": [{"Action": "sts:AssumeRole", "Effect": "Allow", "Principal": {"Service": %q}}]
	}`, service)
}

func attach(ctx *pulumi.Context, name string, role *iam.Role, policyArn pulumi.StringInput) error {
	_, err := iam.NewRolePolicyAttachment(ctx, name, &iam.RolePolicyAttachmentArgs{
		Role:      role.Name,
		PolicyArn: policyArn,
	})
	return err
}

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		baseName := cfg.Require("baseName")

		eksServiceRole, err := iam.NewRole(ctx, baseName+"-eksRole", &iam.RoleArgs{
			Description:      pulumi.String("Allows EKS to manage clusters on your behalf."),
			AssumeRolePolicy: pulumi.String(assumeRolePolicy("eks.amazonaws.com")),
		})
		if err != nil {
			return err
		}
		if err := attach(ctx, baseName+"-eksClusterPolicy", eksServiceRole,
			pulumi.String("arn:aws:iam::aws:policy/AmazonEKSClusterPolicy")); err != nil {
			return err
		}

		eksInstanceRole, err := iam.NewRole(ctx, baseName+"-instanceRole", &iam.RoleArgs{
			AssumeRolePolicy: pulumi.String(assumeRolePolicy("ec2.amazonaws.com")),
		})
		if err != nil {
			return err
		}

		instancePolicyArns := []string{
			"arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
			"arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
			"arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",
			"arn:aws:iam::aws:policy/AmazonS3FullAccess",
		}
		for i, arn := range instancePolicyArns {
			if err := attach(ctx, fmt.Sprintf("%s-instancePolicy-%d", baseName, i), eksInstanceRole, pulumi.String(arn)); err != nil {
				return err
			}
		}

		albPolicyDocument, err := os.ReadFile("alb-controller-policy.json")
		if err != nil {
			return err
		}
		albControllerPolicy, err := iam.NewPolicy(ctx, baseName+"-albControllerPolicy", &iam.PolicyArgs{
			Policy: pulumi.String(string(albPolicyDocument)),
		})
		if err != nil {
			return err
		}
		if err := attach(ctx, baseName+"-albControllerPolicy", eksInstanceRole, albControllerPolicy.Arn); err != nil {
			return err
		}

		opensearchPolicy, err := iam.NewPolicy(ctx, baseName+"-opensearchPolicy", &iam.PolicyArgs{
			Policy: pulumi.String(`{"Version": "2012-10-17", "Statement": [{"Action": ["es:*"], "Effect": "Allow", "Resource": "*"}]}`),
		})
		if err != nil {
			return err
		}
		if err := attach(ctx, baseName+"-opensearchPolicy", eksInstanceRole, opensearchPolicy.Arn); err != nil {
			return err
		}

		databaseMonitoringRole, err := iam.NewRole(ctx, baseName+"-databaseMonitoringRole", &iam.RoleArgs{
			AssumeRolePolicy: pulumi.String(assumeRolePolicy("monitoring.rds.amazonaws.com")),
		})
		if err != nil {
			return err
		}
		if err := attach(ctx, baseName+"-databaseMonitoringPolicy", databaseMonitoringRole,
			pulumi.String("arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole")); err != nil {
			return err
		}

		ctx.Export("eksServiceRoleName", eksServiceRole.Name)
		ctx.Export("eksServiceRoleArn", eksServiceRole.Arn)
		ctx.Export("eksInstanceRoleName", eksInstanceRole.Name)
		ctx.Export("eksInstanceRoleArn", eksInstanceRole.Arn)
		ctx.Export("databaseMonitoringRoleArn", databaseMonitoringRole.Arn)
		return nil
	})
}
