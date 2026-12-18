package main

import (
	"fmt"

	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/cloudwatch"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/ec2"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/ecs"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/iam"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/kms"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/lb"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/route53"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/s3"
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/secretsmanager"
	"github.com/pulumi/pulumi-random/sdk/v4/go/random"
	"github.com/pulumi/pulumi-tls/sdk/v5/go/tls"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

const assumeEcsTasks = `{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"ecs-tasks.amazonaws.com"},"Action":"sts:AssumeRole"}]}`

func env(name string, value pulumi.Input) pulumi.Map {
	return pulumi.Map{"name": pulumi.String(name), "value": value}
}

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		vpcID := pulumi.String(cfg.Require("vpcId"))
		var publicSubnetIDs, privateSubnetIDs []string
		cfg.RequireObject("publicSubnetIds", &publicSubnetIDs)
		cfg.RequireObject("privateSubnetIds", &privateSubnetIDs)
		apiDomain := cfg.Require("apiDomain")
		consoleDomain := cfg.Require("consoleDomain")
		imageTag := cfg.Require("imageTag")
		samlSsoEnabled := cfg.Get("samlSsoEnabled")
		if samlSsoEnabled == "" {
			samlSsoEnabled = "false"
		}

		database, err := pulumi.NewStackReference(ctx, fmt.Sprintf("%s/selfhosted-ecs-01-database/%s", ctx.Organization(), ctx.Stack()), nil)
		if err != nil {
			return err
		}
		dbEndpoint := database.GetStringOutput(pulumi.String("dbEndpoint"))
		dbUsername := database.GetStringOutput(pulumi.String("dbUsername"))
		region := aws.GetRegionOutput(ctx, aws.GetRegionOutputArgs{}).Region()
		protect := pulumi.Protect(true)

		buckets := map[string]*s3.Bucket{}
		for _, name := range []string{"checkpoints", "policypacks", "service-metadata"} {
			b, err := s3.NewBucket(ctx, "pulumi-"+name, &s3.BucketArgs{}, protect)
			if err != nil {
				return err
			}
			buckets[name] = b
		}

		kmsKey, err := kms.NewKey(ctx, "pulumi-secrets", &kms.KeyArgs{
			Description:       pulumi.String("Encrypts secrets stored by self-hosted Pulumi Cloud"),
			EnableKeyRotation: pulumi.Bool(true),
		}, protect)
		if err != nil {
			return err
		}

		samlKey, err := tls.NewPrivateKey(ctx, "saml", &tls.PrivateKeyArgs{Algorithm: pulumi.String("RSA"), RsaBits: pulumi.Int(4096)})
		if err != nil {
			return err
		}
		samlCert, err := tls.NewSelfSignedCert(ctx, "saml", &tls.SelfSignedCertArgs{
			AllowedUses:         pulumi.StringArray{pulumi.String("cert_signing")},
			PrivateKeyPem:       samlKey.PrivateKeyPem,
			Subject:             &tls.SelfSignedCertSubjectArgs{CommonName: pulumi.String(apiDomain)},
			ValidityPeriodHours: pulumi.Int(365 * 24),
		})
		if err != nil {
			return err
		}

		oidcKeySet := func(name string) (pulumi.StringOutput, error) {
			keyID, err := random.NewRandomId(ctx, name+"-key-id", &random.RandomIdArgs{ByteLength: pulumi.Int(32)}, protect)
			if err != nil {
				return pulumi.StringOutput{}, err
			}
			key, err := tls.NewPrivateKey(ctx, name+"-key-pair", &tls.PrivateKeyArgs{Algorithm: pulumi.String("RSA"), RsaBits: pulumi.Int(4096)}, protect)
			if err != nil {
				return pulumi.StringOutput{}, err
			}
			return pulumi.JSONMarshal(pulumi.Array{pulumi.Map{"kid": keyID.Hex, "privateKeyPem": key.PrivateKeyPem}}), nil
		}
		oidcV1, err := oidcKeySet("oidc-jwk-0")
		if err != nil {
			return err
		}
		oidcV2, err := oidcKeySet("oidc-v2-jwk-0")
		if err != nil {
			return err
		}

		appSecret, err := secretsmanager.NewSecret(ctx, "pulumi-selfhosted", &secretsmanager.SecretArgs{
			Description: pulumi.String("Secrets for self-hosted Pulumi Cloud"),
		})
		if err != nil {
			return err
		}
		if _, err := secretsmanager.NewSecretVersion(ctx, "pulumi-selfhosted", &secretsmanager.SecretVersionArgs{
			SecretId: appSecret.ID(),
			SecretString: pulumi.ToSecret(pulumi.JSONMarshal(pulumi.Map{
				"licenseKey":     cfg.RequireSecret("licenseKey"),
				"dbPassword":     database.GetStringOutput(pulumi.String("dbPassword")),
				"samlPublicKey":  samlCert.CertPem,
				"samlPrivateKey": samlKey.PrivateKeyPem,
				"oidcKeys":       oidcV1,
				"oidcKeysV2":     oidcV2,
			})).(pulumi.StringOutput),
		}); err != nil {
			return err
		}
		fromSecret := func(name, key string) pulumi.Map {
			return pulumi.Map{"name": pulumi.String(name), "valueFrom": pulumi.Sprintf("%s:%s::", appSecret.Arn, key)}
		}

		logGroup, err := cloudwatch.NewLogGroup(ctx, "pulumi-selfhosted", &cloudwatch.LogGroupArgs{RetentionInDays: pulumi.Int(30)})
		if err != nil {
			return err
		}
		logConfiguration := func(prefix string) pulumi.Map {
			return pulumi.Map{
				"logDriver": pulumi.String("awslogs"),
				"options": pulumi.Map{
					"awslogs-group":         logGroup.Name,
					"awslogs-region":        region,
					"awslogs-stream-prefix": pulumi.String(prefix),
				},
			}
		}

		executionRole, err := iam.NewRole(ctx, "pulumi-execution", &iam.RoleArgs{AssumeRolePolicy: pulumi.String(assumeEcsTasks)})
		if err != nil {
			return err
		}
		if _, err := iam.NewRolePolicyAttachment(ctx, "pulumi-execution", &iam.RolePolicyAttachmentArgs{
			Role:      executionRole.Name,
			PolicyArn: pulumi.String("arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"),
		}); err != nil {
			return err
		}
		if _, err := iam.NewRolePolicy(ctx, "pulumi-execution-secrets", &iam.RolePolicyArgs{
			Role: executionRole.Name,
			Policy: pulumi.JSONMarshal(pulumi.Map{
				"Version": pulumi.String("2012-10-17"),
				"Statement": pulumi.Array{pulumi.Map{
					"Effect":   pulumi.String("Allow"),
					"Action":   pulumi.String("secretsmanager:GetSecretValue"),
					"Resource": appSecret.Arn,
				}},
			}),
		}); err != nil {
			return err
		}

		apiTaskRole, err := iam.NewRole(ctx, "pulumi-api-task", &iam.RoleArgs{AssumeRolePolicy: pulumi.String(assumeEcsTasks)})
		if err != nil {
			return err
		}
		bucketResources := pulumi.Array{}
		for _, b := range buckets {
			bucketResources = append(bucketResources, b.Arn, pulumi.Sprintf("%s/*", b.Arn))
		}
		if _, err := iam.NewRolePolicy(ctx, "pulumi-api-task", &iam.RolePolicyArgs{
			Role: apiTaskRole.Name,
			Policy: pulumi.JSONMarshal(pulumi.Map{
				"Version": pulumi.String("2012-10-17"),
				"Statement": pulumi.Array{
					pulumi.Map{
						"Effect":   pulumi.String("Allow"),
						"Action":   pulumi.ToStringArray([]string{"s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject"}),
						"Resource": bucketResources,
					},
					pulumi.Map{
						"Effect":   pulumi.String("Allow"),
						"Action":   pulumi.ToStringArray([]string{"kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey", "kms:GenerateDataKeyWithoutPlaintext"}),
						"Resource": kmsKey.Arn,
					},
				},
			}),
		}); err != nil {
			return err
		}

		allEgress := ec2.SecurityGroupEgressArray{&ec2.SecurityGroupEgressArgs{
			Protocol: pulumi.String("-1"), FromPort: pulumi.Int(0), ToPort: pulumi.Int(0),
			CidrBlocks: pulumi.StringArray{pulumi.String("0.0.0.0/0")},
		}}
		albSecurityGroup, err := ec2.NewSecurityGroup(ctx, "pulumi-alb", &ec2.SecurityGroupArgs{
			VpcId: vpcID,
			Ingress: ec2.SecurityGroupIngressArray{
				&ec2.SecurityGroupIngressArgs{Protocol: pulumi.String("tcp"), FromPort: pulumi.Int(443), ToPort: pulumi.Int(443), CidrBlocks: pulumi.StringArray{pulumi.String("0.0.0.0/0")}},
				&ec2.SecurityGroupIngressArgs{Protocol: pulumi.String("tcp"), FromPort: pulumi.Int(80), ToPort: pulumi.Int(80), CidrBlocks: pulumi.StringArray{pulumi.String("0.0.0.0/0")}},
			},
			Egress: allEgress,
		})
		if err != nil {
			return err
		}
		taskSecurityGroup := func(name string, port int) (*ec2.SecurityGroup, error) {
			return ec2.NewSecurityGroup(ctx, name, &ec2.SecurityGroupArgs{
				VpcId: vpcID,
				Ingress: ec2.SecurityGroupIngressArray{&ec2.SecurityGroupIngressArgs{
					Protocol: pulumi.String("tcp"), FromPort: pulumi.Int(port), ToPort: pulumi.Int(port),
					SecurityGroups: pulumi.StringArray{albSecurityGroup.ID()},
				}},
				Egress: allEgress,
			})
		}
		apiSecurityGroup, err := taskSecurityGroup("pulumi-api", 8080)
		if err != nil {
			return err
		}
		consoleSecurityGroup, err := taskSecurityGroup("pulumi-console", 3000)
		if err != nil {
			return err
		}
		if _, err := ec2.NewSecurityGroupRule(ctx, "pulumi-api-to-db", &ec2.SecurityGroupRuleArgs{
			Type:                  pulumi.String("ingress"),
			SecurityGroupId:       database.GetStringOutput(pulumi.String("dbSecurityGroupId")),
			SourceSecurityGroupId: apiSecurityGroup.ID(),
			Protocol:              pulumi.String("tcp"),
			FromPort:              pulumi.Int(3306),
			ToPort:                pulumi.Int(3306),
		}); err != nil {
			return err
		}

		loadBalancer, err := lb.NewLoadBalancer(ctx, "pulumi", &lb.LoadBalancerArgs{
			LoadBalancerType: pulumi.String("application"),
			Subnets:          pulumi.ToStringArray(publicSubnetIDs),
			SecurityGroups:   pulumi.StringArray{albSecurityGroup.ID()},
		})
		if err != nil {
			return err
		}
		targetGroup := func(name string, port int, healthPath string) (*lb.TargetGroup, error) {
			return lb.NewTargetGroup(ctx, name, &lb.TargetGroupArgs{
				VpcId:       vpcID,
				Port:        pulumi.Int(port),
				Protocol:    pulumi.String("HTTP"),
				TargetType:  pulumi.String("ip"),
				HealthCheck: &lb.TargetGroupHealthCheckArgs{Path: pulumi.String(healthPath), Matcher: pulumi.String("200")},
			})
		}
		apiTargetGroup, err := targetGroup("pulumi-api", 8080, "/api/status")
		if err != nil {
			return err
		}
		consoleTargetGroup, err := targetGroup("pulumi-console", 3000, "/")
		if err != nil {
			return err
		}

		httpsListener, err := lb.NewListener(ctx, "pulumi-https", &lb.ListenerArgs{
			LoadBalancerArn: loadBalancer.Arn,
			Port:            pulumi.Int(443),
			Protocol:        pulumi.String("HTTPS"),
			SslPolicy:       pulumi.String("ELBSecurityPolicy-TLS13-1-2-2021-06"),
			CertificateArn:  pulumi.String(cfg.Require("acmCertificateArn")),
			DefaultActions: lb.ListenerDefaultActionArray{&lb.ListenerDefaultActionArgs{
				Type:          pulumi.String("fixed-response"),
				FixedResponse: &lb.ListenerDefaultActionFixedResponseArgs{ContentType: pulumi.String("text/plain"), StatusCode: pulumi.String("404")},
			}},
		})
		if err != nil {
			return err
		}
		if _, err := lb.NewListener(ctx, "pulumi-http", &lb.ListenerArgs{
			LoadBalancerArn: loadBalancer.Arn,
			Port:            pulumi.Int(80),
			Protocol:        pulumi.String("HTTP"),
			DefaultActions: lb.ListenerDefaultActionArray{&lb.ListenerDefaultActionArgs{
				Type:     pulumi.String("redirect"),
				Redirect: &lb.ListenerDefaultActionRedirectArgs{Protocol: pulumi.String("HTTPS"), Port: pulumi.String("443"), StatusCode: pulumi.String("HTTP_301")},
			}},
		}); err != nil {
			return err
		}
		hostRule := func(name string, priority int, host string, tg *lb.TargetGroup) (*lb.ListenerRule, error) {
			return lb.NewListenerRule(ctx, name, &lb.ListenerRuleArgs{
				ListenerArn: httpsListener.Arn,
				Priority:    pulumi.Int(priority),
				Conditions: lb.ListenerRuleConditionArray{&lb.ListenerRuleConditionArgs{
					HostHeader: &lb.ListenerRuleConditionHostHeaderArgs{Values: pulumi.StringArray{pulumi.String(host)}},
				}},
				Actions: lb.ListenerRuleActionArray{&lb.ListenerRuleActionArgs{Type: pulumi.String("forward"), TargetGroupArn: tg.Arn}},
			})
		}
		apiRule, err := hostRule("pulumi-api", 10, apiDomain, apiTargetGroup)
		if err != nil {
			return err
		}
		consoleRule, err := hostRule("pulumi-console", 20, consoleDomain, consoleTargetGroup)
		if err != nil {
			return err
		}

		cluster, err := ecs.NewCluster(ctx, "pulumi-selfhosted", &ecs.ClusterArgs{
			Settings: ecs.ClusterSettingArray{&ecs.ClusterSettingArgs{Name: pulumi.String("containerInsights"), Value: pulumi.String("enabled")}},
		})
		if err != nil {
			return err
		}

		dbAddress := pulumi.Sprintf("%s:3306", dbEndpoint)
		bucketURL := func(name string) pulumi.StringOutput { return pulumi.Sprintf("s3://%s", buckets[name].Bucket) }

		apiTask, err := ecs.NewTaskDefinition(ctx, "pulumi-api", &ecs.TaskDefinitionArgs{
			Family:                  pulumi.String("pulumi-api"),
			RequiresCompatibilities: pulumi.StringArray{pulumi.String("FARGATE")},
			NetworkMode:             pulumi.String("awsvpc"),
			Cpu:                     pulumi.String("2048"),
			Memory:                  pulumi.String("4096"),
			ExecutionRoleArn:        executionRole.Arn,
			TaskRoleArn:             apiTaskRole.Arn,
			ContainerDefinitions: pulumi.JSONMarshal(pulumi.Array{
				pulumi.Map{
					"name":      pulumi.String("pulumi-migration"),
					"image":     pulumi.String("pulumi/migrations:" + imageTag),
					"essential": pulumi.Bool(false),
					"environment": pulumi.Array{
						env("PULUMI_DATABASE_ENDPOINT", dbAddress),
						env("PULUMI_DATABASE_PING_ENDPOINT", dbEndpoint),
						env("MYSQL_ROOT_USERNAME", dbUsername),
						env("RUN_MIGRATIONS_EXTERNALLY", pulumi.String("true")),
					},
					"secrets":          pulumi.Array{fromSecret("MYSQL_ROOT_PASSWORD", "dbPassword")},
					"logConfiguration": logConfiguration("migration"),
				},
				pulumi.Map{
					"name":         pulumi.String("pulumi-api"),
					"image":        pulumi.String("pulumi/service:" + imageTag),
					"essential":    pulumi.Bool(true),
					"dependsOn":    pulumi.Array{pulumi.Map{"containerName": pulumi.String("pulumi-migration"), "condition": pulumi.String("SUCCESS")}},
					"portMappings": pulumi.Array{pulumi.Map{"containerPort": pulumi.Int(8080), "protocol": pulumi.String("tcp")}},
					"environment": pulumi.Array{
						env("PULUMI_ENTERPRISE", pulumi.String("true")),
						env("PULUMI_API_DOMAIN", pulumi.String(apiDomain)),
						env("PULUMI_CONSOLE_DOMAIN", pulumi.String(consoleDomain)),
						env("PULUMI_DATABASE_ENDPOINT", dbAddress),
						env("PULUMI_DATABASE_USER_NAME", dbUsername),
						env("PULUMI_DATABASE_NAME", pulumi.String("pulumi")),
						env("PULUMI_KMS_KEY", kmsKey.Arn),
						env("AWS_REGION", region),
						env("PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", bucketURL("checkpoints")),
						env("PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", bucketURL("policypacks")),
						env("PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", bucketURL("service-metadata")),
					},
					"secrets": pulumi.Array{
						fromSecret("PULUMI_LICENSE_KEY", "licenseKey"),
						fromSecret("PULUMI_DATABASE_USER_PASSWORD", "dbPassword"),
						fromSecret("SAML_CERTIFICATE_PUBLIC_KEY", "samlPublicKey"),
						fromSecret("SAML_CERTIFICATE_PRIVATE_KEY", "samlPrivateKey"),
						fromSecret("OIDC_KEYS", "oidcKeys"),
						fromSecret("OIDC_KEYS_V2", "oidcKeysV2"),
					},
					"logConfiguration": logConfiguration("api"),
				},
			}),
		})
		if err != nil {
			return err
		}

		consoleTask, err := ecs.NewTaskDefinition(ctx, "pulumi-console", &ecs.TaskDefinitionArgs{
			Family:                  pulumi.String("pulumi-console"),
			RequiresCompatibilities: pulumi.StringArray{pulumi.String("FARGATE")},
			NetworkMode:             pulumi.String("awsvpc"),
			Cpu:                     pulumi.String("1024"),
			Memory:                  pulumi.String("2048"),
			ExecutionRoleArn:        executionRole.Arn,
			ContainerDefinitions: pulumi.JSONMarshal(pulumi.Array{pulumi.Map{
				"name":         pulumi.String("pulumi-console"),
				"image":        pulumi.String("pulumi/console:" + imageTag),
				"essential":    pulumi.Bool(true),
				"portMappings": pulumi.Array{pulumi.Map{"containerPort": pulumi.Int(3000), "protocol": pulumi.String("tcp")}},
				"environment": pulumi.Array{
					env("PULUMI_CONSOLE_DOMAIN", pulumi.String(consoleDomain)),
					env("PULUMI_HOMEPAGE_DOMAIN", pulumi.String(consoleDomain)),
					env("PULUMI_API", pulumi.String("https://"+apiDomain)),
					env("SAML_SSO_ENABLED", pulumi.String(samlSsoEnabled)),
				},
				"logConfiguration": logConfiguration("console"),
			}}),
		})
		if err != nil {
			return err
		}

		service := func(name string, task *ecs.TaskDefinition, countKey string, sg *ec2.SecurityGroup, tg *lb.TargetGroup, port int, rule *lb.ListenerRule) error {
			count, err := cfg.TryInt(countKey)
			if err != nil {
				count = 2
			}
			_, err = ecs.NewService(ctx, name, &ecs.ServiceArgs{
				Cluster:                       cluster.Arn,
				TaskDefinition:                task.Arn,
				DesiredCount:                  pulumi.Int(count),
				LaunchType:                    pulumi.String("FARGATE"),
				HealthCheckGracePeriodSeconds: pulumi.Int(300),
				NetworkConfiguration: &ecs.ServiceNetworkConfigurationArgs{
					Subnets:        pulumi.ToStringArray(privateSubnetIDs),
					SecurityGroups: pulumi.StringArray{sg.ID()},
					AssignPublicIp: pulumi.Bool(false),
				},
				LoadBalancers: ecs.ServiceLoadBalancerArray{&ecs.ServiceLoadBalancerArgs{
					TargetGroupArn: tg.Arn,
					ContainerName:  pulumi.String(name),
					ContainerPort:  pulumi.Int(port),
				}},
			}, pulumi.DependsOn([]pulumi.Resource{rule}))
			return err
		}
		if err := service("pulumi-api", apiTask, "apiDesiredCount", apiSecurityGroup, apiTargetGroup, 8080, apiRule); err != nil {
			return err
		}
		if err := service("pulumi-console", consoleTask, "consoleDesiredCount", consoleSecurityGroup, consoleTargetGroup, 3000, consoleRule); err != nil {
			return err
		}

		for name, host := range map[string]string{"api": apiDomain, "console": consoleDomain} {
			if _, err := route53.NewRecord(ctx, "pulumi-"+name, &route53.RecordArgs{
				ZoneId: pulumi.String(cfg.Require("hostedZoneId")),
				Name:   pulumi.String(host),
				Type:   pulumi.String("A"),
				Aliases: route53.RecordAliasArray{&route53.RecordAliasArgs{
					Name:                 loadBalancer.DnsName,
					ZoneId:               loadBalancer.ZoneId,
					EvaluateTargetHealth: pulumi.Bool(true),
				}},
			}); err != nil {
				return err
			}
		}

		ctx.Export("serviceUrl", pulumi.String("https://"+apiDomain))
		ctx.Export("consoleUrl", pulumi.String("https://"+consoleDomain))
		ctx.Export("loadBalancerDnsName", loadBalancer.DnsName)
		return nil
	})
}
