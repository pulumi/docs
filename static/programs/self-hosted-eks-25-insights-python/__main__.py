import pulumi
import pulumi_kubernetes as k8s

config = pulumi.Config()
base_name = config.require("baseName")
admin_password = config.require_secret("opensearchPassword")

org = pulumi.get_organization()
stack = pulumi.get_stack()
iam = pulumi.StackReference(f"{org}/selfhosted-01-iam/{stack}")
cluster = pulumi.StackReference(f"{org}/selfhosted-05-ekscluster/{stack}")

service_account = iam.require_output("eksServiceRoleName")
opensearch_version = "3.7.0"
repo = {"repo": "https://opensearch-project.github.io/helm-charts/"}

provider = k8s.Provider("k8s-provider", kubeconfig=cluster.require_output("kubeconfig"))
k8s_opts = pulumi.ResourceOptions(provider=provider)

namespace = k8s.core.v1.Namespace(f"{base_name}-opensearch-ns",
    metadata={"name": "pulumi-service"},
    opts=k8s_opts)

common_values = {
    "imageTag": opensearch_version,
    "image": {"tag": opensearch_version},
    "extraEnvs": [{"name": "OPENSEARCH_INITIAL_ADMIN_PASSWORD", "value": admin_password}],
    "rbac": {"serviceAccountName": service_account, "automountServiceAccountToken": True},
    "serviceAccountName": service_account,
}

k8s.helm.v3.Release("opensearch",
    chart="opensearch",
    version=opensearch_version,
    namespace=namespace.metadata.name,
    repository_opts=repo,
    values={
        **common_values,
        "roles": ["master", "ingest", "data", "remote_cluster_client"],
        "replicas": 3,
        "opensearchJavaOpts": "-Xmx1024M -Xms1024M",
        "persistence": {"enabled": False},
        "resources": {
            "requests": {"memory": "2Gi", "cpu": "1000m"},
            "limits": {"memory": "2Gi", "cpu": "1000m"},
        },
        "sysctlInit": {"enabled": True},
    },
    opts=k8s_opts)

k8s.helm.v3.Release("opensearch-dashboards",
    chart="opensearch-dashboards",
    version=opensearch_version,
    namespace=namespace.metadata.name,
    repository_opts=repo,
    values={
        **common_values,
        "replicas": 1,
        "resources": {
            "requests": {"memory": "1Gi", "cpu": "500m"},
            "limits": {"memory": "1Gi", "cpu": "500m"},
        },
        "service": {"type": "NodePort"},
    },
    opts=k8s_opts)

pulumi.export("openSearchEndpoint", "https://opensearch-cluster-master:9200")
pulumi.export("openSearchUser", "admin")
pulumi.export("openSearchPassword", admin_password)
pulumi.export("openSearchNamespaceName", namespace.metadata.name)
