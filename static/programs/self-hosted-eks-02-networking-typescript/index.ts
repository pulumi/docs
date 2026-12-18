import * as pulumi from "@pulumi/pulumi";

const config = new pulumi.Config();

export const clusterName = config.require("eksClusterName");
export const vpcId = config.require("vpcId");
export const publicSubnetIds = config.requireObject<string[]>("publicSubnetIds");
export const privateSubnetIds = config.requireObject<string[]>("privateSubnetIds");
