package main

import (
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/s3"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		baseName := config.New(ctx, "").Require("baseName")

		checkpointsBucket, err := s3.NewBucket(ctx, baseName+"-checkpoints", nil, pulumi.Protect(true))
		if err != nil {
			return err
		}
		ctx.Export("checkpointsS3BucketName", checkpointsBucket.Bucket)

		policypacksBucket, err := s3.NewBucket(ctx, baseName+"-policypacks", nil, pulumi.Protect(true))
		if err != nil {
			return err
		}
		ctx.Export("policyPacksS3BucketName", policypacksBucket.Bucket)

		eventsBucket, err := s3.NewBucket(ctx, baseName+"-events", nil, pulumi.Protect(true))
		if err != nil {
			return err
		}
		ctx.Export("eventsS3BucketName", eventsBucket.Bucket)

		return nil
	})
}
