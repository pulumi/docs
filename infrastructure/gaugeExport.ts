// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

import * as aws from "@pulumi/aws";
import * as pulumi from "@pulumi/pulumi";

import { gaugeExportHandler } from "./gauge-export/handler";
import { CLOUDFRONT_FIELDS } from "./gauge-export/records";

// GaugeExport sends the CDN's access logs to Gauge (AI traffic analytics):
//
//   CloudFront standard logging (v2) --json--> CloudWatch log group
//       --subscription filter--> Lambda --NDJSON POST--> Gauge
//
// Gauge has no CloudFront integration, only a manual HTTPS endpoint. That
// endpoint does not speak the Firehose HTTP-endpoint protocol, and CloudFront
// cannot rename log fields, so a Lambda does the mapping and the delivery. See
// gauge-export/handler.ts and gauge-export/records.ts.
export interface GaugeExportArgs {
    // The CloudFront-created log delivery source of the distribution.
    deliverySourceName: pulumi.Input<string>;

    // The endpoint URL and bearer secret that Gauge shows under
    // Settings > Integrations > AI Traffic (manual). Both are secret stack
    // config values.
    endpointUrl: pulumi.Input<string>;
    bearerSecret: pulumi.Input<string>;
}

// The CloudWatch Logs delivery API for CloudFront exists only in us-east-1.
// The log group, the subscription filter, and the function sit there with it.
const REGION = "us-east-1";

export class GaugeExport extends pulumi.ComponentResource {
    constructor(name: string, args: GaugeExportArgs, opts?: pulumi.ComponentResourceOptions) {
        super("www-pulumi:infrastructure:GaugeExport", name, undefined, opts);

        const stackName = `${name}-${pulumi.getStack()}`;
        const accountId = aws.getCallerIdentityOutput({}, { parent: this }).accountId;

        // A relay only: the Parquet copy in the website logs bucket is the
        // record, so these logs are kept for the minimum retention.
        const accessLogGroup = new aws.cloudwatch.LogGroup(
            `${name}-access-logs`,
            {
                region: REGION,
                // CloudFront accepts only [\w-] in the log group name.
                name: `cloudfront-${stackName}`,
                retentionInDays: 1,
            },
            { parent: this },
        );

        // Lets the log delivery service write to the group. AWS adds this by
        // itself only when the deploying identity has logs:PutResourcePolicy.
        const deliveryWritePolicy = new aws.cloudwatch.LogResourcePolicy(
            `${name}-delivery-write`,
            {
                region: REGION,
                policyName: `${stackName}-delivery-write`,
                policyDocument: pulumi.jsonStringify({
                    Version: "2012-10-17",
                    Statement: [
                        {
                            Sid: "AWSLogDeliveryWrite",
                            Effect: "Allow",
                            Principal: { Service: "delivery.logs.amazonaws.com" },
                            Action: ["logs:CreateLogStream", "logs:PutLogEvents"],
                            Resource: pulumi.interpolate`${accessLogGroup.arn}:log-stream:*`,
                            Condition: {
                                StringEquals: { "aws:SourceAccount": accountId },
                                ArnLike: { "aws:SourceArn": pulumi.interpolate`arn:aws:logs:${REGION}:${accountId}:*` },
                            },
                        },
                    ],
                }),
            },
            { parent: this },
        );

        const deliveryDestination = new aws.cloudwatch.LogDeliveryDestination(
            `${name}-delivery-destination`,
            {
                region: REGION,
                name: stackName,
                outputFormat: "json",
                deliveryDestinationConfiguration: {
                    destinationResourceArn: accessLogGroup.arn,
                },
            },
            { parent: this, dependsOn: [deliveryWritePolicy] },
        );

        const delivery = new aws.cloudwatch.LogDelivery(
            `${name}-delivery`,
            {
                region: REGION,
                deliverySourceName: args.deliverySourceName,
                deliveryDestinationArn: deliveryDestination.arn,
                recordFields: CLOUDFRONT_FIELDS,
            },
            { parent: this },
        );

        const role = new aws.iam.Role(
            `${name}-role`,
            {
                assumeRolePolicy: {
                    Version: "2012-10-17",
                    Statement: [
                        {
                            Effect: "Allow",
                            Action: "sts:AssumeRole",
                            Principal: {
                                Service: "lambda.amazonaws.com",
                            },
                        },
                    ],
                },
            },
            { parent: this },
        );

        // The function logs errors only, never the records it forwards.
        const functionLogGroup = new aws.cloudwatch.LogGroup(
            `${name}-function-logs`,
            {
                region: REGION,
                name: `/aws/lambda/${stackName}`,
                retentionInDays: 30,
            },
            { parent: this },
        );

        const rolePolicy = new aws.iam.RolePolicy(
            `${name}-cloudwatch-policy`,
            {
                role,
                policy: {
                    Version: "2012-10-17",
                    Statement: [
                        {
                            Effect: "Allow",
                            Action: [
                                "logs:CreateLogStream",
                                "logs:PutLogEvents",
                            ],
                            Resource: pulumi.interpolate`${functionLogGroup.arn}:*`,
                        },
                    ],
                },
            },
            { parent: this },
        );

        const func = new aws.lambda.CallbackFunction(
            `${name}-handler`,
            {
                region: REGION,
                name: stackName,
                callback: gaugeExportHandler,
                description: "Forwards CloudFront access logs to Gauge AI Traffic.",
                memorySize: 256,
                timeout: 30,
                role,
                runtime: aws.lambda.Runtime.NodeJS22dX,
                environment: {
                    variables: {
                        GAUGE_ENDPOINT_URL: args.endpointUrl,
                        GAUGE_BEARER_SECRET: args.bearerSecret,
                    },
                },
            },
            { parent: this, dependsOn: [functionLogGroup, rolePolicy] },
        );

        const invokePermission = new aws.lambda.Permission(
            `${name}-invoke-permission`,
            {
                region: REGION,
                action: "lambda:InvokeFunction",
                function: func,
                principal: "logs.amazonaws.com",
                sourceArn: pulumi.interpolate`${accessLogGroup.arn}:*`,
                sourceAccount: accountId,
            },
            { parent: this },
        );

        new aws.cloudwatch.LogSubscriptionFilter(
            `${name}-subscription`,
            {
                region: REGION,
                name: stackName,
                logGroup: accessLogGroup.name,
                // An empty pattern matches every log event.
                filterPattern: "",
                destinationArn: func.arn,
            },
            { parent: this, dependsOn: [invokePermission, delivery] },
        );

        super.registerOutputs({});
    }
}
