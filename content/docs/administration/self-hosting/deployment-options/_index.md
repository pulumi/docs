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
Self-hosted Pulumi Cloud runs as two containers, the API and the console, backed by a MySQL database and object storage. Choose the option that matches where you want to run it.

## Production installs

Each of these guides deploys Pulumi Cloud with Pulumi itself, using programs available in every Pulumi language. They assume your network, such as a VPC or virtual network, already exists.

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
