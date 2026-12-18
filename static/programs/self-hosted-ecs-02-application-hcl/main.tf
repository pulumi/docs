variable "vpcId" {
  type = string
}

variable "publicSubnetIds" {
  type = list(string)
}

variable "privateSubnetIds" {
  type = list(string)
}

variable "acmCertificateArn" {
  type = string
}

variable "hostedZoneId" {
  type = string
}

variable "apiDomain" {
  type = string
}

variable "consoleDomain" {
  type = string
}

variable "imageTag" {
  type = string
}

variable "licenseKey" {
  type      = string
  sensitive = true
}

variable "apiDesiredCount" {
  type    = number
  default = 2
}

variable "consoleDesiredCount" {
  type    = number
  default = 2
}

variable "samlSsoEnabled" {
  type    = string
  default = "false"
}

resource "pulumi_stack_reference" "database" {
  name = "${pulumi.organization}/selfhosted-ecs-01-database/${pulumi.stack}"
}

data "aws_region" "current" {}

locals {
  db         = pulumi_stack_reference.database.outputs
  db_address = "${local.db["dbEndpoint"]}:3306"
  region     = data.aws_region.current.region
  assume_ecs_tasks = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ecs-tasks.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
  secret_ref = { for k in ["licenseKey", "dbPassword", "samlPublicKey", "samlPrivateKey", "oidcKeys", "oidcKeysV2"] :
  k => "${aws_secretsmanager_secret.app.arn}:${k}::" }
  log_configuration = { for prefix in ["migration", "api", "console"] : prefix => {
    logDriver = "awslogs"
    options = {
      awslogs-group         = aws_cloudwatch_log_group.pulumi.name
      awslogs-region        = local.region
      awslogs-stream-prefix = prefix
    }
  } }
  hosts = { api = var.apiDomain, console = var.consoleDomain }
}

resource "aws_s3_bucket" "pulumi" {
  for_each      = toset(["checkpoints", "policypacks", "service-metadata"])
  bucket_prefix = "pulumi-${each.key}-"

  pulumi {
    protect = true
  }
}

resource "aws_kms_key" "secrets" {
  description         = "Encrypts secrets stored by self-hosted Pulumi Cloud"
  enable_key_rotation = true

  pulumi {
    protect = true
  }
}

resource "tls_private_key" "saml" {
  algorithm = "RSA"
  rsa_bits  = 4096
}

resource "tls_self_signed_cert" "saml" {
  allowed_uses          = ["cert_signing"]
  private_key_pem       = tls_private_key.saml.private_key_pem
  validity_period_hours = 8760

  subject {
    common_name = var.apiDomain
  }
}

resource "random_id" "oidc" {
  for_each    = toset(["v1", "v2"])
  byte_length = 32

  pulumi {
    protect = true
  }
}

resource "tls_private_key" "oidc" {
  for_each  = toset(["v1", "v2"])
  algorithm = "RSA"
  rsa_bits  = 4096

  pulumi {
    protect = true
  }
}

resource "aws_secretsmanager_secret" "app" {
  description = "Secrets for self-hosted Pulumi Cloud"
}

resource "aws_secretsmanager_secret_version" "app" {
  secret_id = aws_secretsmanager_secret.app.id
  secret_string = jsonencode({
    licenseKey     = var.licenseKey
    dbPassword     = local.db["dbPassword"]
    samlPublicKey  = tls_self_signed_cert.saml.cert_pem
    samlPrivateKey = tls_private_key.saml.private_key_pem
    oidcKeys       = jsonencode([{ kid = random_id.oidc["v1"].hex, privateKeyPem = tls_private_key.oidc["v1"].private_key_pem }])
    oidcKeysV2     = jsonencode([{ kid = random_id.oidc["v2"].hex, privateKeyPem = tls_private_key.oidc["v2"].private_key_pem }])
  })
}

resource "aws_cloudwatch_log_group" "pulumi" {
  retention_in_days = 30
}

resource "aws_iam_role" "execution" {
  assume_role_policy = local.assume_ecs_tasks
}

resource "aws_iam_role_policy_attachment" "execution" {
  role       = aws_iam_role.execution.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

resource "aws_iam_role_policy" "execution_secrets" {
  role = aws_iam_role.execution.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = "secretsmanager:GetSecretValue"
      Resource = aws_secretsmanager_secret.app.arn
    }]
  })
}

resource "aws_iam_role" "api_task" {
  assume_role_policy = local.assume_ecs_tasks
}

resource "aws_iam_role_policy" "api_task" {
  role = aws_iam_role.api_task.name
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["s3:ListBucket", "s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = flatten([for b in aws_s3_bucket.pulumi : [b.arn, "${b.arn}/*"]])
      },
      {
        Effect   = "Allow"
        Action   = ["kms:Encrypt", "kms:Decrypt", "kms:GenerateDataKey", "kms:GenerateDataKeyWithoutPlaintext"]
        Resource = aws_kms_key.secrets.arn
      },
    ]
  })
}

resource "aws_security_group" "alb" {
  vpc_id = var.vpcId

  ingress {
    protocol    = "tcp"
    from_port   = 443
    to_port     = 443
    cidr_blocks = ["0.0.0.0/0"]
  }

  ingress {
    protocol    = "tcp"
    from_port   = 80
    to_port     = 80
    cidr_blocks = ["0.0.0.0/0"]
  }

  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group" "task" {
  for_each = { api = 8080, console = 3000 }
  vpc_id   = var.vpcId

  ingress {
    protocol        = "tcp"
    from_port       = each.value
    to_port         = each.value
    security_groups = [aws_security_group.alb.id]
  }

  egress {
    protocol    = "-1"
    from_port   = 0
    to_port     = 0
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_security_group_rule" "api_to_db" {
  type                     = "ingress"
  security_group_id        = local.db["dbSecurityGroupId"]
  source_security_group_id = aws_security_group.task["api"].id
  protocol                 = "tcp"
  from_port                = 3306
  to_port                  = 3306
}

resource "aws_lb" "pulumi" {
  load_balancer_type = "application"
  subnets            = var.publicSubnetIds
  security_groups    = [aws_security_group.alb.id]
}

resource "aws_lb_target_group" "pulumi" {
  for_each    = { api = { port = 8080, path = "/api/status" }, console = { port = 3000, path = "/" } }
  vpc_id      = var.vpcId
  port        = each.value.port
  protocol    = "HTTP"
  target_type = "ip"

  health_check {
    path    = each.value.path
    matcher = "200"
  }
}

resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.pulumi.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = var.acmCertificateArn

  default_action {
    type = "fixed-response"

    fixed_response {
      content_type = "text/plain"
      status_code  = "404"
    }
  }
}

resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.pulumi.arn
  port              = 80
  protocol          = "HTTP"

  default_action {
    type = "redirect"

    redirect {
      protocol    = "HTTPS"
      port        = "443"
      status_code = "HTTP_301"
    }
  }
}

resource "aws_lb_listener_rule" "host" {
  for_each     = { api = 10, console = 20 }
  listener_arn = aws_lb_listener.https.arn
  priority     = each.value

  condition {
    host_header {
      values = [local.hosts[each.key]]
    }
  }

  action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.pulumi[each.key].arn
  }
}

resource "aws_ecs_cluster" "pulumi" {
  name = "pulumi-selfhosted"

  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_task_definition" "api" {
  family                   = "pulumi-api"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "2048"
  memory                   = "4096"
  execution_role_arn       = aws_iam_role.execution.arn
  task_role_arn            = aws_iam_role.api_task.arn
  container_definitions = jsonencode([
    {
      name      = "pulumi-migration"
      image     = "pulumi/migrations:${var.imageTag}"
      essential = false
      environment = [
        { name = "PULUMI_DATABASE_ENDPOINT", value = local.db_address },
        { name = "PULUMI_DATABASE_PING_ENDPOINT", value = local.db["dbEndpoint"] },
        { name = "MYSQL_ROOT_USERNAME", value = local.db["dbUsername"] },
        { name = "RUN_MIGRATIONS_EXTERNALLY", value = "true" },
      ]
      secrets          = [{ name = "MYSQL_ROOT_PASSWORD", valueFrom = local.secret_ref["dbPassword"] }]
      logConfiguration = local.log_configuration["migration"]
    },
    {
      name         = "pulumi-api"
      image        = "pulumi/service:${var.imageTag}"
      essential    = true
      dependsOn    = [{ containerName = "pulumi-migration", condition = "SUCCESS" }]
      portMappings = [{ containerPort = 8080, protocol = "tcp" }]
      environment = [
        { name = "PULUMI_ENTERPRISE", value = "true" },
        { name = "PULUMI_API_DOMAIN", value = var.apiDomain },
        { name = "PULUMI_CONSOLE_DOMAIN", value = var.consoleDomain },
        { name = "PULUMI_DATABASE_ENDPOINT", value = local.db_address },
        { name = "PULUMI_DATABASE_USER_NAME", value = local.db["dbUsername"] },
        { name = "PULUMI_DATABASE_NAME", value = "pulumi" },
        { name = "PULUMI_KMS_KEY", value = aws_kms_key.secrets.arn },
        { name = "AWS_REGION", value = local.region },
        { name = "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", value = "s3://${aws_s3_bucket.pulumi["checkpoints"].bucket}" },
        { name = "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", value = "s3://${aws_s3_bucket.pulumi["policypacks"].bucket}" },
        { name = "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", value = "s3://${aws_s3_bucket.pulumi["service-metadata"].bucket}" },
      ]
      secrets = [
        { name = "PULUMI_LICENSE_KEY", valueFrom = local.secret_ref["licenseKey"] },
        { name = "PULUMI_DATABASE_USER_PASSWORD", valueFrom = local.secret_ref["dbPassword"] },
        { name = "SAML_CERTIFICATE_PUBLIC_KEY", valueFrom = local.secret_ref["samlPublicKey"] },
        { name = "SAML_CERTIFICATE_PRIVATE_KEY", valueFrom = local.secret_ref["samlPrivateKey"] },
        { name = "OIDC_KEYS", valueFrom = local.secret_ref["oidcKeys"] },
        { name = "OIDC_KEYS_V2", valueFrom = local.secret_ref["oidcKeysV2"] },
      ]
      logConfiguration = local.log_configuration["api"]
    },
  ])
}

resource "aws_ecs_task_definition" "console" {
  family                   = "pulumi-console"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.execution.arn
  container_definitions = jsonencode([{
    name         = "pulumi-console"
    image        = "pulumi/console:${var.imageTag}"
    essential    = true
    portMappings = [{ containerPort = 3000, protocol = "tcp" }]
    environment = [
      { name = "PULUMI_CONSOLE_DOMAIN", value = var.consoleDomain },
      { name = "PULUMI_HOMEPAGE_DOMAIN", value = var.consoleDomain },
      { name = "PULUMI_API", value = "https://${var.apiDomain}" },
      { name = "SAML_SSO_ENABLED", value = var.samlSsoEnabled },
    ]
    logConfiguration = local.log_configuration["console"]
  }])
}

resource "aws_ecs_service" "pulumi" {
  for_each = {
    api     = { task = aws_ecs_task_definition.api.arn, count = var.apiDesiredCount, port = 8080 }
    console = { task = aws_ecs_task_definition.console.arn, count = var.consoleDesiredCount, port = 3000 }
  }
  name                              = "pulumi-${each.key}"
  cluster                           = aws_ecs_cluster.pulumi.arn
  task_definition                   = each.value.task
  desired_count                     = each.value.count
  launch_type                       = "FARGATE"
  health_check_grace_period_seconds = 300

  network_configuration {
    subnets          = var.privateSubnetIds
    security_groups  = [aws_security_group.task[each.key].id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.pulumi[each.key].arn
    container_name   = "pulumi-${each.key}"
    container_port   = each.value.port
  }

  depends_on = [aws_lb_listener_rule.host]
}

resource "aws_route53_record" "pulumi" {
  for_each = local.hosts
  zone_id  = var.hostedZoneId
  name     = each.value
  type     = "A"

  alias {
    name                   = aws_lb.pulumi.dns_name
    zone_id                = aws_lb.pulumi.zone_id
    evaluate_target_health = true
  }
}

output "serviceUrl" {
  value = "https://${var.apiDomain}"
}

output "consoleUrl" {
  value = "https://${var.consoleDomain}"
}

output "loadBalancerDnsName" {
  value = aws_lb.pulumi.dns_name
}
