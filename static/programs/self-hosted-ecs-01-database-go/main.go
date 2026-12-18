package main

import (
	"fmt"

	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/ec2"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/rds"
	"github.com/pulumi/pulumi-random/sdk/v4/go/random"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		var subnetIDs []string
		cfg.RequireObject("dbSubnetIds", &subnetIDs)
		instanceCount, err := cfg.TryInt("dbInstanceCount")
		if err != nil {
			instanceCount = 2
		}
		instanceType := cfg.Get("dbInstanceType")
		if instanceType == "" {
			instanceType = "db.r6g.large"
		}
		engine := pulumi.String("aurora-mysql")
		engineVersion := pulumi.String("8.0.mysql_aurora.3.12.0")

		securityGroup, err := ec2.NewSecurityGroup(ctx, "pulumi-db", &ec2.SecurityGroupArgs{
			VpcId:       pulumi.String(cfg.Require("vpcId")),
			Description: pulumi.String("Self-hosted Pulumi Cloud database"),
		})
		if err != nil {
			return err
		}

		subnetGroup, err := rds.NewSubnetGroup(ctx, "pulumi-db", &rds.SubnetGroupArgs{
			SubnetIds: pulumi.ToStringArray(subnetIDs),
		})
		if err != nil {
			return err
		}

		password, err := random.NewRandomPassword(ctx, "pulumi-db", &random.RandomPasswordArgs{
			Length:          pulumi.Int(16),
			OverrideSpecial: pulumi.String("_"),
			Special:         pulumi.Bool(true),
		})
		if err != nil {
			return err
		}

		finalSnapshotID, err := random.NewRandomId(ctx, "pulumi-db-final-snapshot", &random.RandomIdArgs{
			Prefix:     pulumi.String("snapshot-"),
			ByteLength: pulumi.Int(6),
		})
		if err != nil {
			return err
		}

		cluster, err := rds.NewCluster(ctx, "pulumi-db", &rds.ClusterArgs{
			Engine:                  engine,
			EngineVersion:           engineVersion,
			DatabaseName:            pulumi.String("pulumi"),
			MasterUsername:          pulumi.String("pulumi"),
			MasterPassword:          password.Result,
			DbSubnetGroupName:       subnetGroup.Name,
			VpcSecurityGroupIds:     pulumi.StringArray{securityGroup.ID()},
			StorageEncrypted:        pulumi.Bool(true),
			BackupRetentionPeriod:   pulumi.Int(7),
			CopyTagsToSnapshot:      pulumi.Bool(true),
			FinalSnapshotIdentifier: finalSnapshotID.Hex,
		}, pulumi.Protect(true))
		if err != nil {
			return err
		}

		for i := 0; i < instanceCount; i++ {
			if _, err := rds.NewClusterInstance(ctx, fmt.Sprintf("pulumi-db-%d", i), &rds.ClusterInstanceArgs{
				ClusterIdentifier: cluster.ID(),
				Engine:            engine,
				EngineVersion:     engineVersion,
				InstanceClass:     pulumi.String(instanceType),
			}, pulumi.Protect(true)); err != nil {
				return err
			}
		}

		ctx.Export("dbEndpoint", cluster.Endpoint)
		ctx.Export("dbUsername", cluster.MasterUsername)
		ctx.Export("dbPassword", pulumi.ToSecret(password.Result))
		ctx.Export("dbSecurityGroupId", securityGroup.ID())
		return nil
	})
}
