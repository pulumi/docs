variable "eksClusterName" {
  type = string
}

variable "vpcId" {
  type = string
}

variable "publicSubnetIds" {
  type = list(string)
}

variable "privateSubnetIds" {
  type = list(string)
}

output "clusterName" {
  value = var.eksClusterName
}

output "vpcId" {
  value = var.vpcId
}

output "publicSubnetIds" {
  value = var.publicSubnetIds
}

output "privateSubnetIds" {
  value = var.privateSubnetIds
}
