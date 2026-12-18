package main

import (
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")

		var publicSubnetIds, privateSubnetIds []string
		cfg.RequireObject("publicSubnetIds", &publicSubnetIds)
		cfg.RequireObject("privateSubnetIds", &privateSubnetIds)

		ctx.Export("clusterName", pulumi.String(cfg.Require("eksClusterName")))
		ctx.Export("vpcId", pulumi.String(cfg.Require("vpcId")))
		ctx.Export("publicSubnetIds", pulumi.ToStringArray(publicSubnetIds))
		ctx.Export("privateSubnetIds", pulumi.ToStringArray(privateSubnetIds))
		return nil
	})
}
