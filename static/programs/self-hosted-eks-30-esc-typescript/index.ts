import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";

const config = new pulumi.Config();
const baseName = config.require("baseName");

const escBucket = new aws.s3.Bucket(`${baseName}-esc`, {}, {
    protect: true,
});

export const escBucketName = escBucket.bucket;
