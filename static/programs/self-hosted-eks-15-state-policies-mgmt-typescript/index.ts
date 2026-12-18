import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";

const config = new pulumi.Config();
const baseName = config.require("baseName");

const checkpointsBucket = new aws.s3.Bucket(`${baseName}-checkpoints`, {}, {
    protect: true,
});

const policyPacksBucket = new aws.s3.Bucket(`${baseName}-policypacks`, {}, {
    protect: true,
});

const eventsBucket = new aws.s3.Bucket(`${baseName}-events`, {}, {
    protect: true,
});

export const checkpointsS3BucketName = checkpointsBucket.bucket;
export const policyPacksS3BucketName = policyPacksBucket.bucket;
export const eventsS3BucketName = eventsBucket.bucket;
