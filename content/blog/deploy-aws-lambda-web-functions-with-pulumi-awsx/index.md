---
title: "Deploy AWS Lambda Web Functions with Pulumi AWSx"
date: 2026-12-10
draft: false
meta_desc: "Deploy Node.js web apps to AWS Lambda Web Functions with Pulumi AWSx using WebFunction and WebFunctionEndpoint for HTTPS, canary routing, and multi-Region."
feature_image: feature.png
authors:
    - cory-hall
tags:
    - aws
    - lambda
    - serverless
    - components
    - features
category: product
schema_type: auto
resource_links:
    - type: registry
      url: /registry/packages/awsx/api-docs/lambda/webfunction/
      text: "WebFunction API docs"
    - type: registry
      url: /registry/packages/awsx/api-docs/lambda/webfunctionendpoint/
      text: "WebFunctionEndpoint API docs"
    - type: github
      url: https://github.com/pulumi/pulumi-awsx
      text: "pulumi/pulumi-awsx on GitHub"
    - type: slack
      url: https://slack.pulumi.com/

social:
    twitter: |
        AWS Lambda Web Functions run standard Node.js HTTP servers on Lambda with multi-concurrent execution, active-CPU billing, and built-in HTTPS endpoints.

        Pulumi AWSx v3.15+ adds WebFunction and WebFunctionEndpoint to deploy them in a few lines of code.
    linkedin: |
        AWS Lambda Web Functions bring a standard HTTP programming model to AWS Lambda: write a normal Node.js HTTP server instead of translating events through adapter layers, with multi-concurrent execution, active-CPU billing, and built-in HTTPS endpoints.

        Starting in Pulumi AWSx v3.15.0, two components — WebFunction and WebFunctionEndpoint — handle the supporting AWS infrastructure for you, from versioned S3 code packaging and CloudWatch logging to immutable revisions, canary traffic splits, and multi-Region endpoints.
    bluesky: |
        Pulumi AWSx v3.15+ now supports AWS Lambda Web Functions with two components: WebFunction and WebFunctionEndpoint.

        Deploy a standard Node.js HTTP server with immutable revisions, canary splits, and multi-Region HTTPS endpoints in a few lines of code.
---

Pulumi [AWSx](/registry/packages/awsx/) v3.15.0 adds `awsx.lambda.WebFunction` and `awsx.lambda.WebFunctionEndpoint`, two [components](/docs/iac/concepts/components/) that deploy [AWS Lambda Web Functions](https://aws.amazon.com/blogs/aws/announcing-aws-lambda-web-functions-for-fast-consistent-web-app-performance-anywhere/) from any Pulumi language.

AWS launched Lambda Web Functions in October 2026 to run standard [Node.js](https://nodejs.org/) HTTP applications on Lambda without event handlers or adapter layers, with multi-concurrent execution per environment, active-CPU billing, and built-in HTTPS endpoints.

<!--more-->

## What AWSx handles for you

AWS Lambda Web Functions introduce three core concepts: a **Web Function** that holds your application configuration, immutable **revisions** for each code or configuration change, and **endpoints** that route HTTPS traffic to published revisions.

AWSx wraps these concepts into two components:

| Component | Purpose |
| --- | --- |
| [`awsx.lambda.WebFunction`](/registry/packages/awsx/api-docs/lambda/webfunction/) | Packages your application archive, creates the Web Function, and publishes its current immutable revision. |
| [`awsx.lambda.WebFunctionEndpoint`](/registry/packages/awsx/api-docs/lambda/webfunctionendpoint/) | Exposes an HTTPS URL (`domainName`) and routes traffic to one or two published revisions, in a single Region or across multiple Regions. |

Instead of wiring up supporting infrastructure by hand, `WebFunction` provisions and configures the pieces your function needs:

- Uploads your code archive to a versioned [Amazon S3](https://aws.amazon.com/s3/) bucket.
- Creates an [Amazon CloudWatch](https://aws.amazon.com/cloudwatch/) log group for the function.
- Provisions an execution role with scoped CloudWatch Logs permissions (or attaches those logging permissions to an existing `executionRoleArn`).
- Publishes a new immutable revision whenever code or revision settings change, while retaining previous revisions so endpoints can split traffic or roll back.
- Retains the CloudWatch log group, AWSx-created execution role, and inline logging policy when you remove the component, so plan to clean up those retained resources when they are no longer needed.

Under the hood, these components use both the [AWS](/registry/packages/aws/) and [AWS Cloud Control](/registry/packages/aws-native/) [providers](/docs/iac/concepts/providers/). Configure both providers for the same AWS account; the AWS Cloud Control provider selects the function's home Region.

## Deploy a web application

Your application can be any standard Node.js HTTP server (such as Node's built-in `http` module, [Express](https://expressjs.com/), or [Next.js](https://nextjs.org/)) that listens on the host and port in `AWS_LAMBDA_HTTP_ENDPOINT`. Package the application and its dependencies in a directory such as `./app`. With the Node.js 24 runtime, Lambda loads `index.js` from the archive root by default (set `AWS_LAMBDA_NODEJS_ENTRYPOINT` in `environmentVariables` to override it).

Lambda Web Functions is available in select AWS Regions (see the [AWS Regional Services List](https://aws.amazon.com/about-aws/global-infrastructure/regional-product-services/)). Before deploying, set both providers to a supported Region:

```bash
pulumi config set aws-native:region us-east-1
pulumi config set aws:region us-east-1
```

In your Pulumi TypeScript program, create a `WebFunction` and attach a `WebFunctionEndpoint`:

```typescript
import * as pulumi from "@pulumi/pulumi";
import * as awsx from "@pulumi/awsx";

const app = new awsx.lambda.WebFunction("app", {
    runtime: awsx.lambda.WebFunctionRuntime.NodeJS24X,
    code: {
        archive: new pulumi.asset.FileArchive("./app"),
    },
    timeoutSeconds: 60,
    maxConcurrencyPerEnvironment: 32,
});

const endpoint = new awsx.lambda.WebFunctionEndpoint("endpoint", {
    functionName: app.functionName,
    authType: awsx.lambda.WebFunctionAuthType.APPLICATION_MANAGED,
    revisions: [{
        revisionId: app.revisionId,
    }],
});

export const url = pulumi.interpolate`https://${endpoint.domainName}`;
export const revisionId = app.revisionId;
```

Run `pulumi up`, and Pulumi outputs the HTTPS URL and current `revisionId` for your application. Note that `endpoint.domainName` returns the bare hostname without the `https://` scheme.

Choosing `WebFunctionAuthType.APPLICATION_MANAGED` makes the URL publicly reachable and leaves authentication to your application. For private or service-to-service endpoints, set `authType` to `WebFunctionAuthType.IAM` so Lambda requires AWS credentials and AWS Identity and Access Management (IAM) permission to invoke the endpoint.

To track the newest Node.js runtime supported by AWSx instead of pinning a version, set `runtime` to `awsx.lambda.WebFunctionRuntime.NODEJS_LATEST` (note that upgrading AWSx can then change the runtime and publish a new revision).

## Beyond the basics

Because `WebFunction` retains previous revisions and separates revision publishing from endpoint routing, `WebFunctionEndpoint` supports progressive traffic shifts and global serving without extra load balancers or routing infrastructure.

### Canary traffic splitting

You can create one endpoint that always serves the newest revision for testing and a production endpoint that splits traffic between a known-good revision and the new revision.

After your first deploy, record the known-good revision in stack [configuration](/docs/iac/concepts/config/), update your application code in `./app`, and run `pulumi up`:

```bash
pulumi config set stableRevisionId $(pulumi stack output revisionId)
```

Using `config.get("stableRevisionId")` lets the stack fall back to a single revision when no rollout is in progress:

```typescript
const config = new pulumi.Config();
const stableRevisionId = config.get("stableRevisionId");

const testEndpoint = new awsx.lambda.WebFunctionEndpoint("test", {
    functionName: app.functionName,
    authType: awsx.lambda.WebFunctionAuthType.APPLICATION_MANAGED,
    revisions: [{
        revisionId: app.revisionId,
    }],
});

const prodEndpoint = new awsx.lambda.WebFunctionEndpoint("production", {
    functionName: app.functionName,
    authType: awsx.lambda.WebFunctionAuthType.APPLICATION_MANAGED,
    revisions: stableRevisionId
        ? [
            { revisionId: stableRevisionId, weight: 90 },
            { revisionId: app.revisionId, weight: 10 },
        ]
        : [{ revisionId: app.revisionId }],
});

export const testUrl = pulumi.interpolate`https://${testEndpoint.domainName}`;
export const prodUrl = pulumi.interpolate`https://${prodEndpoint.domainName}`;
```

When splitting traffic, assign positive whole-number weights that total `100` (each revision ID in the list must be unique, so publish a code or configuration change before splitting). To promote the candidate revision, remove the config value with `pulumi config rm stableRevisionId` and run `pulumi up`; to roll back, route `production` solely to `stableRevisionId`.

### Multi-region endpoints

To serve users from multiple AWS Regions behind a single latency-routed global HTTPS URL, set `endpointType` to `MULTI_REGION` and list one or more additional Regions in `regions` (Lambda automatically includes the function's home Region):

```typescript
const globalEndpoint = new awsx.lambda.WebFunctionEndpoint("global", {
    functionName: app.functionName,
    authType: awsx.lambda.WebFunctionAuthType.APPLICATION_MANAGED,
    endpointType: awsx.lambda.WebFunctionEndpointType.MULTI_REGION,
    regions: ["us-west-2", "eu-west-1"],
    revisions: [{
        revisionId: app.revisionId,
    }],
});

export const globalUrl = pulumi.interpolate`https://${globalEndpoint.domainName}`;
```

If you prefer to manage routing yourself (for example, behind your own DNS or CDN), create an endpoint with `endpointType` set to `PER_REGION` and read its per-Region hostnames from the `regionalDomainNames` output. Note that changing an endpoint's type or serving Regions replaces the endpoint and can change its URLs, so create a second endpoint and cut traffic over before removing the first.

## Get started

`WebFunction` and `WebFunctionEndpoint` are available in AWSx v3.15.0 and later across TypeScript, Python, Go, C#, Java, and YAML.

1. Install or upgrade AWSx in your TypeScript project:

   ```bash
   npm install @pulumi/awsx@latest
   ```

1. Set both AWS providers to a Region where Lambda Web Functions is available:

   ```bash
   pulumi config set aws-native:region us-east-1
   pulumi config set aws:region us-east-1
   ```

1. Deploy your stack with `pulumi up`.

For all configuration options (including Amazon Virtual Private Cloud (VPC) egress connectors and per-endpoint concurrency limits), see the [`WebFunction`](/registry/packages/awsx/api-docs/lambda/webfunction/) and [`WebFunctionEndpoint`](/registry/packages/awsx/api-docs/lambda/webfunctionendpoint/) API docs, and share feedback in the [Pulumi Community Slack](https://slack.pulumi.com/) or on [GitHub](https://github.com/pulumi/pulumi-awsx).
