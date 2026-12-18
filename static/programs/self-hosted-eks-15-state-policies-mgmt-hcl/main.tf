resource "aws_s3_bucket" "checkpoints" {
  pulumi {
    protect = true
  }
}

resource "aws_s3_bucket" "policypacks" {
  pulumi {
    protect = true
  }
}

resource "aws_s3_bucket" "events" {
  pulumi {
    protect = true
  }
}

output "checkpointsS3BucketName" {
  value = aws_s3_bucket.checkpoints.bucket
}

output "policyPacksS3BucketName" {
  value = aws_s3_bucket.policypacks.bucket
}

output "eventsS3BucketName" {
  value = aws_s3_bucket.events.bucket
}
