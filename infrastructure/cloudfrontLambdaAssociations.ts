// Copyright 2016-2021, Pulumi Corporation.  All rights reserved.

import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";
import {
    CloudFrontRequest,
    CloudFrontRequestEvent,
    CloudFrontResponse,
} from "aws-lambda";
import { LambdaEdge } from "./lambdaEdge";
import { getResources } from "@pulumi/aws/resourcegroupstaggingapi/getResources";

// Edge functions must be defined in us-east-1.
const usEast1Provider = new aws.Provider("usEast1", {
    region: aws.Region.USEast1,
});

export function getEdgeRedirectAssociation(): aws.types.input.cloudfront.DistributionDefaultCacheBehaviorLambdaFunctionAssociation {
    const edgeRedirectsLambda = new LambdaEdge("redirects", {
        func: getEdgeRedirectsLambdaCallback(),
        funcDescription: "Lambda function that conditionally redirects based on a path-matching expression.",
    }, { provider: usEast1Provider });

    return {
        includeBody: false,
        lambdaArn: edgeRedirectsLambda.getLambdaEdgeArn(),
        eventType: "origin-request",
    };
}

const aiRedirectAndGoneLambda = new LambdaEdge("ai-redirect-gone", {
    func: getAIRedirectAndGoneLambdaCallback(),
    funcDescription: "Lambda function that redirects /ai to /product/agents/ and returns 410 Gone for /ai/* subpaths.",
}, { provider: usEast1Provider });

export function getAIRedirectAndGoneAssociation(): aws.types.input.cloudfront.DistributionDefaultCacheBehaviorLambdaFunctionAssociation {
    return {
        includeBody: false,
        lambdaArn: aiRedirectAndGoneLambda.getLambdaEdgeArn(),
        eventType: "origin-request",
    };
}

function getEdgeRedirectsLambdaCallback(): aws.lambda.Callback<CloudFrontRequestEvent, CloudFrontRequest | CloudFrontResponse> {
    // https://aws.amazon.com/blogs/networking-and-content-delivery/handling-redirectsedge-part1/
    return (event: CloudFrontRequestEvent, context, callback) => {
        const request = event.Records[0].cf.request;

        // Check for a redirect that matches the request URL.
        const redirect = getRedirect(request.uri);

        // If there isn't one, just return with the original request.
        if (!redirect) {
            callback(null, request);
            return;
        }

        // Return with a redirect.
        const modifiedResponse = {
            status: "301",
            statusDescription: "Moved Permanently",
            headers: {
                "location": [
                    {
                        key: "Location",
                        value: redirect,
                    },
                ],
                "cache-control": [
                    {
                        key: "Cache-Control",
                        value: "max-age=604800", /* one week in seconds */
                    },
                ],
            },
        };
        callback(null, modifiedResponse);
    };
}

function getAIRedirectAndGoneLambdaCallback(): aws.lambda.Callback<CloudFrontRequestEvent, CloudFrontRequest | CloudFrontResponse> {
    return (event: CloudFrontRequestEvent, context, callback) => {
        const request = event.Records[0].cf.request;
        const uri = request.uri;

        // Redirect /ai or /ai/ to /product/agents/.
        if (uri === "/ai" || uri === "/ai/") {
            callback(null, {
                status: "301",
                statusDescription: "Moved Permanently",
                headers: {
                    "location": [{ key: "Location", value: "/product/agents/" }],
                    "cache-control": [{ key: "Cache-Control", value: "max-age=604800" }],
                },
            });
            return;
        }

        // /ai* also matches paths like /ai.md; only /ai/* subpaths are gone.
        if (!uri.startsWith("/ai/")) {
            callback(null, request);
            return;
        }

        // All other /ai/* subpaths return 410 Gone.
        callback(null, {
            status: "410",
            statusDescription: "Gone",
            headers: {
                "cache-control": [{ key: "Cache-Control", value: "max-age=604800" }],
                "content-type": [{ key: "Content-Type", value: "text/plain" }],
            },
        });
    };
}

function getRedirect(uri: string): string | undefined {
    return getRegistryRedirect(uri) || getSDKRedirect(uri) || getResourcesRedirect(uri);
}

function getRegistryRedirect(uri: string): string | undefined {
    return getCloudProvidersRedirect(uri) || getAPIDocsRedirect(uri) || getTutorialsRedirect(uri) || undefined;
}

function getCloudProvidersRedirect(uri: string): string | undefined {

    if (uri.includes("/docs/intro/cloud-providers/azure-classic")) {
        return uri.replace("docs/intro/cloud-providers", "registry/packages")
            .replace("azure-classic", "azure")
            .replace("setup", "installation-configuration");
    }
    if (uri.includes("/docs/intro/cloud-providers/azure")) {
        return uri.replace("docs/intro/cloud-providers", "registry/packages")
            .replace("azure", "azure-native")
            .replace("setup", "installation-configuration");
    }
    if (uri.match(/\/docs\/intro\/cloud-providers/)) {
        return uri.replace("docs/intro/cloud-providers", "registry/packages")
            .replace("packet", "equinix-metal")
            .replace("setup", "installation-configuration");
    }

    if (uri.match(/\/docs\/reference\/clouds/)) {
        return uri.replace("docs/reference/clouds", "registry/packages")
            .replace("packet", "equinix-metal")
            .replace("setup", "installation-configuration");
    }

    return undefined;
}

function getAPIDocsRedirect(uri: string): string | undefined {
    console.log(`getAPIDocsRedirect uri: '${uri}'`);
    console.log(uri.match(/\/docs\/reference\/pkg\/nodejs|python|dotnet|java\//));
    console.log(uri.match(/\/docs\/reference\/pkg\/(nodejs|python|dotnet|java)\//));

    if (uri.match(/\/docs\/reference\/pkg\/nodejs|python|dotnet|java\//)) {
        return undefined;
    }

    const apiDocsPage = uri.match(/\/docs\/reference\/pkg\/([^\/]+)/);
    if (apiDocsPage) {
        const packageName = apiDocsPage[1];

        return uri.replace("docs/reference/pkg", "registry/packages")
            .replace(packageName, `${packageName}/api-docs`);
    }

    return undefined;
}

function getTutorialsRedirect(uri: string): string | undefined {
    const tutorialsPage = uri.match(/\/docs\/(?:reference\/)?tutorials\/([^\/]+)/);

    if (tutorialsPage) {
        const packageName = tutorialsPage[1];

        const isAWSNativeGuide = AWS_NATIVE_TUTORIALS.some((awsNativeGuide) => uri.includes(awsNativeGuide))
        if (isAWSNativeGuide) {
            return uri.replace("docs/tutorials/aws", "registry/packages/aws-native/how-to-guides")
                .replace("docs/reference/tutorials/aws", "registry/packages/aws-native/how-to-guides");
        }

        const isAzureNativeGuide = AZURE_NATIVE_TUTORIALS.some((azureNativeGuide) => uri.includes(azureNativeGuide))
        if (isAzureNativeGuide) {
            return uri.replace("docs/tutorials/azure", "registry/packages/azure-native/how-to-guides")
                .replace("docs/reference/tutorials/azure", "registry/packages/azure-native/how-to-guides");
        }

        return uri.replace("docs/tutorials", "registry/packages")
            .replace("docs/reference/tutorials", "registry/packages")
            .replace("aws-stackreference-architecture", "aws-ts-stackreference-architecture")
            .replace("aws-pern-voting-app", "aws-ts-pern-voting-app")
            .replace("aws-django-voting-app", "aws-py-django-voting-app")
            .replace(packageName, `${packageName}/how-to-guides`);
    }

    return undefined;
}

// getSDKRedirect conditionally redirects based on whether the request URL points
// to an SDK doc that we no longer host.
function getSDKRedirect(uri: string): string | undefined {

    // Redirect docs requests for azure-nextgen to azure-native, matching with or without
    // a trailing slash.
    if (uri.match(/\/docs\/reference\/pkg\/azure-nextgen$|azure-nextgen\//)) {
        return uri.replace("azure-nextgen", "azure-native");
    }

    // Return early if the request doesn't match the prefixes we care about.
    if (!uri.match(/\/docs\/reference\/pkg\/nodejs|python|dotnet\//)) {
        return undefined;
    }
    return nodeSDKRedirect(uri) || pythonSDKRedirect(uri) || dotnetSDKRedirect(uri) || undefined;
}

// redirect /resources/* to /events/* following workshop+event URL rename to capture orphaned links
function getResourcesRedirect(uri: string): string | undefined {
    if (uri.startsWith("/resources/")) {
        return uri.replace("/resources/", "/events/");
    }

    return undefined;
}

function nodeSDKRedirect(uri: string): string | undefined {
    const regex = /^\/docs\/reference\/pkg\/nodejs\/pulumi\/([^\/]+)(?:\/([^\/]+))?/;
    const match = uri.match(regex);
    const exceptions = [
        "pulumi",
        "cloud",
        "policy",
        "awsx",
        "kubernetesx",
        "terraform",
        "esc-sdk",
        "cloud-sdk",
    ];

    if (match && match[1] && !exceptions.includes(match[1])) {
        if (match[2] && !match[2].match(/types|config/)) {
            return `/docs/reference/pkg/${match[1]}/${match[2]}/?language=nodejs`;
        }
        return `/docs/reference/pkg/${match[1]}/?language=nodejs`;
    }

    return undefined;
}

function pythonSDKRedirect(uri: string): string | undefined {
    const regex = /^\/docs\/reference\/pkg\/python\/pulumi_([^\/]+)(?:\/([^\/]+))?/;
    const match = uri.match(regex);
    const exceptions = [
        "pulumi",
        "policy",
        "terraform",
        "esc_sdk",
        "cloud_sdk",
    ];

    if (match && match[1] && !exceptions.includes(match[1])) {
        if (match[2]) {
            return `/docs/reference/pkg/${match[1]}/${match[2]}/?language=python`;
        }
        return `/docs/reference/pkg/${match[1]}/?language=python`;
    }

    return undefined;
}

function dotnetSDKRedirect(uri: string): string | undefined {
    // URI is pre-lowercased by the CloudFront Function on the dotnet/* path.
    const regex = /^\/docs\/reference\/pkg\/dotnet\/pulumi\.([^\/]+)\/pulumi\.\1(?:\.([^\/\.]+))?.*\.html/;
    const match = uri.match(regex);
    const exceptions = [
        "automation",
        "fsharp",
    ];

    if (match && match[1] && !exceptions.includes(match[1])) {
        if (match[2] && !match[2].match(/types|config/)) {
            return `/docs/reference/pkg/${match[1]}/${match[2]}/?language=csharp`;
        }
        return `/docs/reference/pkg/${match[1]}/?language=csharp`;
    }

    return undefined;
}

// These are how-to guides that have the improper package because our template-creating script was not parsing classic-azure or aws-native correctly
const AZURE_NATIVE_TUTORIALS = [
    "azure-cs-aks-cosmos-helm",
    "azure-cs-credential-rotation-one-set",
    "azure-cs-appservice-docker",
    "azure-go-appservice-docker",
    "azure-py-appservice-docker",
    "azure-ts-appservice-docker",
    "azure-cs-appservice",
    "azure-py-appservice",
    "azure-ts-appservice",
    "azure-cs-aci",
    "azure-go-aci",
    "azure-py-aci",
    "azure-ts-aci",
    "azure-cs-cosmosdb-logicapp",
    "azure-py-cosmosdb-logicapp",
    "azure-ts-cosmosdb-logicapp",
    "azure-ts-functions-many",
    "azure-cs-functions",
    "azure-cs-aks-helm",
    "azure-go-aks-helm",
    "azure-py-aks-helm",
    "azure-ts-aks-helm",
    "azure-cs-aks",
    "azure-go-aks",
    "azure-py-aks",
    "azure-ts-aks",
    "azure-cs-synapse",
    "azure-py-synapse",
    "azure-ts-synapse",
    "azure-py-virtual-data-center",
    "azure-cs-call-azure-api",
    "azure-go-call-azure-sdk",
    "azure-py-call-azure-sdk",
    "azure-ts-call-azure-sdk",
    "azure-cs-net5-aks-webapp",
    "azure-ts-webapp-privateendpoint-vnet-injection",
    "azure-ts-functions",
    "azure-py-minecraft-server",
    "azure-cs-aks-multicluster",
    "azure-go-aks-multicluster",
    "azure-py-aks-multicluster",
    "azure-ts-aks-multicluster",
    "azure-cs-static-website",
    "azure-go-static-website",
    "azure-py-static-website",
    "azure-ts-static-website",
    "azure-py-webserver",
    "azure-ts-webserver",
];
const AWS_NATIVE_TUTORIALS = [
    "aws-native-ts-stepfunctions",
    "aws-native-ts-ecs",
    "aws-native-ts-s3-folder",
];
