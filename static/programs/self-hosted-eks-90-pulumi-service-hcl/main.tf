terraform {
  required_providers {
    kubernetes = {
      source = "pulumi/kubernetes"
    }
  }
}

variable "hostedZoneDomainName" {
  type = string
}

variable "hostedZoneDomainSubdomain" {
  type = string
}

variable "imageTag" {
  type = string
}

variable "awsKMSKeyArn" {
  type    = string
  default = ""
}

variable "encryptionKey" {
  type      = string
  sensitive = true
  default   = ""

  validation {
    condition     = var.encryptionKey != "" || var.awsKMSKeyArn != ""
    error_message = "Set either awsKMSKeyArn or encryptionKey."
  }
}

variable "licenseKey" {
  type      = string
  sensitive = true
}

variable "agGridLicenseKey" {
  type      = string
  sensitive = true
  default   = ""
}

variable "apiReplicas" {
  type    = number
  default = 2
}

variable "consoleReplicas" {
  type    = number
  default = 2
}

variable "smtpServer" {
  type    = string
  default = ""
}

variable "smtpUsername" {
  type    = string
  default = ""
}

variable "smtpPassword" {
  type      = string
  sensitive = true
  default   = ""
}

variable "smtpGenericSender" {
  type    = string
  default = ""
}

variable "recaptchaSiteKey" {
  type    = string
  default = ""
}

variable "recaptchaSecretKey" {
  type      = string
  sensitive = true
  default   = ""
}

variable "samlSsoEnabled" {
  type    = string
  default = "false"
}

variable "consoleHideEmailSignup" {
  type    = string
  default = "false"
}

variable "consoleHideEmailLogin" {
  type    = string
  default = "false"
}

variable "github_oauth_endpoint" {
  type    = string
  default = ""
}

variable "github_oauth_id" {
  type    = string
  default = ""
}

variable "github_oauth_secret" {
  type      = string
  sensitive = true
  default   = ""
}

variable "engineEventsSchemaV2" {
  type    = string
  default = "true"
}

variable "engineEventsLegacyWrite" {
  type    = string
  default = "false"
}

resource "pulumi_stack_reference" "cluster" {
  name = "${pulumi.organization}/selfhosted-05-ekscluster/${pulumi.stack}"
}

resource "pulumi_stack_reference" "cluster_svcs" {
  name = "${pulumi.organization}/selfhosted-10-cluster-services/${pulumi.stack}"
}

resource "pulumi_stack_reference" "storage" {
  name = "${pulumi.organization}/selfhosted-15-state-policies-mgmt/${pulumi.stack}"
}

resource "pulumi_stack_reference" "database" {
  name = "${pulumi.organization}/selfhosted-20-database/${pulumi.stack}"
}

resource "pulumi_stack_reference" "insights" {
  name = "${pulumi.organization}/selfhosted-25-insights/${pulumi.stack}"
}

resource "pulumi_stack_reference" "esc" {
  name = "${pulumi.organization}/selfhosted-30-esc/${pulumi.stack}"
}

data "aws_region" "current" {}

data "aws_route53_zone" "zone" {
  name         = var.hostedZoneDomainName
  private_zone = false
}

locals {
  namespace        = "pulumi-service"
  domain           = "${var.hostedZoneDomainSubdomain}.${var.hostedZoneDomainName}"
  api_endpoint     = "api.${local.domain}"
  console_endpoint = "app.${local.domain}"
  db_conn          = pulumi_stack_reference.database.outputs["dbConn"]
  use_local_key    = var.awsKMSKeyArn == ""

  secrets = {
    license-key         = { key = var.licenseKey }
    ag-grid-license-key = { key = var.agGridLicenseKey }
    mysql-db-conn = {
      host     = local.db_conn.host
      endpoint = "${local.db_conn.host}:${local.db_conn.port}"
      username = local.db_conn.username
      password = local.db_conn.password
    }
    smtp-secret = {
      server      = var.smtpServer
      username    = var.smtpUsername
      password    = var.smtpPassword
      fromaddress = var.smtpGenericSender
    }
    recaptcha-secret = {
      secretKey = var.recaptchaSecretKey
      siteKey   = var.recaptchaSiteKey
    }
    opensearch-secrets = {
      username = pulumi_stack_reference.insights.outputs["openSearchUser"]
      password = pulumi_stack_reference.insights.outputs["openSearchPassword"]
      endpoint = pulumi_stack_reference.insights.outputs["openSearchEndpoint"]
    }
    github-secrets = {
      oauthEndpoint = var.github_oauth_endpoint
      oauthId       = var.github_oauth_id
      oauthSecret   = var.github_oauth_secret
    }
    saml-secrets = {
      pubkey     = tls_self_signed_cert.saml.cert_pem
      privatekey = tls_private_key.saml.private_key_pem
    }
    oidc-keys = {
      v1 = jsonencode([{ kid = random_id.oidc["v1"].hex, privateKeyPem = tls_private_key.oidc["v1"].private_key_pem }])
      v2 = jsonencode([{ kid = random_id.oidc["v2"].hex, privateKeyPem = tls_private_key.oidc["v2"].private_key_pem }])
    }
  }

  secret_names = { for k, s in kubernetes_core_v1_secret.app : k => s.metadata.name }

  db_env = [
    { name = "PULUMI_DATABASE_ENDPOINT", valueFrom = { secretKeyRef = { name = local.secret_names["mysql-db-conn"], key = "endpoint" } } },
    { name = "PULUMI_DATABASE_USER_NAME", valueFrom = { secretKeyRef = { name = local.secret_names["mysql-db-conn"], key = "username" } } },
    { name = "PULUMI_DATABASE_USER_PASSWORD", valueFrom = { secretKeyRef = { name = local.secret_names["mysql-db-conn"], key = "password" } } },
  ]

  api_secret_env = [for e in [
    ["PULUMI_LICENSE_KEY", "license-key", "key"],
    ["SAML_CERTIFICATE_PUBLIC_KEY", "saml-secrets", "pubkey"],
    ["SAML_CERTIFICATE_PRIVATE_KEY", "saml-secrets", "privatekey"],
    ["OIDC_KEYS", "oidc-keys", "v1"],
    ["OIDC_KEYS_V2", "oidc-keys", "v2"],
    ["SMTP_SERVER", "smtp-secret", "server"],
    ["SMTP_USERNAME", "smtp-secret", "username"],
    ["SMTP_PASSWORD", "smtp-secret", "password"],
    ["SMTP_GENERIC_SENDER", "smtp-secret", "fromaddress"],
    ["RECAPTCHA_SECRET_KEY", "recaptcha-secret", "secretKey"],
    ["PULUMI_SEARCH_PASSWORD", "opensearch-secrets", "password"],
    ["PULUMI_SEARCH_USER", "opensearch-secrets", "username"],
    ["PULUMI_SEARCH_DOMAIN", "opensearch-secrets", "endpoint"],
  ] : { name = e[0], valueFrom = { secretKeyRef = { name = local.secret_names[e[1]], key = e[2] } } }]

  console_secret_env = [for e in [
    ["RECAPTCHA_SITE_KEY", "recaptcha-secret", "siteKey"],
    ["AG_GRID_LICENSE_KEY", "ag-grid-license-key", "key"],
    ["GITHUB_OAUTH_ENDPOINT", "github-secrets", "oauthEndpoint"],
    ["GITHUB_OAUTH_ID", "github-secrets", "oauthId"],
    ["GITHUB_OAUTH_SECRET", "github-secrets", "oauthSecret"],
  ] : { name = e[0], valueFrom = { secretKeyRef = { name = local.secret_names[e[1]], key = e[2] } } }]

  encryption_env = local.use_local_key ? {
    name  = "PULUMI_LOCAL_KEYS"
    value = "/encryptionservice/pulumilocalkeys"
    } : {
    name  = "PULUMI_KMS_KEY"
    value = var.awsKMSKeyArn
  }
}

provider "kubernetes" {
  kubeconfig         = pulumi_stack_reference.cluster.outputs["kubeconfig"]
  delete_unreachable = true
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
    common_name = local.api_endpoint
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

resource "kubernetes_core_v1_secret" "app" {
  for_each = local.secrets
  metadata = {
    namespace = local.namespace
  }
  string_data = each.value
}

resource "kubernetes_core_v1_secret" "local_keys" {
  count = local.use_local_key ? 1 : 0
  metadata = {
    namespace = local.namespace
    name      = "pulumilocalkeys"
  }
  string_data = {
    pulumilocalkeys = var.encryptionKey
  }
}

resource "kubernetes_apps_v1_deployment" "api" {
  metadata = {
    namespace = local.namespace
    name      = "pulumi-api-deployment"
  }
  spec = {
    selector = { matchLabels = { app = "pulumi-api" } }
    replicas = var.apiReplicas
    template = {
      metadata = { labels = { app = "pulumi-api" } }
      spec = {
        nodeSelector = { "self-hosted-pulumi" = "true" }
        tolerations = [{
          key      = "self-hosted-pulumi"
          operator = "Equal"
          value    = "true"
          effect   = "NoSchedule"
        }]
        topologySpreadConstraints = [{
          maxSkew           = 1
          topologyKey       = "kubernetes.io/hostname"
          whenUnsatisfiable = "ScheduleAnyway"
          labelSelector     = { matchLabels = { app = "pulumi-api" } }
        }]
        initContainers = [{
          name      = "pulumi-migration"
          image     = "pulumi/migrations:${var.imageTag}"
          resources = { requests = { cpu = "128m", memory = "128Mi" } }
          env = [
            { name = "PULUMI_DATABASE_ENDPOINT", valueFrom = { secretKeyRef = { name = local.secret_names["mysql-db-conn"], key = "endpoint" } } },
            { name = "MYSQL_ROOT_USERNAME", valueFrom = { secretKeyRef = { name = local.secret_names["mysql-db-conn"], key = "username" } } },
            { name = "MYSQL_ROOT_PASSWORD", valueFrom = { secretKeyRef = { name = local.secret_names["mysql-db-conn"], key = "password" } } },
            { name = "PULUMI_DATABASE_PING_ENDPOINT", valueFrom = { secretKeyRef = { name = local.secret_names["mysql-db-conn"], key = "host" } } },
            { name = "RUN_MIGRATIONS_EXTERNALLY", value = "true" },
          ]
        }]
        volumes = local.use_local_key ? [{ name = "encryptionservice", secret = { secretName = "pulumilocalkeys" } }] : []
        containers = [{
          name         = "pulumi-api"
          image        = "pulumi/service:${var.imageTag}"
          resources    = { requests = { cpu = "2048m", memory = "1024Mi" } }
          ports        = [{ containerPort = 8080, name = "http" }]
          volumeMounts = local.use_local_key ? [{ name = "encryptionservice", mountPath = "/encryptionservice", readOnly = true }] : []
          env = concat([local.encryption_env], local.db_env, local.api_secret_env, [
            { name = "PULUMI_ENTERPRISE", value = "true" },
            { name = "PULUMI_API_DOMAIN", value = local.api_endpoint },
            { name = "PULUMI_CONSOLE_DOMAIN", value = local.console_endpoint },
            { name = "PULUMI_DATABASE_NAME", value = "pulumi" },
            { name = "AWS_REGION", value = data.aws_region.current.name },
            { name = "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", value = "s3://${pulumi_stack_reference.storage.outputs["policyPacksS3BucketName"]}" },
            { name = "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", value = "s3://${pulumi_stack_reference.storage.outputs["checkpointsS3BucketName"]}" },
            { name = "PULUMI_ENGINE_EVENTS_BLOB_STORAGE_ENDPOINT", value = "s3://${pulumi_stack_reference.storage.outputs["eventsS3BucketName"]}" },
            { name = "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", value = "s3://${pulumi_stack_reference.esc.outputs["escBucketName"]}" },
            { name = "PULUMI_ENGINE_EVENTS_SCHEMA_V2", value = var.engineEventsSchemaV2 },
            { name = "PULUMI_ENGINE_EVENTS_LEGACY_WRITE", value = var.engineEventsLegacyWrite },
          ])
        }]
      }
    }
  }
}

resource "kubernetes_core_v1_service" "api" {
  metadata = {
    namespace = local.namespace
    name      = "pulumi-api-service"
  }
  spec = {
    ports    = [{ port = 80, targetPort = 8080, name = "api" }]
    selector = { app = "pulumi-api" }
  }
}

resource "kubernetes_apps_v1_deployment" "console" {
  metadata = {
    namespace = local.namespace
    name      = "pulumi-console-deployment"
  }
  spec = {
    selector = { matchLabels = { app = "pulumi-console" } }
    replicas = var.consoleReplicas
    template = {
      metadata = { labels = { app = "pulumi-console" } }
      spec = {
        nodeSelector = { "self-hosted-pulumi" = "true" }
        tolerations = [{
          key      = "self-hosted-pulumi"
          operator = "Equal"
          value    = "true"
          effect   = "NoSchedule"
        }]
        topologySpreadConstraints = [{
          maxSkew           = 1
          topologyKey       = "kubernetes.io/hostname"
          whenUnsatisfiable = "ScheduleAnyway"
          labelSelector     = { matchLabels = { app = "pulumi-console" } }
        }]
        containers = [{
          name      = "pulumi-console"
          image     = "pulumi/console:${var.imageTag}"
          resources = { requests = { cpu = "512m", memory = "512Mi" } }
          ports     = [{ containerPort = 3000, name = "http" }]
          env = concat([
            { name = "PULUMI_CONSOLE_DOMAIN", value = local.console_endpoint },
            { name = "PULUMI_HOMEPAGE_DOMAIN", value = local.console_endpoint },
            { name = "SAML_SSO_ENABLED", value = var.samlSsoEnabled },
            { name = "PULUMI_API", value = "https://${local.api_endpoint}" },
            { name = "PULUMI_API_INTERNAL_ENDPOINT", value = "http://${kubernetes_core_v1_service.api.metadata.name}.${local.namespace}:80" },
            { name = "PULUMI_HIDE_EMAIL_LOGIN", value = var.consoleHideEmailLogin },
            { name = "PULUMI_HIDE_EMAIL_SIGNUP", value = var.consoleHideEmailSignup },
          ], local.console_secret_env)
        }]
      }
    }
  }
}

resource "kubernetes_core_v1_service" "console" {
  metadata = {
    namespace = local.namespace
    name      = "pulumi-console-service"
  }
  spec = {
    ports    = [{ port = 80, targetPort = 3000, name = "console" }]
    selector = { app = "pulumi-console" }
  }
}

resource "kubernetes_policy_v1_pod_disruption_budget" "app" {
  for_each = toset(["pulumi-api", "pulumi-console"])
  metadata = {
    namespace = local.namespace
    labels    = { app = each.key }
  }
  spec = {
    maxUnavailable = 1
    selector       = { matchLabels = { app = each.key } }
  }
}

resource "aws_acm_certificate" "cert" {
  domain_name               = "*.${local.domain}"
  subject_alternative_names = [local.domain]
  validation_method         = "DNS"
  key_algorithm             = "EC_secp384r1"
}

resource "aws_route53_record" "cert_validation" {
  name    = tolist(aws_acm_certificate.cert.domain_validation_options)[0].resource_record_name
  records = [tolist(aws_acm_certificate.cert.domain_validation_options)[0].resource_record_value]
  type    = tolist(aws_acm_certificate.cert.domain_validation_options)[0].resource_record_type
  ttl     = 60
  zone_id = data.aws_route53_zone.zone.zone_id
}

resource "aws_acm_certificate_validation" "cert" {
  certificate_arn         = aws_acm_certificate.cert.arn
  validation_record_fqdns = [aws_route53_record.cert_validation.fqdn]
}

locals {
  ingresses = {
    pulumi-api = {
      host        = local.api_endpoint
      service     = kubernetes_core_v1_service.api.metadata.name
      port        = "api"
      healthcheck = { "alb.ingress.kubernetes.io/healthcheck-path" = "/api/status" }
    }
    pulumi-console = {
      host        = local.console_endpoint
      service     = kubernetes_core_v1_service.console.metadata.name
      port        = "console"
      healthcheck = {}
    }
  }
}

resource "kubernetes_networking_v1_ingress" "app" {
  for_each = local.ingresses
  metadata = {
    namespace = local.namespace
    labels    = { app = "pulumi" }
    annotations = merge({
      "kubernetes.io/ingress.class"               = "alb"
      "alb.ingress.kubernetes.io/target-type"     = "ip"
      "alb.ingress.kubernetes.io/scheme"          = "internet-facing"
      "alb.ingress.kubernetes.io/certificate-arn" = aws_acm_certificate_validation.cert.certificate_arn
      "alb.ingress.kubernetes.io/listen-ports"    = "[{\"HTTP\": 80}, {\"HTTPS\": 443}]"
      "alb.ingress.kubernetes.io/ssl-policy"      = "ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09"
      "alb.ingress.kubernetes.io/security-groups" = pulumi_stack_reference.cluster_svcs.outputs["albSecurityGroupId"]
    }, each.value.healthcheck)
  }
  spec = {
    rules = [{
      host = each.value.host
      http = {
        paths = [{
          path     = "/"
          pathType = "Prefix"
          backend = {
            service = {
              name = each.value.service
              port = { name = each.value.port }
            }
          }
        }]
      }
    }]
  }
}

resource "aws_route53_record" "app" {
  for_each = local.ingresses
  zone_id  = data.aws_route53_zone.zone.zone_id
  name     = each.value.host
  type     = "CNAME"
  ttl      = 300
  records  = [kubernetes_networking_v1_ingress.app[each.key].status.loadBalancer.ingress[0].hostname]
}

output "serviceUrl" {
  value = "https://${local.api_endpoint}"
}

output "consoleUrl" {
  value = "https://${local.console_endpoint}"
}
