terraform {
  required_providers {
    kubernetes = {
      source = "pulumi/kubernetes"
    }
  }
}

variable "networkName" {
  type = string
}

variable "subnetworkName" {
  type = string
}

variable "releaseChannel" {
  type    = string
  default = "REGULAR"
}

variable "region" {
  type = string
}

resource "google_container_cluster" "pulumi" {
  name                = "pulumi-selfhosted"
  location            = var.region
  network             = var.networkName
  subnetwork          = var.subnetworkName
  enable_autopilot    = true
  deletion_protection = false

  ip_allocation_policy {}

  release_channel {
    channel = var.releaseChannel
  }

  pulumi {
    protect = true
  }
}

locals {
  cluster_name = google_container_cluster.pulumi.name
  kubeconfig = yamlencode({
    apiVersion = "v1"
    kind       = "Config"
    clusters = [{
      name = local.cluster_name
      cluster = {
        certificate-authority-data = google_container_cluster.pulumi.master_auth[0].cluster_ca_certificate
        server                     = "https://${google_container_cluster.pulumi.endpoint}"
      }
    }]
    contexts = [{
      name    = local.cluster_name
      context = { cluster = local.cluster_name, user = local.cluster_name }
    }]
    current-context = local.cluster_name
    users = [{
      name = local.cluster_name
      user = {
        exec = {
          apiVersion         = "client.authentication.k8s.io/v1beta1"
          command            = "gke-gcloud-auth-plugin"
          provideClusterInfo = true
        }
      }
    }]
  })
}

resource "google_compute_address" "ingress" {
  name         = "pulumi-ingress"
  region       = var.region
  address_type = "EXTERNAL"
}

provider "kubernetes" {
  kubeconfig = local.kubeconfig
}

resource "kubernetes_core_v1_namespace" "ingress" {
  metadata = { name = "ingress-nginx" }
}

resource "kubernetes_helm_sh_v3_release" "ingress_nginx" {
  chart           = "ingress-nginx"
  version         = "4.11.3"
  namespace       = kubernetes_core_v1_namespace.ingress.metadata.name
  repository_opts = { repo = "https://kubernetes.github.io/ingress-nginx" }
  values = {
    controller = {
      replicaCount = 2
      service = {
        externalTrafficPolicy = "Local"
        loadBalancerIP        = google_compute_address.ingress.address
      }
    }
  }
}

output "kubeconfig" {
  value     = local.kubeconfig
  sensitive = true
}

output "ingressAddress" {
  value = google_compute_address.ingress.address
}
