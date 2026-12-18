import pulumi
import pulumi_aws as aws
import pulumi_random as random

config = pulumi.Config()
vpc_id = config.require("vpcId")
subnet_ids = config.require_object("dbSubnetIds")
instance_count = config.get_int("dbInstanceCount") or 2
instance_type = config.get("dbInstanceType") or "db.r6g.large"
engine = "aurora-mysql"
engine_version = "8.0.mysql_aurora.3.12.0"
protect = pulumi.ResourceOptions(protect=True)

security_group = aws.ec2.SecurityGroup(
    "pulumi-db",
    vpc_id=vpc_id,
    description="Self-hosted Pulumi Cloud database",
)

subnet_group = aws.rds.SubnetGroup("pulumi-db", subnet_ids=subnet_ids)

password = random.RandomPassword("pulumi-db", length=16, override_special="_", special=True)

final_snapshot_id = random.RandomId("pulumi-db-final-snapshot", prefix="snapshot-", byte_length=6)

cluster = aws.rds.Cluster(
    "pulumi-db",
    engine=engine,
    engine_version=engine_version,
    database_name="pulumi",
    master_username="pulumi",
    master_password=password.result,
    db_subnet_group_name=subnet_group.name,
    vpc_security_group_ids=[security_group.id],
    storage_encrypted=True,
    backup_retention_period=7,
    copy_tags_to_snapshot=True,
    final_snapshot_identifier=final_snapshot_id.hex,
    opts=protect,
)

for i in range(instance_count):
    aws.rds.ClusterInstance(
        f"pulumi-db-{i}",
        cluster_identifier=cluster.id,
        engine=engine,
        engine_version=engine_version,
        instance_class=instance_type,
        opts=protect,
    )

pulumi.export("dbEndpoint", cluster.endpoint)
pulumi.export("dbUsername", cluster.master_username)
pulumi.export("dbPassword", pulumi.Output.secret(password.result))
pulumi.export("dbSecurityGroupId", security_group.id)
