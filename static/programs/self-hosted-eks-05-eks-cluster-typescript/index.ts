import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";
import * as eks from "@pulumi/eks";

const config = new pulumi.Config();
const baseName = config.require("baseName");
const clusterVersion = config.get("clusterVersion") ?? "1.34";
const standardInstanceType = config.get("standardNodeGroupInstanceType") ?? "t3.xlarge";
const pulumiInstanceType = config.get("pulumiNodeGroupInstanceType") ?? "t3.xlarge";

const org = pulumi.getOrganization();
const stack = pulumi.getStack();
const iam = new pulumi.StackReference(`${org}/selfhosted-01-iam/${stack}`);
const network = new pulumi.StackReference(`${org}/selfhosted-02-networking/${stack}`);

const eksServiceRole = aws.iam.Role.get("eksServiceRole", iam.requireOutput("eksServiceRoleName"));
const eksInstanceRole = aws.iam.Role.get("eksInstanceRole", iam.requireOutput("eksInstanceRoleName"));
const privateSubnetIds = network.requireOutput("privateSubnetIds") as pulumi.Output<string[]>;
const tags = { Project: "pulumi-k8s-aws-cluster", Owner: "pulumi" };

const cluster = new eks.Cluster(baseName, {
    name: network.requireOutput("clusterName"),
    authenticationMode: eks.AuthenticationMode.Api,
    serviceRole: eksServiceRole,
    instanceRole: eksInstanceRole,
    vpcId: network.requireOutput("vpcId"),
    publicSubnetIds: network.requireOutput("publicSubnetIds"),
    privateSubnetIds: privateSubnetIds,
    nodeAssociatePublicIpAddress: false,
    skipDefaultNodeGroup: true,
    version: clusterVersion,
    createOidcProvider: false,
    enabledClusterLogTypes: ["api", "audit", "authenticator", "controllerManager", "scheduler"],
    tags: tags,
}, {
    protect: true,
});

const launchTemplate = new aws.ec2.LaunchTemplate(`${baseName}-ng-managed-launch-template`, {
    vpcSecurityGroupIds: [cluster.nodeSecurityGroupId],
    metadataOptions: {
        httpTokens: config.get("httpTokens") ?? "required",
        httpPutResponseHopLimit: config.getNumber("httpPutResponseHopLimit") ?? 2,
    },
});

const launchTemplateSpec = {
    id: launchTemplate.id,
    version: launchTemplate.latestVersion.apply(v => v.toString()),
};

new eks.ManagedNodeGroup(`${baseName}-ng-managed-standard`, {
    cluster: cluster,
    instanceTypes: [standardInstanceType],
    launchTemplate: launchTemplateSpec,
    nodeRoleArn: eksInstanceRole.arn,
    subnetIds: privateSubnetIds,
    scalingConfig: {
        desiredSize: config.getNumber("standardNodeGroupDesiredCapacity") ?? 2,
        minSize: config.getNumber("standardNodeGroupMinSize") ?? 2,
        maxSize: config.getNumber("standardNodeGroupMaxSize") ?? 5,
    },
    tags: tags,
});

new eks.ManagedNodeGroup(`${baseName}-ng-managed-pulumi`, {
    cluster: cluster,
    instanceTypes: [pulumiInstanceType],
    launchTemplate: launchTemplateSpec,
    nodeRoleArn: eksInstanceRole.arn,
    subnetIds: privateSubnetIds,
    scalingConfig: {
        desiredSize: config.getNumber("pulumiNodeGroupDesiredCapacity") ?? 3,
        minSize: config.getNumber("pulumiNodeGroupMinSize") ?? 3,
        maxSize: config.getNumber("pulumiNodeGroupMaxSize") ?? 5,
    },
    labels: { "self-hosted-pulumi": "true" },
    taints: [{ key: "self-hosted-pulumi", value: "true", effect: "NO_SCHEDULE" }],
    tags: tags,
});

export const kubeconfig = pulumi.secret(cluster.kubeconfigJson);
export const clusterName = cluster.eksCluster.name;
export const region = aws.config.region;
export const nodeSecurityGroupId = cluster.nodeSecurityGroupId;
export const nodeGroupInstanceType = pulumiInstanceType;
