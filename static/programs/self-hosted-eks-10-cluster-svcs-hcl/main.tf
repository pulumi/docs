terraform {
  required_providers {
    kubernetes = {
      source = "pulumi/kubernetes"
    }
  }
}

variable "baseName" {
  type = string
}

resource "pulumi_stack_reference" "network" {
  name = "${pulumi.organization}/selfhosted-02-networking/${pulumi.stack}"
}

resource "pulumi_stack_reference" "cluster" {
  name = "${pulumi.organization}/selfhosted-05-ekscluster/${pulumi.stack}"
}

locals {
  cluster_name = pulumi_stack_reference.cluster.outputs["clusterName"]
  vpc_id       = pulumi_stack_reference.network.outputs["vpcId"]
}

provider "kubernetes" {
  kubeconfig         = pulumi_stack_reference.cluster.outputs["kubeconfig"]
  delete_unreachable = true
}

resource "aws_eks_addon" "core_dns" {
  addon_name    = "coredns"
  cluster_name  = local.cluster_name
  addon_version = "v1.11.4-eksbuild.2"
}

resource "aws_security_group" "alb" {
  vpc_id                 = local.vpc_id
  revoke_rules_on_delete = true
  tags = {
    Name                                          = "${var.baseName}-albSecurityGroup"
    "kubernetes.io/cluster/${local.cluster_name}" = "owned"
  }
}

resource "aws_security_group_rule" "node_alb_ingress" {
  description              = "Allow ALBs to communicate with workers"
  type                     = "ingress"
  from_port                = 0
  to_port                  = 65535
  protocol                 = "tcp"
  security_group_id        = pulumi_stack_reference.cluster.outputs["nodeSecurityGroupId"]
  source_security_group_id = aws_security_group.alb.id
}

resource "aws_security_group_rule" "alb_internet_egress" {
  description       = "Allow external internet access"
  type              = "egress"
  from_port         = 0
  to_port           = 0
  protocol          = "-1"
  cidr_blocks       = ["0.0.0.0/0"]
  security_group_id = aws_security_group.alb.id
}

resource "aws_security_group_rule" "alb_internet_ingress" {
  for_each          = toset(["80", "443"])
  description       = "Allow internet clients to reach the ALBs on port ${each.value}"
  type              = "ingress"
  from_port         = tonumber(each.value)
  to_port           = tonumber(each.value)
  protocol          = "tcp"
  cidr_blocks       = ["0.0.0.0/0"]
  security_group_id = aws_security_group.alb.id
}

resource "kubernetes_core_v1_service_account" "alb" {
  metadata = {
    name      = "aws-load-balancer-controller"
    namespace = "kube-system"
  }
}

resource "kubernetes_helm_sh_v3_release" "alb" {
  chart     = "aws-load-balancer-controller"
  version   = "1.10.1"
  namespace = "kube-system"
  repository_opts = {
    repo = "https://aws.github.io/eks-charts"
  }
  values = {
    clusterName = local.cluster_name
    vpcId       = local.vpc_id
    serviceAccount = {
      create = false
      name   = kubernetes_core_v1_service_account.alb.metadata.name
    }
  }
}

output "albSecurityGroupId" {
  value = aws_security_group.alb.id
}
