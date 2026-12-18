variable "vpcId" {
  type = string
}

variable "dbSubnetIds" {
  type = list(string)
}

variable "dbInstanceCount" {
  type    = number
  default = 2
}

variable "dbInstanceType" {
  type    = string
  default = "db.r6g.large"
}

locals {
  engine         = "aurora-mysql"
  engine_version = "8.0.mysql_aurora.3.12.0"
}

resource "aws_security_group" "db" {
  vpc_id      = var.vpcId
  description = "Self-hosted Pulumi Cloud database"
}

resource "aws_db_subnet_group" "db" {
  subnet_ids = var.dbSubnetIds
}

resource "random_password" "db" {
  length           = 16
  override_special = "_"
  special          = true
}

resource "random_id" "final_snapshot" {
  prefix      = "snapshot-"
  byte_length = 6
}

resource "aws_rds_cluster" "db" {
  engine                    = local.engine
  engine_version            = local.engine_version
  database_name             = "pulumi"
  master_username           = "pulumi"
  master_password           = random_password.db.result
  db_subnet_group_name      = aws_db_subnet_group.db.name
  vpc_security_group_ids    = [aws_security_group.db.id]
  storage_encrypted         = true
  backup_retention_period   = 7
  copy_tags_to_snapshot     = true
  final_snapshot_identifier = random_id.final_snapshot.hex

  pulumi {
    protect = true
  }
}

resource "aws_rds_cluster_instance" "db" {
  count              = var.dbInstanceCount
  cluster_identifier = aws_rds_cluster.db.id
  engine             = local.engine
  engine_version     = local.engine_version
  instance_class     = var.dbInstanceType

  pulumi {
    protect = true
  }
}

output "dbEndpoint" {
  value = aws_rds_cluster.db.endpoint
}

output "dbUsername" {
  value = aws_rds_cluster.db.master_username
}

output "dbPassword" {
  value     = random_password.db.result
  sensitive = true
}

output "dbSecurityGroupId" {
  value = aws_security_group.db.id
}
