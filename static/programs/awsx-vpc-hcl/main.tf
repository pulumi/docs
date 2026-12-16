terraform {
  required_providers {
    awsx = {
      source  = "pulumi/awsx"
      version = "3.15.0"
    }
  }
}

# Allocate a new VPC with the default settings.
resource "awsx_ec2_vpc" "vpc" {}

# Export a few properties to make them easy to use.
output "vpcId" {
  value = awsx_ec2_vpc.vpc.vpc_id
}

output "publicSubnetIds" {
  value = awsx_ec2_vpc.vpc.public_subnet_ids
}

output "privateSubnetIds" {
  value = awsx_ec2_vpc.vpc.private_subnet_ids
}
