terraform {
  required_providers {
    eks = {
      source = "pulumi/eks"
    }
  }
}

variable "baseName" {
  type = string
}

variable "clusterVersion" {
  type    = string
  default = "1.34"
}

variable "standardNodeGroupInstanceType" {
  type    = string
  default = "t3.xlarge"
}

variable "standardNodeGroupDesiredCapacity" {
  type    = number
  default = 2
}

variable "standardNodeGroupMinSize" {
  type    = number
  default = 2
}

variable "standardNodeGroupMaxSize" {
  type    = number
  default = 5
}

variable "pulumiNodeGroupInstanceType" {
  type    = string
  default = "t3.xlarge"
}

variable "pulumiNodeGroupDesiredCapacity" {
  type    = number
  default = 3
}

variable "pulumiNodeGroupMinSize" {
  type    = number
  default = 3
}

variable "pulumiNodeGroupMaxSize" {
  type    = number
  default = 5
}

variable "httpTokens" {
  type    = string
  default = "required"
}

variable "httpPutResponseHopLimit" {
  type    = number
  default = 2
}

locals {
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

data "aws_iam_role" "eks_service" {
  name = pulumi_stack_reference.iam.outputs["eksServiceRoleName"]
}

data "aws_iam_role" "eks_instance" {
  name = pulumi_stack_reference.iam.outputs["eksInstanceRoleName"]
}

resource "eks_cluster" "cluster" {
  name                             = pulumi_stack_reference.network.outputs["clusterName"]
  authentication_mode              = "API"
  service_role                     = data.aws_iam_role.eks_service
  instance_role                    = data.aws_iam_role.eks_instance
  vpc_id                           = pulumi_stack_reference.network.outputs["vpcId"]
  public_subnet_ids                = pulumi_stack_reference.network.outputs["publicSubnetIds"]
  private_subnet_ids               = pulumi_stack_reference.network.outputs["privateSubnetIds"]
  node_associate_public_ip_address = false
  skip_default_node_group          = true
  version                          = var.clusterVersion
  create_oidc_provider             = false
  enabled_cluster_log_types        = ["api", "audit", "authenticator", "controllerManager", "scheduler"]
  tags                             = local.tags

  pulumi {
    protect = true
  }
}

resource "aws_launch_template" "node_group" {
  vpc_security_group_ids = [eks_cluster.cluster.node_security_group_id]

  metadata_options {
    http_tokens                 = var.httpTokens
    http_put_response_hop_limit = var.httpPutResponseHopLimit
  }
}

resource "eks_managed_node_group" "standard" {
  cluster        = eks_cluster.cluster
  instance_types = [var.standardNodeGroupInstanceType]
  launch_template = {
    id      = aws_launch_template.node_group.id
    version = tostring(aws_launch_template.node_group.latest_version)
  }
  node_role_arn = data.aws_iam_role.eks_instance.arn
  subnet_ids    = pulumi_stack_reference.network.outputs["privateSubnetIds"]
  scaling_config = {
    desired_size = var.standardNodeGroupDesiredCapacity
    min_size     = var.standardNodeGroupMinSize
    max_size     = var.standardNodeGroupMaxSize
  }
  tags = local.tags
}

resource "eks_managed_node_group" "pulumi" {
  cluster        = eks_cluster.cluster
  instance_types = [var.pulumiNodeGroupInstanceType]
  launch_template = {
    id      = aws_launch_template.node_group.id
    version = tostring(aws_launch_template.node_group.latest_version)
  }
  node_role_arn = data.aws_iam_role.eks_instance.arn
  subnet_ids    = pulumi_stack_reference.network.outputs["privateSubnetIds"]
  scaling_config = {
    desired_size = var.pulumiNodeGroupDesiredCapacity
    min_size     = var.pulumiNodeGroupMinSize
    max_size     = var.pulumiNodeGroupMaxSize
  }
  labels = { "self-hosted-pulumi" = "true" }
  taints = [{
    key    = "self-hosted-pulumi"
    value  = "true"
    effect = "NO_SCHEDULE"
  }]
  tags = local.tags
}

output "kubeconfig" {
  value     = eks_cluster.cluster.kubeconfig_json
  sensitive = true
}

output "clusterName" {
  value = eks_cluster.cluster.eks_cluster.name
}

output "nodeSecurityGroupId" {
  value = eks_cluster.cluster.node_security_group_id
}

output "nodeGroupInstanceType" {
  value = var.pulumiNodeGroupInstanceType
}
