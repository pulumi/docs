import * as pulumi from "@pulumi/pulumi";
import * as gcp from "@pulumi/gcp";
import * as k8s from "@pulumi/kubernetes";

const config = new pulumi.Config();
const networkName = config.require("networkName");
const subnetworkName = config.require("subnetworkName");
const releaseChannel = config.get("releaseChannel") ?? "REGULAR";
const region = new pulumi.Config("gcp").require("region");

const cluster = new gcp.container.Cluster("pulumi-selfhosted", {
    location: region,
    network: networkName,
    subnetwork: subnetworkName,
    enableAutopilot: true,
    ipAllocationPolicy: {},
    releaseChannel: { channel: releaseChannel },
    deletionProtection: false,
}, { protect: true });

export const kubeconfig = pulumi.secret(pulumi.interpolate`apiVersion: v1
kind: Config
clusters:
- name: ${cluster.name}
  cluster:
    certificate-authority-data: ${cluster.masterAuth.clusterCaCertificate}
    server: https://${cluster.endpoint}
contexts:
- name: ${cluster.name}
  context:
    cluster: ${cluster.name}
    user: ${cluster.name}
current-context: ${cluster.name}
users:
- name: ${cluster.name}
  user:
    exec:
      apiVersion: client.authentication.k8s.io/v1beta1
      command: gke-gcloud-auth-plugin
      provideClusterInfo: true
`);

const ingressIp = new gcp.compute.Address("ingress-ip", {
    region: region,
    addressType: "EXTERNAL",
});

const provider = new k8s.Provider("provider", { kubeconfig });

const ingressNamespace = new k8s.core.v1.Namespace("ingress-nginx", {
    metadata: { name: "ingress-nginx" },
}, { provider });

new k8s.helm.v3.Release("ingress-nginx", {
    chart: "ingress-nginx",
    version: "4.11.3",
    namespace: ingressNamespace.metadata.name,
    repositoryOpts: { repo: "https://kubernetes.github.io/ingress-nginx" },
    values: {
        controller: {
            replicaCount: 2,
            service: {
                externalTrafficPolicy: "Local",
                loadBalancerIP: ingressIp.address,
            },
        },
    },
}, { provider });

export const ingressAddress = ingressIp.address;
