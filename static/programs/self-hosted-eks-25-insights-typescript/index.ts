import * as pulumi from "@pulumi/pulumi";
import * as k8s from "@pulumi/kubernetes";

const config = new pulumi.Config();
const baseName = config.require("baseName");
const adminPassword = config.requireSecret("opensearchPassword");

const org = pulumi.getOrganization();
const stack = pulumi.getStack();
const iam = new pulumi.StackReference(`${org}/selfhosted-01-iam/${stack}`);
const cluster = new pulumi.StackReference(`${org}/selfhosted-05-ekscluster/${stack}`);

const serviceAccount = iam.requireOutput("eksServiceRoleName");
const openSearchVersion = "3.7.0";

const provider = new k8s.Provider("k8s-provider", {
    kubeconfig: cluster.requireOutput("kubeconfig"),
});

const namespace = new k8s.core.v1.Namespace(`${baseName}-opensearch-ns`, {
    metadata: { name: "pulumi-service" },
}, {
    provider: provider,
});

const commonValues = {
    imageTag: openSearchVersion,
    image: { tag: openSearchVersion },
    extraEnvs: [{ name: "OPENSEARCH_INITIAL_ADMIN_PASSWORD", value: adminPassword }],
    rbac: { serviceAccountName: serviceAccount, automountServiceAccountToken: true },
    serviceAccountName: serviceAccount,
};

new k8s.helm.v3.Release("opensearch", {
    chart: "opensearch",
    version: openSearchVersion,
    namespace: namespace.metadata.name,
    repositoryOpts: { repo: "https://opensearch-project.github.io/helm-charts/" },
    values: {
        ...commonValues,
        roles: ["master", "ingest", "data", "remote_cluster_client"],
        replicas: 3,
        opensearchJavaOpts: "-Xmx1024M -Xms1024M",
        persistence: { enabled: false },
        resources: {
            requests: { memory: "2Gi", cpu: "1000m" },
            limits: { memory: "2Gi", cpu: "1000m" },
        },
        sysctlInit: { enabled: true },
    },
}, {
    provider: provider,
});

new k8s.helm.v3.Release("opensearch-dashboards", {
    chart: "opensearch-dashboards",
    version: openSearchVersion,
    namespace: namespace.metadata.name,
    repositoryOpts: { repo: "https://opensearch-project.github.io/helm-charts/" },
    values: {
        ...commonValues,
        replicas: 1,
        resources: {
            requests: { memory: "1Gi", cpu: "500m" },
            limits: { memory: "1Gi", cpu: "500m" },
        },
        service: { type: "NodePort" },
    },
}, {
    provider: provider,
});

export const openSearchEndpoint = "https://opensearch-cluster-master:9200";
export const openSearchUser = "admin";
export const openSearchPassword = adminPassword;
export const openSearchNamespaceName = namespace.metadata.name;
