terraform {
  required_providers {
    aws = {
      source  = "pulumi/aws"
      version = "7.56.0"
    }
    awsx = {
      source  = "pulumi/awsx"
      version = "3.15.0"
    }
    aws-native = {
      source  = "pulumi/aws-native"
      version = "1.89.0"
    }
  }
}

# AWSx provides a VPC with well-architected defaults: subnets, route
# tables, NAT gateways, and an internet gateway, all pre-configured.
resource "awsx_ec2_vpc" "main" {
  nat_gateways = {
    strategy = "Single"
  }
}

# The AWS provider manages the majority of resources.
resource "aws_s3_bucket" "app_data" {}

# The AWS Cloud Control provider is used for a resource available
# through Cloud Control but not yet in the classic AWS provider.
resource "aws-native_applicationsignals_service_level_objective" "api_slo" {
  name = "api-availability-slo"

  sli = {
    sli_metric = {
      metric_type    = "AVAILABILITY"
      operation_name = "GET /api"
      key_attributes = {
        Type        = "Service"
        Name        = "my-service"
        Environment = "production"
      }
    }
    comparison_operator = "GreaterThanOrEqualTo"
    metric_threshold    = 99
  }

  goal = {
    attainment_goal   = 99
    warning_threshold = 99.5
    interval = {
      rolling_interval = {
        duration_unit = "DAY"
        duration      = 30
      }
    }
  }
}

output "vpcId" {
  value = awsx_ec2_vpc.main.vpc_id
}

output "bucketName" {
  value = aws_s3_bucket.app_data.bucket
}

output "sloArn" {
  value = aws-native_applicationsignals_service_level_objective.api_slo.arn
}
