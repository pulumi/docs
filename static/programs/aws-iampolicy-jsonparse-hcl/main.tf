locals {
  json_iam_policy = <<-EOT
    {
      "Version": "2012-10-17",
      "Statement": [
        {
          "Sid": "VisualEditor0",
          "Effect": "Allow",
          "Action": [
            "s3:ListAllMyBuckets",
            "s3:GetBucketLocation"
          ],
          "Resource": "*"
        },
        {
          "Sid": "VisualEditor1",
          "Effect": "Allow",
          "Action": "s3:*",
          "Resource": "arn:aws:s3:::my-bucket"
        }
      ]
    }
  EOT

  # Parse the string and empty the policy's Statement list.
  policy_with_no_statements = merge(jsondecode(local.json_iam_policy), { Statement = [] })
}

output "policy" {
  value = local.policy_with_no_statements
}
