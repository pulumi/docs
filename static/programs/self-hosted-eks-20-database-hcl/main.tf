variable "dbReplicas" {
  type    = number
  default = 2
}

variable "dbInstanceType" {
  type    = string
  default = "db.r5.large"
}

locals {
  engine         = "aurora-mysql"
  engine_version = "8.0.mysql_aurora.3.12.0"
  tags = {
    Project = "pulumi-k8s-aws-cluster"
    Owner   = "pulumi"
  }
}

resource "pulumi_stack_reference" "iam" {
  name = "${pulumi.organization}/selfhosted-01-iam/${pulumi.stack}"
}

resource "pulumi_stack_reference" "network" {
  name = "${pulumi.organization}/selfhosted-02-networking/${pulumi.stack}"
}

resource "pulumi_stack_reference" "cluster" {
  name = "${pulumi.organization}/selfhosted-05-ekscluster/${pulumi.stack}"
}

resource "random_password" "db" {
  length           = 16
  override_special = "_"
  special          = true
}

resource "aws_db_subnet_group" "db" {
  subnet_ids = pulumi_stack_reference.network.outputs["privateSubnetIds"]
  tags       = local.tags
}

resource "random_id" "final_snapshot" {
  prefix      = "snapshot-"
  byte_length = 6
}

resource "aws_rds_cluster" "db" {
  backup_retention_period   = 7
  database_name             = "pulumi"
  copy_tags_to_snapshot     = true
  db_subnet_group_name      = aws_db_subnet_group.db.id
  engine                    = local.engine
  engine_version            = local.engine_version
  master_username           = "pulumi"
  master_password           = random_password.db.result
  storage_encrypted         = true
  vpc_security_group_ids    = [pulumi_stack_reference.cluster.outputs["nodeSecurityGroupId"]]
  final_snapshot_identifier = random_id.final_snapshot.hex
  tags                      = local.tags

  pulumi {
    protect = true
  }
}

resource "aws_db_parameter_group" "db" {
  family = "aurora-mysql8.0"

  parameter {
    name  = "slow_query_log"
    value = "1"
  }

  parameter {
    name  = "long_query_time"
    value = "4.9"
  }

  parameter {
    name  = "log_queries_not_using_indexes"
    value = "1"
  }

  parameter {
    name  = "general_log"
    value = "1"
  }

  parameter {
    name  = "log_output"
    value = "FILE"
  }

  parameter {
    name  = "sql_mode"
    value = "ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION"
  }

  tags = local.tags
}

resource "aws_rds_cluster_instance" "db" {
  count                   = var.dbReplicas
  cluster_identifier      = aws_rds_cluster.db.id
  engine                  = local.engine
  engine_version          = local.engine_version
  instance_class          = var.dbInstanceType
  db_parameter_group_name = aws_db_parameter_group.db.name
  monitoring_interval     = 5
  monitoring_role_arn     = pulumi_stack_reference.iam.outputs["databaseMonitoringRoleArn"]
  tags                    = local.tags

  pulumi {
    protect = true
  }
}

output "dbConn" {
  value = {
    host     = aws_rds_cluster.db.endpoint
    port     = tostring(aws_rds_cluster.db.port)
    username = aws_rds_cluster.db.master_username
    password = random_password.db.result
  }
  sensitive = true
}
