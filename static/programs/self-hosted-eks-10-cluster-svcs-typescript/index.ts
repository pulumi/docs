import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";
import * as k8s from "@pulumi/kubernetes";

const config = new pulumi.Config();
const baseName = config.require("baseName");

const org = pulumi.getOrganization();
const stack = pulumi.getStack();
const network = new pulumi.StackReference(`${org}/selfhosted-02-networking/${stack}`);
const cluster = new pulumi.StackReference(`${org}/selfhosted-05-ekscluster/${stack}`);

const clusterName = cluster.requireOutput("clusterName") as pulumi.Output<string>;
const vpcId = network.requireOutput("vpcId") as pulumi.Output<string>;
const nodeSecurityGroupId = cluster.requireOutput("nodeSecurityGroupId") as pulumi.Output<string>;

const provider = new k8s.Provider("provider", {
    kubeconfig: cluster.requireOutput("kubeconfig"),
    deleteUnreachable: true,
});

new aws.eks.Addon("coreDns", {
    addonName: "coredns",
    clusterName: clusterName,
    addonVersion: "v1.11.4-eksbuild.2",
});

const albSecurityGroup = new aws.ec2.SecurityGroup(`${baseName}-albSecurityGroup`, {
    vpcId: vpcId,
    revokeRulesOnDelete: true,
    tags: clusterName.apply(name => ({
        Name: `${baseName}-albSecurityGroup`,
        [`kubernetes.io/cluster/${name}`]: "owned",
    })),
});

new aws.ec2.SecurityGroupRule(`${baseName}-nodeAlbIngressRule`, {
    description: "Allow ALBs to communicate with workers",
    type: "ingress",
    fromPort: 0,
    toPort: 65535,
    protocol: "tcp",
    securityGroupId: nodeSecurityGroupId,
    sourceSecurityGroupId: albSecurityGroup.id,
});

new aws.ec2.SecurityGroupRule(`${baseName}-albInternetEgressRule`, {
    description: "Allow external internet access",
    type: "egress",
    fromPort: 0,
    toPort: 0,
    protocol: "-1",
    cidrBlocks: ["0.0.0.0/0"],
    securityGroupId: albSecurityGroup.id,
});

for (const port of [80, 443]) {
    new aws.ec2.SecurityGroupRule(`${baseName}-albInternetIngressRule-${port}`, {
        description: `Allow internet clients to reach the ALBs on port ${port}`,
        type: "ingress",
        fromPort: port,
        toPort: port,
        protocol: "tcp",
        cidrBlocks: ["0.0.0.0/0"],
        securityGroupId: albSecurityGroup.id,
    });
}

const albServiceAccount = new k8s.core.v1.ServiceAccount("albServiceAccount", {
    metadata: {
        name: "aws-load-balancer-controller",
        namespace: "kube-system",
    },
}, {
    provider: provider,
});

new k8s.helm.v3.Release("albhelm", {
    chart: "aws-load-balancer-controller",
    version: "1.10.1",
    namespace: "kube-system",
    repositoryOpts: {
        repo: "https://aws.github.io/eks-charts",
    },
    values: {
        clusterName: clusterName,
        vpcId: vpcId,
        serviceAccount: {
            create: false,
            name: albServiceAccount.metadata.name,
        },
    },
}, {
    provider: provider,
});

export const albSecurityGroupId = albSecurityGroup.id;
