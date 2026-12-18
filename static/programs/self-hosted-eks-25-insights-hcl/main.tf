terraform {
  required_providers {
    kubernetes = {
      source = "pulumi/kubernetes"
    }
  }
}

variable "baseName" {
  type = string
}

variable "opensearchPassword" {
  type      = string
  sensitive = true
}

locals {
  opensearch_version = "3.7.0"
  service_account    = pulumi_stack_reference.iam.outputs["eksServiceRoleName"]
  common_values = {
    imageTag   = local.opensearch_version
    image      = { tag = local.opensearch_version }
    extraEnvs  = [{ name = "OPENSEARCH_INITIAL_ADMIN_PASSWORD", value = var.opensearchPassword }]
    rbac       = { serviceAccountName = local.service_account, automountServiceAccountToken = true }
    serviceAccountName = local.service_account
  }
}

resource "pulumi_stack_reference" "iam" {
  name = "${pulumi.organization}/selfhosted-01-iam/${pulumi.stack}"
}

resource "pulumi_stack_reference" "cluster" {
  name = "${pulumi.organization}/selfhosted-05-ekscluster/${pulumi.stack}"
}

provider "kubernetes" {
  kubeconfig = pulumi_stack_reference.cluster.outputs["kubeconfig"]
}

resource "kubernetes_core_v1_namespace" "opensearch" {
  metadata = {
    name = "pulumi-service"
  }
}

resource "kubernetes_helm_sh_v3_release" "opensearch" {
  chart     = "opensearch"
  version   = local.opensearch_version
  namespace = kubernetes_core_v1_namespace.opensearch.metadata.name
  repository_opts = {
    repo = "https://opensearch-project.github.io/helm-charts/"
  }
  values = merge(local.common_values, {
    roles              = ["master", "ingest", "data", "remote_cluster_client"]
    replicas           = 3
    opensearchJavaOpts = "-Xmx1024M -Xms1024M"
    persistence        = { enabled = false }
    resources = {
      requests = { memory = "2Gi", cpu = "1000m" }
      limits   = { memory = "2Gi", cpu = "1000m" }
    }
    sysctlInit = { enabled = true }
  })
}

resource "kubernetes_helm_sh_v3_release" "opensearch_dashboards" {
  chart     = "opensearch-dashboards"
  version   = local.opensearch_version
  namespace = kubernetes_core_v1_namespace.opensearch.metadata.name
  repository_opts = {
    repo = "https://opensearch-project.github.io/helm-charts/"
  }
  values = merge(local.common_values, {
    replicas = 1
    resources = {
      requests = { memory = "1Gi", cpu = "500m" }
      limits   = { memory = "1Gi", cpu = "500m" }
    }
    service = { type = "NodePort" }
  })
}

output "openSearchEndpoint" {
  value = "https://opensearch-cluster-master:9200"
}

output "openSearchUser" {
  value = "admin"
}

output "openSearchPassword" {
  value     = var.opensearchPassword
  sensitive = true
}

output "openSearchNamespaceName" {
  value = kubernetes_core_v1_namespace.opensearch.metadata.name
}
