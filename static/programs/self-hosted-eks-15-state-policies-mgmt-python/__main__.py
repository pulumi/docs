import pulumi
import pulumi_aws as aws

config = pulumi.Config()
base_name = config.require("baseName")

checkpoints_bucket = aws.s3.Bucket(f"{base_name}-checkpoints",
    opts=pulumi.ResourceOptions(protect=True))

policypacks_bucket = aws.s3.Bucket(f"{base_name}-policypacks",
    opts=pulumi.ResourceOptions(protect=True))

events_bucket = aws.s3.Bucket(f"{base_name}-events",
    opts=pulumi.ResourceOptions(protect=True))

pulumi.export("checkpointsS3BucketName", checkpoints_bucket.bucket)
pulumi.export("policyPacksS3BucketName", policypacks_bucket.bucket)
pulumi.export("eventsS3BucketName", events_bucket.bucket)
