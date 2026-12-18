package main

import (
	"github.com/pulumi/pulumi-aws/sdk/v7/go/aws/s3"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		baseName := config.New(ctx, "").Require("baseName")

		escBucket, err := s3.NewBucket(ctx, baseName+"-esc", nil, pulumi.Protect(true))
		if err != nil {
			return err
		}
		ctx.Export("escBucketName", escBucket.Bucket)

		return nil
	})
}
