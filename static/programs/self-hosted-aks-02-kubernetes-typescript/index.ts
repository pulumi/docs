import * as pulumi from "@pulumi/pulumi";
import * as azure from "@pulumi/azure-native";
import * as k8s from "@pulumi/kubernetes";
import * as tls from "@pulumi/tls";

const config = new pulumi.Config();
const baseName = config.require("baseName");
const azureDnsZoneName = config.require("azureDnsZoneName");
const azureDnsZoneResourceGroupName = config.require("azureDnsZoneResourceGroupName");
const kubernetesVersion = config.get("kubernetesVersion") ?? "1.32";
const nodeCount = config.getNumber("nodeCount") ?? 2;
const nodeVmSize = config.get("nodeVmSize") ?? "Standard_DS3_v2";
const subdomain = config.get("subdomain") ?? "pulumi";

const infra = new pulumi.StackReference(`${pulumi.getOrganization()}/selfhosted-aks-01-infrastructure/${pulumi.getStack()}`);
const resourceGroupName = infra.requireOutput("resourceGroupName").apply(v => v as string);
const tags = { project: pulumi.getProject(), stack: pulumi.getStack() };

const sshKey = new tls.PrivateKey(`${baseName}-ssh-key`, {
    algorithm: "RSA",
    rsaBits: 4096,
});

const cluster = new azure.containerservice.ManagedCluster(`${baseName}-aks`, {
    resourceGroupName,
    dnsPrefix: baseName,
    kubernetesVersion,
    nodeResourceGroup: `${baseName}-aks-nodes-rg`,
    enableRBAC: true,
    servicePrincipalProfile: {
        clientId: infra.requireOutput("adApplicationId").apply(v => v as string),
        secret: infra.requireOutput("adApplicationSecret").apply(v => v as string),
    },
    aadProfile: {
        managed: true,
        adminGroupObjectIDs: [infra.requireOutput("adGroupId").apply(v => v as string)],
    },
    agentPoolProfiles: [{
        name: "agentpool",
        mode: "System",
        count: nodeCount,
        vmSize: nodeVmSize,
        osType: "Linux",
        osDiskSizeGB: 30,
        type: "VirtualMachineScaleSets",
        vnetSubnetID: infra.requireOutput("aksSubnet").apply(v => v as string),
    }],
    linuxProfile: {
        adminUsername: "adminpulumi",
        ssh: { publicKeys: [{ keyData: sshKey.publicKeyOpenssh }] },
    },
    networkProfile: { networkPlugin: "azure" },
    oidcIssuerProfile: { enabled: true },
    securityProfile: { workloadIdentity: { enabled: true } },
    tags,
}, { protect: true });

const credentials = azure.containerservice.listManagedClusterAdminCredentialsOutput({
    resourceGroupName,
    resourceName: cluster.name,
});
const kubeconfig = pulumi.secret(credentials.kubeconfigs[0].value.apply(v => Buffer.from(v, "base64").toString()));

const publicIp = new azure.network.PublicIPAddress(`${baseName}-ingress-ip`, {
    resourceGroupName: cluster.nodeResourceGroup.apply(v => v!),
    publicIPAllocationMethod: "Static",
    sku: { name: "Standard" },
    tags,
});

const provider = new k8s.Provider("provider", {
    kubeconfig,
    deleteUnreachable: true,
});

const ingressNamespace = new k8s.core.v1.Namespace("ingress-nginx", {
    metadata: { name: "ingress-nginx" },
}, { provider });

new k8s.helm.v3.Release("ingress-nginx", {
    chart: "ingress-nginx",
    version: "4.6.1",
    repositoryOpts: { repo: "https://kubernetes.github.io/ingress-nginx" },
    namespace: ingressNamespace.metadata.name,
    values: {
        controller: {
            replicaCount: 2,
            nodeSelector: { "kubernetes.io/os": "linux" },
            service: {
                externalTrafficPolicy: "Local",
                loadBalancerIP: publicIp.ipAddress,
            },
        },
    },
}, { provider });

const certManagerNamespace = new k8s.core.v1.Namespace("cert-manager", {
    metadata: { name: "cert-manager" },
}, { provider });

new k8s.helm.v3.Release("cert-manager", {
    name: "cert-manager",
    chart: "cert-manager",
    version: "1.12.1",
    repositoryOpts: { repo: "https://charts.jetstack.io" },
    namespace: certManagerNamespace.metadata.name,
    values: {
        installCRDs: true,
        podLabels: { "azure.workload.identity/use": "true" },
        serviceAccount: { labels: { "azure.workload.identity/use": "true" } },
    },
}, { provider });

const dnsZone = azure.dns.getZoneOutput({
    zoneName: azureDnsZoneName,
    resourceGroupName: azureDnsZoneResourceGroupName,
});

const identity = new azure.managedidentity.UserAssignedIdentity(`${baseName}-cert-manager`, {
    resourceGroupName,
    tags,
});

new azure.authorization.RoleAssignment(`${baseName}-dns-zone-contributor`, {
    roleDefinitionId: "/providers/Microsoft.Authorization/roleDefinitions/befefa01-2a29-4197-83a8-272ff33ce314",
    scope: dnsZone.id,
    principalId: identity.principalId,
    principalType: "ServicePrincipal",
});

new azure.managedidentity.FederatedIdentityCredential(`${baseName}-cert-manager`, {
    resourceGroupName,
    resourceName: identity.name,
    issuer: cluster.oidcIssuerProfile.apply(p => p!.issuerURL!),
    subject: "system:serviceaccount:cert-manager:cert-manager",
    audiences: ["api://AzureADTokenExchange"],
});

for (const host of ["api", "app"]) {
    new azure.dns.RecordSet(`${baseName}-${host}`, {
        resourceGroupName: azureDnsZoneResourceGroupName,
        zoneName: azureDnsZoneName,
        relativeRecordSetName: `${host}.${subdomain}`,
        recordType: "A",
        ttl: 300,
        aRecords: [{ ipv4Address: publicIp.ipAddress.apply(ip => ip!) }],
    });
}

export { kubeconfig };
export const ingressIp = publicIp.ipAddress;
export const managedClientId = identity.clientId;
export const azureDnsZone = azureDnsZoneName;
export const azureDnsZoneResourceGroup = azureDnsZoneResourceGroupName;
export const apiDomain = `api.${subdomain}.${azureDnsZoneName}`;
export const consoleDomain = `app.${subdomain}.${azureDnsZoneName}`;
