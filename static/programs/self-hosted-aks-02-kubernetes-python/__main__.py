import base64

import pulumi
import pulumi_azure_native as azure
import pulumi_kubernetes as k8s
import pulumi_tls as tls

config = pulumi.Config()
base_name = config.require("baseName")
dns_zone_name = config.require("azureDnsZoneName")
dns_zone_resource_group = config.require("azureDnsZoneResourceGroupName")
kubernetes_version = config.get("kubernetesVersion") or "1.32"
node_count = config.get_int("nodeCount") or 2
node_vm_size = config.get("nodeVmSize") or "Standard_DS3_v2"
subdomain = config.get("subdomain") or "pulumi"

infra = pulumi.StackReference(f"{pulumi.get_organization()}/selfhosted-aks-01-infrastructure/{pulumi.get_stack()}")
resource_group_name = infra.require_output("resourceGroupName")
tags = {"project": pulumi.get_project(), "stack": pulumi.get_stack()}

ssh_key = tls.PrivateKey(f"{base_name}-ssh-key", algorithm="RSA", rsa_bits=4096)

cluster = azure.containerservice.ManagedCluster(f"{base_name}-aks",
    resource_group_name=resource_group_name,
    dns_prefix=base_name,
    kubernetes_version=kubernetes_version,
    node_resource_group=f"{base_name}-aks-nodes-rg",
    enable_rbac=True,
    service_principal_profile={
        "client_id": infra.require_output("adApplicationId"),
        "secret": infra.require_output("adApplicationSecret"),
    },
    aad_profile={
        "managed": True,
        "admin_group_object_ids": [infra.require_output("adGroupId")],
    },
    agent_pool_profiles=[{
        "name": "agentpool",
        "mode": "System",
        "count": node_count,
        "vm_size": node_vm_size,
        "os_type": "Linux",
        "os_disk_size_gb": 30,
        "type": "VirtualMachineScaleSets",
        "vnet_subnet_id": infra.require_output("aksSubnet"),
    }],
    linux_profile={
        "admin_username": "adminpulumi",
        "ssh": {"public_keys": [{"key_data": ssh_key.public_key_openssh}]},
    },
    network_profile={"network_plugin": "azure"},
    oidc_issuer_profile={"enabled": True},
    security_profile={"workload_identity": {"enabled": True}},
    tags=tags,
    opts=pulumi.ResourceOptions(protect=True))

credentials = azure.containerservice.list_managed_cluster_admin_credentials_output(
    resource_group_name=resource_group_name,
    resource_name=cluster.name)
kubeconfig = pulumi.Output.secret(credentials.kubeconfigs[0].value.apply(
    lambda v: base64.b64decode(v).decode()))

public_ip = azure.network.PublicIPAddress(f"{base_name}-ingress-ip",
    resource_group_name=cluster.node_resource_group,
    public_ip_allocation_method="Static",
    sku={"name": "Standard"},
    tags=tags)

provider = k8s.Provider("provider", kubeconfig=kubeconfig, delete_unreachable=True)
k8s_opts = pulumi.ResourceOptions(provider=provider)

ingress_namespace = k8s.core.v1.Namespace("ingress-nginx",
    metadata={"name": "ingress-nginx"}, opts=k8s_opts)

k8s.helm.v3.Release("ingress-nginx",
    chart="ingress-nginx",
    version="4.6.1",
    repository_opts={"repo": "https://kubernetes.github.io/ingress-nginx"},
    namespace=ingress_namespace.metadata.name,
    values={
        "controller": {
            "replicaCount": 2,
            "nodeSelector": {"kubernetes.io/os": "linux"},
            "service": {
                "externalTrafficPolicy": "Local",
                "loadBalancerIP": public_ip.ip_address,
            },
        },
    },
    opts=k8s_opts)

cert_manager_namespace = k8s.core.v1.Namespace("cert-manager",
    metadata={"name": "cert-manager"}, opts=k8s_opts)

k8s.helm.v3.Release("cert-manager",
    name="cert-manager",
    chart="cert-manager",
    version="1.12.1",
    repository_opts={"repo": "https://charts.jetstack.io"},
    namespace=cert_manager_namespace.metadata.name,
    values={
        "installCRDs": True,
        "podLabels": {"azure.workload.identity/use": "true"},
        "serviceAccount": {"labels": {"azure.workload.identity/use": "true"}},
    },
    opts=k8s_opts)

dns_zone = azure.dns.get_zone_output(zone_name=dns_zone_name, resource_group_name=dns_zone_resource_group)

identity = azure.managedidentity.UserAssignedIdentity(f"{base_name}-cert-manager",
    resource_group_name=resource_group_name,
    tags=tags)

azure.authorization.RoleAssignment(f"{base_name}-dns-zone-contributor",
    role_definition_id="/providers/Microsoft.Authorization/roleDefinitions/befefa01-2a29-4197-83a8-272ff33ce314",
    scope=dns_zone.id,
    principal_id=identity.principal_id,
    principal_type="ServicePrincipal")

azure.managedidentity.FederatedIdentityCredential(f"{base_name}-cert-manager",
    resource_group_name=resource_group_name,
    resource_name_=identity.name,
    issuer=cluster.oidc_issuer_profile.apply(lambda p: p.issuer_url),
    subject="system:serviceaccount:cert-manager:cert-manager",
    audiences=["api://AzureADTokenExchange"])

for host in ["api", "app"]:
    azure.dns.RecordSet(f"{base_name}-{host}",
        resource_group_name=dns_zone_resource_group,
        zone_name=dns_zone_name,
        relative_record_set_name=f"{host}.{subdomain}",
        record_type="A",
        ttl=300,
        a_records=[{"ipv4_address": public_ip.ip_address}])

pulumi.export("kubeconfig", kubeconfig)
pulumi.export("ingressIp", public_ip.ip_address)
pulumi.export("managedClientId", identity.client_id)
pulumi.export("azureDnsZone", dns_zone_name)
pulumi.export("azureDnsZoneResourceGroup", dns_zone_resource_group)
pulumi.export("apiDomain", f"api.{subdomain}.{dns_zone_name}")
pulumi.export("consoleDomain", f"app.{subdomain}.{dns_zone_name}")
