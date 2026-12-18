import pulumi
import pulumi_aws as aws

config = pulumi.Config()
base_name = config.require("baseName")

esc_bucket = aws.s3.Bucket(f"{base_name}-esc",
    opts=pulumi.ResourceOptions(protect=True))

pulumi.export("escBucketName", esc_bucket.bucket)
