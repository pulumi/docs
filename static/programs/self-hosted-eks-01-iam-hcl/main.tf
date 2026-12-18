variable "baseName" {
  type = string
}

locals {
  instance_policy_arns = [
    "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
    "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
    "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",
    "arn:aws:iam::aws:policy/AmazonS3FullAccess",
  ]
}

resource "aws_iam_role" "eks_service" {
  description = "Allows EKS to manage clusters on your behalf."
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "eks.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "eks_cluster" {
  role       = aws_iam_role.eks_service.name
  policy_arn = "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"
}

resource "aws_iam_role" "eks_instance" {
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "instance" {
  count      = length(local.instance_policy_arns)
  role       = aws_iam_role.eks_instance.name
  policy_arn = local.instance_policy_arns[count.index]
}

resource "aws_iam_policy" "alb_controller" {
  policy = file("${path.module}/alb-controller-policy.json")
}

resource "aws_iam_role_policy_attachment" "alb_controller" {
  role       = aws_iam_role.eks_instance.name
  policy_arn = aws_iam_policy.alb_controller.arn
}

resource "aws_iam_policy" "opensearch" {
  policy = jsonencode({
    Version   = "2012-10-17"
    Statement = [{ Action = ["es:*"], Effect = "Allow", Resource = "*" }]
  })
}

resource "aws_iam_role_policy_attachment" "opensearch" {
  role       = aws_iam_role.eks_instance.name
  policy_arn = aws_iam_policy.opensearch.arn
}

resource "aws_iam_role" "database_monitoring" {
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action    = "sts:AssumeRole"
      Effect    = "Allow"
      Principal = { Service = "monitoring.rds.amazonaws.com" }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "database_monitoring" {
  role       = aws_iam_role.database_monitoring.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole"
}

output "eksServiceRoleName" {
  value = aws_iam_role.eks_service.name
}

output "eksServiceRoleArn" {
  value = aws_iam_role.eks_service.arn
}

output "eksInstanceRoleName" {
  value = aws_iam_role.eks_instance.name
}

output "eksInstanceRoleArn" {
  value = aws_iam_role.eks_instance.arn
}

output "databaseMonitoringRoleArn" {
  value = aws_iam_role.database_monitoring.arn
}
