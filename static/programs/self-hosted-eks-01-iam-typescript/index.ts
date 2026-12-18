import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";
import * as fs from "fs";

const config = new pulumi.Config();
const baseName = config.require("baseName");

const eksServiceRole = new aws.iam.Role(`${baseName}-eksRole`, {
    description: "Allows EKS to manage clusters on your behalf.",
    assumeRolePolicy: aws.iam.assumeRolePolicyForPrincipal({ Service: "eks.amazonaws.com" }),
});

new aws.iam.RolePolicyAttachment(`${baseName}-eksClusterPolicy`, {
    role: eksServiceRole.name,
    policyArn: "arn:aws:iam::aws:policy/AmazonEKSClusterPolicy",
});

const eksInstanceRole = new aws.iam.Role(`${baseName}-instanceRole`, {
    assumeRolePolicy: aws.iam.assumeRolePolicyForPrincipal({ Service: "ec2.amazonaws.com" }),
});

const instancePolicyArns = [
    "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
    "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
    "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",
    "arn:aws:iam::aws:policy/AmazonS3FullAccess",
];
instancePolicyArns.forEach((policyArn, i) => {
    new aws.iam.RolePolicyAttachment(`${baseName}-instancePolicy-${i}`, {
        role: eksInstanceRole.name,
        policyArn: policyArn,
    });
});

const albControllerPolicy = new aws.iam.Policy(`${baseName}-albControllerPolicy`, {
    policy: fs.readFileSync("alb-controller-policy.json", "utf-8"),
});

new aws.iam.RolePolicyAttachment(`${baseName}-albControllerPolicy`, {
    role: eksInstanceRole.name,
    policyArn: albControllerPolicy.arn,
});

const opensearchPolicy = new aws.iam.Policy(`${baseName}-opensearchPolicy`, {
    policy: JSON.stringify({
        Version: "2012-10-17",
        Statement: [{ Action: ["es:*"], Effect: "Allow", Resource: "*" }],
    }),
});

new aws.iam.RolePolicyAttachment(`${baseName}-opensearchPolicy`, {
    role: eksInstanceRole.name,
    policyArn: opensearchPolicy.arn,
});

const databaseMonitoringRole = new aws.iam.Role(`${baseName}-databaseMonitoringRole`, {
    assumeRolePolicy: aws.iam.assumeRolePolicyForPrincipal({ Service: "monitoring.rds.amazonaws.com" }),
});

new aws.iam.RolePolicyAttachment(`${baseName}-databaseMonitoringPolicy`, {
    role: databaseMonitoringRole.name,
    policyArn: "arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole",
});

export const eksServiceRoleName = eksServiceRole.name;
export const eksServiceRoleArn = eksServiceRole.arn;
export const eksInstanceRoleName = eksInstanceRole.name;
export const eksInstanceRoleArn = eksInstanceRole.arn;
export const databaseMonitoringRoleArn = databaseMonitoringRole.arn;
