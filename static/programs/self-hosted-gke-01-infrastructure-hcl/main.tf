variable "networkId" {
  type = string
}

variable "dbInstanceType" {
  type    = string
  default = "db-custom-2-7680"
}

variable "dbUser" {
  type    = string
  default = "pulumiadmin"
}

resource "google_storage_bucket" "pulumi" {
  for_each                    = toset(["checkpoints", "policypacks", "esc"])
  name                        = "pulumi-${each.key}-${random_id.suffix.hex}"
  location                    = "US"
  uniform_bucket_level_access = true

  pulumi {
    protect = true
  }
}

resource "random_id" "suffix" {
  byte_length = 4
}

resource "google_service_account" "api" {
  account_id   = "pulumi-selfhosted-api"
  display_name = "Self-hosted Pulumi Cloud API"

  pulumi {
    protect = true
  }
}

resource "google_storage_bucket_iam_member" "api" {
  for_each = google_storage_bucket.pulumi
  bucket   = each.value.name
  role     = "roles/storage.objectAdmin"
  member   = "serviceAccount:${google_service_account.api.email}"
}

resource "google_storage_hmac_key" "api" {
  service_account_email = google_service_account.api.email
}

resource "google_sql_database_instance" "pulumi" {
  database_version    = "MYSQL_8_0"
  deletion_protection = true

  settings {
    tier              = var.dbInstanceType
    availability_type = "REGIONAL"

    ip_configuration {
      ipv4_enabled    = false
      private_network = var.networkId
      ssl_mode        = "ALLOW_UNENCRYPTED_AND_ENCRYPTED"
    }

    backup_configuration {
      enabled            = true
      binary_log_enabled = true
      start_time         = "03:00"
    }
  }

  pulumi {
    protect = true
  }
}

resource "random_password" "db" {
  length  = 20
  special = false
}

resource "google_sql_user" "pulumi" {
  instance = google_sql_database_instance.pulumi.name
  name     = var.dbUser
  host     = "%"
  password = random_password.db.result

  pulumi {
    protect = true
  }
}

resource "google_sql_database" "pulumi" {
  instance = google_sql_database_instance.pulumi.name
  name     = "pulumi"

  pulumi {
    protect = true
  }
}

output "checkpointBucketName" {
  value = google_storage_bucket.pulumi["checkpoints"].name
}

output "policyBucketName" {
  value = google_storage_bucket.pulumi["policypacks"].name
}

output "escBucketName" {
  value = google_storage_bucket.pulumi["esc"].name
}

output "storageAccessKeyId" {
  value = google_storage_hmac_key.api.access_id
}

output "storageSecretAccessKey" {
  value     = google_storage_hmac_key.api.secret
  sensitive = true
}

output "dbHost" {
  value = google_sql_database_instance.pulumi.private_ip_address
}

output "dbLogin" {
  value = google_sql_user.pulumi.name
}

output "dbPassword" {
  value     = random_password.db.result
  sensitive = true
}
