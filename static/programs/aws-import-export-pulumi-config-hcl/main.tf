# Stack configuration values arrive as variables.
variable "region" {
  type    = string
  default = null
}

variable "apiKey" {
  type      = string
  default   = null
  sensitive = true
}

# Export values as stack outputs.
output "Region" {
  value = var.region
}

output "ApiKey" {
  value     = var.apiKey
  sensitive = true
}
