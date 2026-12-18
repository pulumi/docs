import pulumi
import pulumi_gcp as gcp
import pulumi_kubernetes as k8s

config = pulumi.Config()
network_name = config.require("networkName")
subnetwork_name = config.require("subnetworkName")
release_channel = config.get("releaseChannel") or "REGULAR"
region = pulumi.Config("gcp").require("region")

cluster = gcp.container.Cluster(
    "pulumi-selfhosted",
    location=region,
    network=network_name,
    subnetwork=subnetwork_name,
    enable_autopilot=True,
    ip_allocation_policy={},
    release_channel={"channel": release_channel},
    deletion_protection=False,
    opts=pulumi.ResourceOptions(protect=True),
)

kubeconfig = pulumi.Output.secret(pulumi.Output.format(
    """apiVersion: v1
kind: Config
clusters:
- name: {0}
  cluster:
    certificate-authority-data: {1}
    server: https://{2}
contexts:
- name: {0}
  context:
    cluster: {0}
    user: {0}
current-context: {0}
users:
- name: {0}
  user:
    exec:
      apiVersion: client.authentication.k8s.io/v1beta1
      command: gke-gcloud-auth-plugin
      provideClusterInfo: true
""",
    cluster.name,
    cluster.master_auth.cluster_ca_certificate,
    cluster.endpoint,
))

ingress_ip = gcp.compute.Address("ingress-ip", region=region, address_type="EXTERNAL")

provider = k8s.Provider("provider", kubeconfig=kubeconfig)
k8s_opts = pulumi.ResourceOptions(provider=provider)

ingress_namespace = k8s.core.v1.Namespace("ingress-nginx", metadata={"name": "ingress-nginx"}, opts=k8s_opts)

k8s.helm.v3.Release(
    "ingress-nginx",
    chart="ingress-nginx",
    version="4.11.3",
    namespace=ingress_namespace.metadata.name,
    repository_opts={"repo": "https://kubernetes.github.io/ingress-nginx"},
    values={
        "controller": {
            "replicaCount": 2,
            "service": {
                "externalTrafficPolicy": "Local",
                "loadBalancerIP": ingress_ip.address,
            },
        },
    },
    opts=k8s_opts,
)

pulumi.export("kubeconfig", kubeconfig)
pulumi.export("ingressAddress", ingress_ip.address)
