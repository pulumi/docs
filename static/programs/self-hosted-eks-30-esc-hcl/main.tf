resource "aws_s3_bucket" "esc" {
  pulumi {
    protect = true
  }
}

output "escBucketName" {
  value = aws_s3_bucket.esc.bucket
}
