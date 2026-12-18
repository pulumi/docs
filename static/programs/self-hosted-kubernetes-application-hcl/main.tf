variable "kubeconfig" {
  type = string
  sensitive = true
}

variable "dbHost" {
  type = string
}

variable "dbLogin" {
  type = string
}

variable "dbPassword" {
  type = string
  sensitive = true
}

variable "storageEndpoint" {
  type = string
}

variable "storageAccessKeyId" {
  type = string
}

variable "storageSecretAccessKey" {
  type = string
  sensitive = true
}

variable "checkpointBucketName" {
  type = string
}

variable "policyBucketName" {
  type = string
}

variable "escBucketName" {
  type = string
}

terraform {
  required_providers {
    kubernetes = {
      source = "pulumi/kubernetes"
    }
  }
}

variable "imageTag" {
  type = string
}

variable "apiDomain" {
  type = string
}

variable "consoleDomain" {
  type = string
}

variable "tlsCert" {
  type      = string
  sensitive = true
}

variable "tlsKey" {
  type      = string
  sensitive = true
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

variable "smtpFromAddress" {
  type    = string
  default = "message@pulumi.com"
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

variable "ingressAllowList" {
  type    = string
  default = ""
}

variable "engineEventsSchemaV2" {
  type    = string
  default = "true"
}

variable "engineEventsLegacyWrite" {
  type    = string
  default = "false"
}

locals {
  infra = {
    dbHost                 = var.dbHost
    dbLogin                = var.dbLogin
    dbPassword             = var.dbPassword
    storageAccessKeyId     = var.storageAccessKeyId
    storageSecretAccessKey = var.storageSecretAccessKey
    checkpointBucketName   = var.checkpointBucketName
    policyBucketName       = var.policyBucketName
    escBucketName          = var.escBucketName
  }
  api_domain     = var.apiDomain
  console_domain = var.consoleDomain
  namespace      = kubernetes_core_v1_namespace.pulumi.metadata.name

  secrets = {
    license-key         = { key = var.licenseKey }
    ag-grid-license-key = { key = var.agGridLicenseKey }
    mysql-db-conn = {
      endpoint = "${local.infra["dbHost"]}:3306"
      host     = local.infra["dbHost"]
      username = local.infra["dbLogin"]
      password = local.infra["dbPassword"]
    }
    storage = {
      accessKeyId     = local.infra["storageAccessKeyId"]
      secretAccessKey = local.infra["storageSecretAccessKey"]
    }
    smtp-secret = {
      server      = var.smtpServer
      username    = var.smtpUsername
      password    = var.smtpPassword
      fromaddress = var.smtpFromAddress
    }
    recaptcha-secret = {
      secretKey = var.recaptchaSecretKey
      siteKey   = var.recaptchaSiteKey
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
  from_secret  = { for e in [
    ["PULUMI_LICENSE_KEY", "license-key", "key"],
    ["PULUMI_DATABASE_ENDPOINT", "mysql-db-conn", "endpoint"],
    ["PULUMI_DATABASE_USER_NAME", "mysql-db-conn", "username"],
    ["PULUMI_DATABASE_USER_PASSWORD", "mysql-db-conn", "password"],
    ["MYSQL_ROOT_USERNAME", "mysql-db-conn", "username"],
    ["MYSQL_ROOT_PASSWORD", "mysql-db-conn", "password"],
    ["PULUMI_DATABASE_PING_ENDPOINT", "mysql-db-conn", "host"],
    ["SAML_CERTIFICATE_PUBLIC_KEY", "saml-secrets", "pubkey"],
    ["SAML_CERTIFICATE_PRIVATE_KEY", "saml-secrets", "privatekey"],
    ["OIDC_KEYS", "oidc-keys", "v1"],
    ["OIDC_KEYS_V2", "oidc-keys", "v2"],
    ["AWS_ACCESS_KEY_ID", "storage", "accessKeyId"],
    ["AWS_SECRET_ACCESS_KEY", "storage", "secretAccessKey"],
    ["SMTP_SERVER", "smtp-secret", "server"],
    ["SMTP_USERNAME", "smtp-secret", "username"],
    ["SMTP_PASSWORD", "smtp-secret", "password"],
    ["SMTP_GENERIC_SENDER", "smtp-secret", "fromaddress"],
    ["RECAPTCHA_SECRET_KEY", "recaptcha-secret", "secretKey"],
    ["RECAPTCHA_SITE_KEY", "recaptcha-secret", "siteKey"],
    ["AG_GRID_LICENSE_KEY", "ag-grid-license-key", "key"],
  ] : e[0] => { name = e[0], valueFrom = { secretKeyRef = { name = local.secret_names[e[1]], key = e[2] } } } }

  migration_env = [for n in ["PULUMI_DATABASE_ENDPOINT", "MYSQL_ROOT_USERNAME", "MYSQL_ROOT_PASSWORD", "PULUMI_DATABASE_PING_ENDPOINT"] : local.from_secret[n]]
  api_secret_env = [for n in [
    "PULUMI_LICENSE_KEY", "PULUMI_DATABASE_ENDPOINT", "PULUMI_DATABASE_USER_NAME", "PULUMI_DATABASE_USER_PASSWORD",
    "SAML_CERTIFICATE_PUBLIC_KEY", "SAML_CERTIFICATE_PRIVATE_KEY", "OIDC_KEYS", "OIDC_KEYS_V2",
    "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "SMTP_SERVER", "SMTP_USERNAME", "SMTP_PASSWORD",
    "SMTP_GENERIC_SENDER", "RECAPTCHA_SECRET_KEY",
  ] : local.from_secret[n]]

  bucket_url = { for k in ["checkpointBucketName", "policyBucketName", "escBucketName"] :
  k => "s3://${local.infra[k]}?endpoint=${var.storageEndpoint}&s3ForcePathStyle=true" }

  ingress_annotations = merge(
    { "nginx.ingress.kubernetes.io/proxy-body-size" = "50m" },
    var.ingressAllowList == "" ? {} : { "nginx.ingress.kubernetes.io/whitelist-source-range" = var.ingressAllowList },
  )
}

provider "kubernetes" {
  kubeconfig         = var.kubeconfig
  delete_unreachable = true
}

resource "kubernetes_core_v1_namespace" "pulumi" {
  metadata = { name = "pulumi-service" }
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
    common_name = local.api_domain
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

resource "kubernetes_core_v1_secret" "tls" {
  metadata = { namespace = local.namespace }
  type     = "kubernetes.io/tls"
  string_data = {
    "tls.crt" = var.tlsCert
    "tls.key" = var.tlsKey
  }
}

resource "random_string" "local_key" {
  length  = 32
  special = false

  pulumi {
    protect = true
  }
}

resource "kubernetes_core_v1_secret" "local_keys" {
  metadata = {
    namespace = local.namespace
    name      = "pulumilocalkeys"
  }
  string_data = { pulumilocalkeys = random_string.local_key.result }
}

resource "kubernetes_core_v1_secret" "app" {
  for_each    = local.secrets
  metadata    = { namespace = local.namespace }
  string_data = each.value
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
        initContainers = [{
          name      = "pulumi-migration"
          image     = "pulumi/migrations:${var.imageTag}"
          resources = { requests = { cpu = "128m", memory = "128Mi" } }
          env       = concat(local.migration_env, [{ name = "RUN_MIGRATIONS_EXTERNALLY", value = "true" }])
        }]
        containers = [{
          name      = "pulumi-api"
          image     = "pulumi/service:${var.imageTag}"
          resources = { requests = { cpu = "2048m", memory = "1024Mi" } }
          ports     = [{ containerPort = 8080, name = "http" }]
          volumeMounts = [{
            name      = "local-keys"
            mountPath = "/encryptionservice"
            readOnly  = true
          }]
          env = concat(local.api_secret_env, [
            { name = "PULUMI_ENTERPRISE", value = "true" },
            { name = "PULUMI_API_DOMAIN", value = local.api_domain },
            { name = "PULUMI_CONSOLE_DOMAIN", value = local.console_domain },
            { name = "PULUMI_DATABASE_NAME", value = "pulumi" },
            { name = "PULUMI_LOCAL_KEYS", value = "/encryptionservice/pulumilocalkeys" },
            { name = "AWS_REGION", value = "us-east-1" },
            { name = "PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT", value = local.bucket_url["checkpointBucketName"] },
            { name = "PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT", value = local.bucket_url["policyBucketName"] },
            { name = "PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT", value = local.bucket_url["escBucketName"] },
            { name = "PULUMI_ENGINE_EVENTS_SCHEMA_V2", value = var.engineEventsSchemaV2 },
            { name = "PULUMI_ENGINE_EVENTS_LEGACY_WRITE", value = var.engineEventsLegacyWrite },
          ])
        }]
        volumes = [{
          name   = "local-keys"
          secret = { secretName = kubernetes_core_v1_secret.local_keys.metadata.name }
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
    ports    = [{ port = 80, targetPort = 8080, name = "http" }]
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
        containers = [{
          name      = "pulumi-console"
          image     = "pulumi/console:${var.imageTag}"
          resources = { requests = { cpu = "1024m", memory = "512Mi" } }
          ports     = [{ containerPort = 3000, name = "http" }]
          env = [
            { name = "PULUMI_CONSOLE_DOMAIN", value = local.console_domain },
            { name = "PULUMI_HOMEPAGE_DOMAIN", value = local.console_domain },
            { name = "SAML_SSO_ENABLED", value = var.samlSsoEnabled },
            { name = "PULUMI_API", value = "https://${local.api_domain}" },
            { name = "PULUMI_API_INTERNAL_ENDPOINT", value = "http://${kubernetes_core_v1_service.api.metadata.name}.${local.namespace}:80" },
            local.from_secret["RECAPTCHA_SITE_KEY"],
            local.from_secret["AG_GRID_LICENSE_KEY"],
          ]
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
    ports    = [{ port = 80, targetPort = 3000, name = "http" }]
    selector = { app = "pulumi-console" }
  }
}

resource "kubernetes_networking_v1_ingress" "pulumi" {
  metadata = {
    namespace   = local.namespace
    name        = "pulumi-service-ingress"
    annotations = local.ingress_annotations
  }
  spec = {
    ingressClassName = "nginx"
    tls              = [{ hosts = [local.api_domain, local.console_domain], secretName = kubernetes_core_v1_secret.tls.metadata.name }]
    rules = [for r in [
      { host = local.api_domain, service = kubernetes_core_v1_service.api.metadata.name },
      { host = local.console_domain, service = kubernetes_core_v1_service.console.metadata.name },
      ] : {
      host = r.host
      http = {
        paths = [{
          path     = "/"
          pathType = "Prefix"
          backend  = { service = { name = r.service, port = { name = "http" } } }
        }]
      }
    }]
  }
}

output "serviceUrl" {
  value = "https://${local.api_domain}"
}

output "consoleUrl" {
  value = "https://${local.console_domain}"
}
