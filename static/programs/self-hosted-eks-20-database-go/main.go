package main

import (
	"fmt"
	"strconv"

	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/rds"
	"github.com/pulumi/pulumi-random/sdk/v4/go/random"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		replicas, err := cfg.TryInt("dbReplicas")
		if err != nil {
			replicas = 2
		}
		instanceType := cfg.Get("dbInstanceType")
		if instanceType == "" {
			instanceType = "db.r5.large"
		}

		org, stack := ctx.Organization(), ctx.Stack()
		iam, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-01-iam/%s", org, stack), nil)
		if err != nil {
			return err
		}
		network, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-02-networking/%s", org, stack), nil)
		if err != nil {
			return err
		}
		cluster, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-05-ekscluster/%s", org, stack), nil)
		if err != nil {
			return err
		}

		tags := pulumi.StringMap{"Project": pulumi.String("pulumi-k8s-aws-cluster"), "Owner": pulumi.String("pulumi")}
		engine := pulumi.String("aurora-mysql")
		engineVersion := pulumi.String("8.0.mysql_aurora.3.12.0")

		password, err := random.NewRandomPassword(ctx, "rds-aurora-db-password", &random.RandomPasswordArgs{
			Length:          pulumi.Int(16),
			OverrideSpecial: pulumi.String("_"),
			Special:         pulumi.Bool(true),
		})
		if err != nil {
			return err
		}

		subnetGroup, err := rds.NewSubnetGroup(ctx, "rds-aurora-db-subnets", &rds.SubnetGroupArgs{
			SubnetIds: pulumi.StringArrayOutput(network.GetOutput(pulumi.String("privateSubnetIds"))),
			Tags:      tags,
		})
		if err != nil {
			return err
		}

		finalSnapshotIdentifier, err := random.NewRandomId(ctx, "rds-aurora-db-final-snapshot-identifier", &random.RandomIdArgs{
			Prefix:     pulumi.String("snapshot-"),
			ByteLength: pulumi.Int(6),
		})
		if err != nil {
			return err
		}

		db, err := rds.NewCluster(ctx, "rds-aurora-db-cluster", &rds.ClusterArgs{
			BackupRetentionPeriod:   pulumi.Int(7),
			DatabaseName:            pulumi.String("pulumi"),
			CopyTagsToSnapshot:      pulumi.Bool(true),
			DbSubnetGroupName:       subnetGroup.ID(),
			Engine:                  engine,
			EngineVersion:           engineVersion,
			MasterUsername:          pulumi.String("pulumi"),
			MasterPassword:          password.Result,
			StorageEncrypted:        pulumi.Bool(true),
			VpcSecurityGroupIds:     pulumi.StringArray{cluster.GetStringOutput(pulumi.String("nodeSecurityGroupId"))},
			FinalSnapshotIdentifier: finalSnapshotIdentifier.Hex,
			Tags:                    tags,
		}, pulumi.Protect(true))
		if err != nil {
			return err
		}

		parameterGroup, err := rds.NewParameterGroup(ctx, "database-instance-options", &rds.ParameterGroupArgs{
			Family: pulumi.String("aurora-mysql8.0"),
			Parameters: rds.ParameterGroupParameterArray{
				&rds.ParameterGroupParameterArgs{Name: pulumi.String("slow_query_log"), Value: pulumi.String("1")},
				&rds.ParameterGroupParameterArgs{Name: pulumi.String("long_query_time"), Value: pulumi.String("4.9")},
				&rds.ParameterGroupParameterArgs{Name: pulumi.String("log_queries_not_using_indexes"), Value: pulumi.String("1")},
				&rds.ParameterGroupParameterArgs{Name: pulumi.String("general_log"), Value: pulumi.String("1")},
				&rds.ParameterGroupParameterArgs{Name: pulumi.String("log_output"), Value: pulumi.String("FILE")},
				&rds.ParameterGroupParameterArgs{
					Name:  pulumi.String("sql_mode"),
					Value: pulumi.String("ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION"),
				},
			},
			Tags: tags,
		})
		if err != nil {
			return err
		}

		for i := 0; i < replicas; i++ {
			if _, err := rds.NewClusterInstance(ctx, fmt.Sprintf("databaseInstance-%d", i), &rds.ClusterInstanceArgs{
				ClusterIdentifier:    db.ID(),
				Engine:               rds.EngineTypeAuroraMysql,
				EngineVersion:        engineVersion,
				InstanceClass:        pulumi.String(instanceType),
				DbParameterGroupName: parameterGroup.Name,
				MonitoringInterval:   pulumi.Int(5),
				MonitoringRoleArn:    iam.GetStringOutput(pulumi.String("databaseMonitoringRoleArn")),
				Tags:                 tags,
			}, pulumi.Protect(true)); err != nil {
				return err
			}
		}

		ctx.Export("dbConn", pulumi.Map{
			"host":     db.Endpoint,
			"port":     db.Port.ApplyT(func(p int) string { return strconv.Itoa(p) }).(pulumi.StringOutput),
			"username": db.MasterUsername,
			"password": pulumi.ToSecret(password.Result),
		})
		return nil
	})
}
