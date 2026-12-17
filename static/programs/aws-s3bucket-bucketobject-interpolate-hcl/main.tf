resource "aws_s3_bucket" "bucket" {}

resource "aws_s3_object" "bucket_object" {
  bucket  = aws_s3_bucket.bucket.id
  key     = "some-file.txt"
  content = "some-content"
}

# String interpolation resolves outputs directly; no concat or interpolate helper is needed.
output "s3Url" {
  value = "s3://${aws_s3_bucket.bucket.bucket}/${aws_s3_object.bucket_object.key}"
}
