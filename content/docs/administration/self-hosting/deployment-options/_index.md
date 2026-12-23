---
title_tag: "Self-hosted Deployment Options for Pulumi Cloud"
meta_desc: Self-hosted Pulumi Cloud deployment options for your every day needs.
title: Deployment options
h1: Pulumi Cloud self-hosting deployment options
menu:
  administration:
    parent: administration-self-hosting
    weight: 1
    identifier: administration-security-compliance-self-hosted-deployment-options
aliases:
  - /docs/pulumi-cloud/self-hosted/deployment-options/
  - /docs/administration/self-hosting/pulumi-cloud/deployment-options/
  - /docs/pulumi-cloud/admin/self-hosted/deployment-options/
pulumi_cloud_feature: self-hosting
---
Self-hosted Pulumi Cloud runs as a set of containers: the API, the console, and a migrations container that updates the database schema. You can also run workflow runners, which are optional. The containers are backed by a MySQL database, object storage, and an encryption key, plus OpenSearch if you want to use [Pulumi Discovery](/docs/discovery-governance/).

![Components of self-hosted Pulumi Cloud](/images/docs/administration/self-hosting/self-hosted-components.svg)

For details on each one, see [Components](/docs/administration/self-hosting/components/). Then choose the option that matches where you want to run it.

## Production installs

These guides are reference architectures: examples of how to run Pulumi Cloud on each platform, which you should review and adapt to your own security, networking, and availability requirements before you use them in production.

Each guide deploys Pulumi Cloud with Pulumi itself, using programs available in every Pulumi language. They assume your network, such as a VPC or virtual network, already exists.

| Platform | Compute | Database | Object storage | Guide |
|---|---|---|---|---|
| Amazon EKS | Kubernetes | Aurora MySQL | Amazon S3 | [EKS](/docs/administration/self-hosting/deployment-options/eks-hosted/) |
| Amazon ECS | AWS Fargate | Aurora MySQL | Amazon S3 | [ECS](/docs/administration/self-hosting/deployment-options/ecs-hosted/) |
| Azure AKS | Kubernetes | Azure Database for MySQL | Azure Blob Storage | [AKS](/docs/administration/self-hosting/deployment-options/aks-hosted/) |
| Google GKE | Kubernetes (Autopilot) | Cloud SQL for MySQL | Cloud Storage | [GKE](/docs/administration/self-hosting/deployment-options/gke-hosted/) |
| Your own infrastructure | Any Kubernetes cluster | Your MySQL 8.0 server | Any S3-compatible storage | [Kubernetes](/docs/administration/self-hosting/deployment-options/byo-infra-hosted/) |

## Evaluation and single-host installs

* [Docker Compose](/docs/administration/self-hosting/deployment-options/quickstart-docker-compose/): run everything, including the database, on one machine to try Pulumi Cloud out.
* [Local Docker](/docs/administration/self-hosting/deployment-options/local-docker/): run the containers on a single host against your own database and storage.
