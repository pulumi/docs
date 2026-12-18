package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.azurenative.authorization.RoleAssignment;
import com.pulumi.azurenative.authorization.RoleAssignmentArgs;
import com.pulumi.azurenative.containerservice.ContainerserviceFunctions;
import com.pulumi.azurenative.containerservice.ManagedCluster;
import com.pulumi.azurenative.containerservice.ManagedClusterArgs;
import com.pulumi.azurenative.containerservice.inputs.ContainerServiceLinuxProfileArgs;
import com.pulumi.azurenative.containerservice.inputs.ContainerServiceNetworkProfileArgs;
import com.pulumi.azurenative.containerservice.inputs.ContainerServiceSshConfigurationArgs;
import com.pulumi.azurenative.containerservice.inputs.ContainerServiceSshPublicKeyArgs;
import com.pulumi.azurenative.containerservice.inputs.ListManagedClusterAdminCredentialsArgs;
import com.pulumi.azurenative.containerservice.inputs.ManagedClusterAADProfileArgs;
import com.pulumi.azurenative.containerservice.inputs.ManagedClusterAgentPoolProfileArgs;
import com.pulumi.azurenative.containerservice.inputs.ManagedClusterOIDCIssuerProfileArgs;
import com.pulumi.azurenative.containerservice.inputs.ManagedClusterSecurityProfileArgs;
import com.pulumi.azurenative.containerservice.inputs.ManagedClusterSecurityProfileWorkloadIdentityArgs;
import com.pulumi.azurenative.containerservice.inputs.ManagedClusterServicePrincipalProfileArgs;
import com.pulumi.azurenative.dns.DnsFunctions;
import com.pulumi.azurenative.dns.RecordSet;
import com.pulumi.azurenative.dns.RecordSetArgs;
import com.pulumi.azurenative.dns.inputs.ARecordArgs;
import com.pulumi.azurenative.dns.inputs.GetZoneArgs;
import com.pulumi.azurenative.managedidentity.FederatedIdentityCredential;
import com.pulumi.azurenative.managedidentity.FederatedIdentityCredentialArgs;
import com.pulumi.azurenative.managedidentity.UserAssignedIdentity;
import com.pulumi.azurenative.managedidentity.UserAssignedIdentityArgs;
import com.pulumi.azurenative.network.PublicIPAddress;
import com.pulumi.azurenative.network.PublicIPAddressArgs;
import com.pulumi.azurenative.network.inputs.PublicIPAddressSkuArgs;
import com.pulumi.core.Output;
import com.pulumi.kubernetes.Provider;
import com.pulumi.kubernetes.ProviderArgs;
import com.pulumi.kubernetes.core.v1.Namespace;
import com.pulumi.kubernetes.core.v1.NamespaceArgs;
import com.pulumi.kubernetes.helm.v3.Release;
import com.pulumi.kubernetes.helm.v3.ReleaseArgs;
import com.pulumi.kubernetes.helm.v3.inputs.RepositoryOptsArgs;
import com.pulumi.kubernetes.meta.v1.inputs.ObjectMetaArgs;
import com.pulumi.resources.CustomResourceOptions;
import com.pulumi.resources.StackReference;
import com.pulumi.tls.PrivateKey;
import com.pulumi.tls.PrivateKeyArgs;

import java.nio.charset.StandardCharsets;
import java.util.Base64;
import java.util.List;
import java.util.Map;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        var config = ctx.config();
        var baseName = config.require("baseName");
        var dnsZoneName = config.require("azureDnsZoneName");
        var dnsZoneResourceGroup = config.require("azureDnsZoneResourceGroupName");
        var kubernetesVersion = config.get("kubernetesVersion").orElse("1.32");
        var nodeCount = config.getInteger("nodeCount").orElse(2);
        var nodeVmSize = config.get("nodeVmSize").orElse("Standard_DS3_v2");
        var subdomain = config.get("subdomain").orElse("pulumi");

        var infra = new StackReference(ctx.organizationName() + "/selfhosted-aks-01-infrastructure/" + ctx.stackName());
        java.util.function.Function<String, Output<String>> out = key -> infra.requireOutput(key).applyValue(Object::toString);
        var resourceGroupName = out.apply("resourceGroupName");
        var tags = Map.of("project", ctx.projectName(), "stack", ctx.stackName());

        var sshKey = new PrivateKey(baseName + "-ssh-key", PrivateKeyArgs.builder()
            .algorithm("RSA")
            .rsaBits(4096)
            .build());

        var cluster = new ManagedCluster(baseName + "-aks", ManagedClusterArgs.builder()
            .resourceGroupName(resourceGroupName)
            .dnsPrefix(baseName)
            .kubernetesVersion(kubernetesVersion)
            .nodeResourceGroup(baseName + "-aks-nodes-rg")
            .enableRBAC(true)
            .servicePrincipalProfile(ManagedClusterServicePrincipalProfileArgs.builder()
                .clientId(out.apply("adApplicationId"))
                .secret(out.apply("adApplicationSecret"))
                .build())
            .aadProfile(ManagedClusterAADProfileArgs.builder()
                .managed(true)
                .adminGroupObjectIDs(out.apply("adGroupId").applyValue(List::of))
                .build())
            .agentPoolProfiles(ManagedClusterAgentPoolProfileArgs.builder()
                .name("agentpool")
                .mode("System")
                .count(nodeCount)
                .vmSize(nodeVmSize)
                .osType("Linux")
                .osDiskSizeGB(30)
                .type("VirtualMachineScaleSets")
                .vnetSubnetID(out.apply("aksSubnet"))
                .build())
            .linuxProfile(ContainerServiceLinuxProfileArgs.builder()
                .adminUsername("adminpulumi")
                .ssh(ContainerServiceSshConfigurationArgs.builder()
                    .publicKeys(ContainerServiceSshPublicKeyArgs.builder().keyData(sshKey.publicKeyOpenssh()).build())
                    .build())
                .build())
            .networkProfile(ContainerServiceNetworkProfileArgs.builder().networkPlugin("azure").build())
            .oidcIssuerProfile(ManagedClusterOIDCIssuerProfileArgs.builder().enabled(true).build())
            .securityProfile(ManagedClusterSecurityProfileArgs.builder()
                .workloadIdentity(ManagedClusterSecurityProfileWorkloadIdentityArgs.builder().enabled(true).build())
                .build())
            .tags(tags)
            .build(), CustomResourceOptions.builder().protect(true).build());

        var credentials = ContainerserviceFunctions.listManagedClusterAdminCredentials(ListManagedClusterAdminCredentialsArgs.builder()
            .resourceGroupName(resourceGroupName)
            .resourceName(cluster.name())
            .build());
        var kubeconfig = Output.ofSecret(credentials.applyValue(c ->
            new String(Base64.getDecoder().decode(c.kubeconfigs().get(0).value()), StandardCharsets.UTF_8)));

        var publicIp = new PublicIPAddress(baseName + "-ingress-ip", PublicIPAddressArgs.builder()
            .resourceGroupName(cluster.nodeResourceGroup().applyValue(rg -> rg.orElse("")))
            .publicIPAllocationMethod("Static")
            .sku(PublicIPAddressSkuArgs.builder().name("Standard").build())
            .tags(tags)
            .build());
        var ipAddress = publicIp.ipAddress().applyValue(ip -> ip.orElse(""));

        var provider = new Provider("provider", ProviderArgs.builder()
            .kubeconfig(kubeconfig)
            .deleteUnreachable(true)
            .build());
        var k8sOpts = CustomResourceOptions.builder().provider(provider).build();

        var ingressNamespace = new Namespace("ingress-nginx", NamespaceArgs.builder()
            .metadata(ObjectMetaArgs.builder().name("ingress-nginx").build())
            .build(), k8sOpts);

        new Release("ingress-nginx", ReleaseArgs.builder()
            .chart("ingress-nginx")
            .version("4.6.1")
            .repositoryOpts(RepositoryOptsArgs.builder().repo("https://kubernetes.github.io/ingress-nginx").build())
            .namespace(ingressNamespace.metadata().applyValue(m -> m.name().orElse("")))
            .values(ipAddress.applyValue(ip -> Map.<String, Object>of("controller", Map.of(
                "replicaCount", 2,
                "nodeSelector", Map.of("kubernetes.io/os", "linux"),
                "service", Map.of("externalTrafficPolicy", "Local", "loadBalancerIP", ip)))))
            .build(), k8sOpts);

        var certManagerNamespace = new Namespace("cert-manager", NamespaceArgs.builder()
            .metadata(ObjectMetaArgs.builder().name("cert-manager").build())
            .build(), k8sOpts);

        var workloadIdentityLabel = Map.of("azure.workload.identity/use", "true");
        new Release("cert-manager", ReleaseArgs.builder()
            .name("cert-manager")
            .chart("cert-manager")
            .version("1.12.1")
            .repositoryOpts(RepositoryOptsArgs.builder().repo("https://charts.jetstack.io").build())
            .namespace(certManagerNamespace.metadata().applyValue(m -> m.name().orElse("")))
            .values(Map.of(
                "installCRDs", Output.of(true),
                "podLabels", Output.of(workloadIdentityLabel),
                "serviceAccount", Output.of(Map.of("labels", workloadIdentityLabel))))
            .build(), k8sOpts);

        var dnsZone = DnsFunctions.getZone(GetZoneArgs.builder()
            .zoneName(dnsZoneName)
            .resourceGroupName(dnsZoneResourceGroup)
            .build());

        var identity = new UserAssignedIdentity(baseName + "-cert-manager", UserAssignedIdentityArgs.builder()
            .resourceGroupName(resourceGroupName)
            .tags(tags)
            .build());

        new RoleAssignment(baseName + "-dns-zone-contributor", RoleAssignmentArgs.builder()
            .roleDefinitionId("/providers/Microsoft.Authorization/roleDefinitions/befefa01-2a29-4197-83a8-272ff33ce314")
            .scope(dnsZone.applyValue(z -> z.id().orElse("")))
            .principalId(identity.principalId())
            .principalType("ServicePrincipal")
            .build());

        new FederatedIdentityCredential(baseName + "-cert-manager", FederatedIdentityCredentialArgs.builder()
            .resourceGroupName(resourceGroupName)
            .resourceName(identity.name())
            .issuer(cluster.oidcIssuerProfile().applyValue(p -> p.get().issuerURL()))
            .subject("system:serviceaccount:cert-manager:cert-manager")
            .audiences("api://AzureADTokenExchange")
            .build());

        for (var host : List.of("api", "app")) {
            new RecordSet(baseName + "-" + host, RecordSetArgs.builder()
                .resourceGroupName(dnsZoneResourceGroup)
                .zoneName(dnsZoneName)
                .relativeRecordSetName(host + "." + subdomain)
                .recordType("A")
                .ttl(300.0)
                .aRecords(ARecordArgs.builder().ipv4Address(ipAddress).build())
                .build());
        }

        ctx.export("kubeconfig", kubeconfig);
        ctx.export("ingressIp", ipAddress);
        ctx.export("managedClientId", identity.clientId());
        ctx.export("azureDnsZone", Output.of(dnsZoneName));
        ctx.export("azureDnsZoneResourceGroup", Output.of(dnsZoneResourceGroup));
        ctx.export("apiDomain", Output.of("api." + subdomain + "." + dnsZoneName));
        ctx.export("consoleDomain", Output.of("app." + subdomain + "." + dnsZoneName));
    }
}
