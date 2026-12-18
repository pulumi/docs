import pulumi
import pulumi_aws as aws
import pulumi_random as random

config = pulumi.Config()
replicas = config.get_int("dbReplicas") or 2
instance_type = config.get("dbInstanceType") or "db.r5.large"

org = pulumi.get_organization()
stack = pulumi.get_stack()
iam = pulumi.StackReference(f"{org}/selfhosted-01-iam/{stack}")
network = pulumi.StackReference(f"{org}/selfhosted-02-networking/{stack}")
cluster = pulumi.StackReference(f"{org}/selfhosted-05-ekscluster/{stack}")

tags = {"Project": "pulumi-k8s-aws-cluster", "Owner": "pulumi"}
engine = "aurora-mysql"
engine_version = "8.0.mysql_aurora.3.12.0"

password = random.RandomPassword("rds-aurora-db-password",
    length=16,
    override_special="_",
    special=True)

subnet_group = aws.rds.SubnetGroup("rds-aurora-db-subnets",
    subnet_ids=network.require_output("privateSubnetIds"),
    tags=tags)

final_snapshot_identifier = random.RandomId("rds-aurora-db-final-snapshot-identifier",
    prefix="snapshot-",
    byte_length=6)

db = aws.rds.Cluster("rds-aurora-db-cluster",
    backup_retention_period=7,
    database_name="pulumi",
    copy_tags_to_snapshot=True,
    db_subnet_group_name=subnet_group.id,
    engine=engine,
    engine_version=engine_version,
    master_username="pulumi",
    master_password=password.result,
    storage_encrypted=True,
    vpc_security_group_ids=[cluster.require_output("nodeSecurityGroupId")],
    final_snapshot_identifier=final_snapshot_identifier.hex,
    tags=tags,
    opts=pulumi.ResourceOptions(protect=True))

parameter_group = aws.rds.ParameterGroup("database-instance-options",
    family="aurora-mysql8.0",
    parameters=[
        {"name": "slow_query_log", "value": "1"},
        {"name": "long_query_time", "value": "4.9"},
        {"name": "log_queries_not_using_indexes", "value": "1"},
        {"name": "general_log", "value": "1"},
        {"name": "log_output", "value": "FILE"},
        {
            "name": "sql_mode",
            "value": "ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION",
        },
    ],
    tags=tags)

for i in range(replicas):
    aws.rds.ClusterInstance(f"databaseInstance-{i}",
        cluster_identifier=db.id,
        engine=engine,
        engine_version=engine_version,
        instance_class=instance_type,
        db_parameter_group_name=parameter_group.name,
        monitoring_interval=5,
        monitoring_role_arn=iam.require_output("databaseMonitoringRoleArn"),
        tags=tags,
        opts=pulumi.ResourceOptions(protect=True))

pulumi.export("dbConn", {
    "host": db.endpoint,
    "port": db.port.apply(str),
    "username": db.master_username,
    "password": pulumi.Output.secret(password.result),
})
