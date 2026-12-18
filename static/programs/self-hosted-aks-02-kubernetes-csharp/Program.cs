using System;
using System.Collections.Generic;
using System.Text;
using Pulumi;
using AzureNative = Pulumi.AzureNative;
using K8s = Pulumi.Kubernetes;
using Tls = Pulumi.Tls;
using CS = Pulumi.AzureNative.ContainerService.Inputs;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var baseName = config.Require("baseName");
    var dnsZoneName = config.Require("azureDnsZoneName");
    var dnsZoneResourceGroup = config.Require("azureDnsZoneResourceGroupName");
    var kubernetesVersion = config.Get("kubernetesVersion") ?? "1.32";
    var nodeCount = config.GetInt32("nodeCount") ?? 2;
    var nodeVmSize = config.Get("nodeVmSize") ?? "Standard_DS3_v2";
    var subdomain = config.Get("subdomain") ?? "pulumi";

    var infra = new StackReference($"{Deployment.Instance.OrganizationName}/selfhosted-aks-01-infrastructure/{Deployment.Instance.StackName}");
    Output<string> Out(string key) => infra.RequireOutput(key).Apply(v => (string)v);
    var resourceGroupName = Out("resourceGroupName");
    var tags = new InputMap<string>
    {
        ["project"] = Deployment.Instance.ProjectName,
        ["stack"] = Deployment.Instance.StackName,
    };

    var sshKey = new Tls.PrivateKey($"{baseName}-ssh-key", new()
    {
        Algorithm = "RSA",
        RsaBits = 4096,
    });

    var cluster = new AzureNative.ContainerService.ManagedCluster($"{baseName}-aks", new()
    {
        ResourceGroupName = resourceGroupName,
        DnsPrefix = baseName,
        KubernetesVersion = kubernetesVersion,
        NodeResourceGroup = $"{baseName}-aks-nodes-rg",
        EnableRBAC = true,
        ServicePrincipalProfile = new CS.ManagedClusterServicePrincipalProfileArgs
        {
            ClientId = Out("adApplicationId"),
            Secret = Out("adApplicationSecret"),
        },
        AadProfile = new CS.ManagedClusterAADProfileArgs
        {
            Managed = true,
            AdminGroupObjectIDs = { Out("adGroupId") },
        },
        AgentPoolProfiles =
        {
            new CS.ManagedClusterAgentPoolProfileArgs
            {
                Name = "agentpool",
                Mode = "System",
                Count = nodeCount,
                VmSize = nodeVmSize,
                OsType = "Linux",
                OsDiskSizeGB = 30,
                Type = "VirtualMachineScaleSets",
                VnetSubnetID = Out("aksSubnet"),
            },
        },
        LinuxProfile = new CS.ContainerServiceLinuxProfileArgs
        {
            AdminUsername = "adminpulumi",
            Ssh = new CS.ContainerServiceSshConfigurationArgs
            {
                PublicKeys = { new CS.ContainerServiceSshPublicKeyArgs { KeyData = sshKey.PublicKeyOpenssh } },
            },
        },
        NetworkProfile = new CS.ContainerServiceNetworkProfileArgs { NetworkPlugin = "azure" },
        OidcIssuerProfile = new CS.ManagedClusterOIDCIssuerProfileArgs { Enabled = true },
        SecurityProfile = new CS.ManagedClusterSecurityProfileArgs
        {
            WorkloadIdentity = new CS.ManagedClusterSecurityProfileWorkloadIdentityArgs { Enabled = true },
        },
        Tags = tags,
    }, new CustomResourceOptions { Protect = true });

    var credentials = AzureNative.ContainerService.ListManagedClusterAdminCredentials.Invoke(new()
    {
        ResourceGroupName = resourceGroupName,
        ResourceName = cluster.Name,
    });
    var kubeconfig = Output.CreateSecret(credentials.Apply(c =>
        Encoding.UTF8.GetString(Convert.FromBase64String(c.Kubeconfigs[0].Value))));

    var publicIp = new AzureNative.Network.PublicIPAddress($"{baseName}-ingress-ip", new()
    {
        ResourceGroupName = cluster.NodeResourceGroup.Apply(rg => rg!),
        PublicIPAllocationMethod = "Static",
        Sku = new AzureNative.Network.Inputs.PublicIPAddressSkuArgs { Name = "Standard" },
        Tags = tags,
    });
    var ipAddress = publicIp.IpAddress.Apply(ip => ip!);

    var provider = new K8s.Provider("provider", new()
    {
        KubeConfig = kubeconfig,
        DeleteUnreachable = true,
    });
    var k8sOpts = new CustomResourceOptions { Provider = provider };

    var ingressNamespace = new K8s.Core.V1.Namespace("ingress-nginx", new()
    {
        Metadata = new K8s.Types.Inputs.Meta.V1.ObjectMetaArgs { Name = "ingress-nginx" },
    }, k8sOpts);

    new K8s.Helm.V3.Release("ingress-nginx", new()
    {
        Chart = "ingress-nginx",
        Version = "4.6.1",
        RepositoryOpts = new K8s.Types.Inputs.Helm.V3.RepositoryOptsArgs { Repo = "https://kubernetes.github.io/ingress-nginx" },
        Namespace = ingressNamespace.Metadata.Apply(m => m.Name),
        Values = new Dictionary<string, object>
        {
            ["controller"] = new Dictionary<string, object>
            {
                ["replicaCount"] = 2,
                ["nodeSelector"] = new Dictionary<string, object> { ["kubernetes.io/os"] = "linux" },
                ["service"] = new Dictionary<string, object>
                {
                    ["externalTrafficPolicy"] = "Local",
                    ["loadBalancerIP"] = ipAddress,
                },
            },
        },
    }, k8sOpts);

    var certManagerNamespace = new K8s.Core.V1.Namespace("cert-manager", new()
    {
        Metadata = new K8s.Types.Inputs.Meta.V1.ObjectMetaArgs { Name = "cert-manager" },
    }, k8sOpts);

    var workloadIdentityLabel = new Dictionary<string, object> { ["azure.workload.identity/use"] = "true" };
    new K8s.Helm.V3.Release("cert-manager", new()
    {
        Name = "cert-manager",
        Chart = "cert-manager",
        Version = "1.12.1",
        RepositoryOpts = new K8s.Types.Inputs.Helm.V3.RepositoryOptsArgs { Repo = "https://charts.jetstack.io" },
        Namespace = certManagerNamespace.Metadata.Apply(m => m.Name),
        Values = new Dictionary<string, object>
        {
            ["installCRDs"] = true,
            ["podLabels"] = workloadIdentityLabel,
            ["serviceAccount"] = new Dictionary<string, object> { ["labels"] = workloadIdentityLabel },
        },
    }, k8sOpts);

    var dnsZone = AzureNative.Dns.GetZone.Invoke(new()
    {
        ZoneName = dnsZoneName,
        ResourceGroupName = dnsZoneResourceGroup,
    });

    var identity = new AzureNative.ManagedIdentity.UserAssignedIdentity($"{baseName}-cert-manager", new()
    {
        ResourceGroupName = resourceGroupName,
        Tags = tags,
    });

    new AzureNative.Authorization.RoleAssignment($"{baseName}-dns-zone-contributor", new()
    {
        RoleDefinitionId = "/providers/Microsoft.Authorization/roleDefinitions/befefa01-2a29-4197-83a8-272ff33ce314",
        Scope = dnsZone.Apply(z => z.Id!),
        PrincipalId = identity.PrincipalId,
        PrincipalType = "ServicePrincipal",
    });

    new AzureNative.ManagedIdentity.FederatedIdentityCredential($"{baseName}-cert-manager", new()
    {
        ResourceGroupName = resourceGroupName,
        ResourceName = identity.Name,
        Issuer = cluster.OidcIssuerProfile.Apply(p => p!.IssuerURL!),
        Subject = "system:serviceaccount:cert-manager:cert-manager",
        Audiences = { "api://AzureADTokenExchange" },
    });

    foreach (var host in new[] { "api", "app" })
    {
        new AzureNative.Dns.RecordSet($"{baseName}-{host}", new()
        {
            ResourceGroupName = dnsZoneResourceGroup,
            ZoneName = dnsZoneName,
            RelativeRecordSetName = $"{host}.{subdomain}",
            RecordType = "A",
            Ttl = 300,
            ARecords = { new AzureNative.Dns.Inputs.ARecordArgs { Ipv4Address = ipAddress } },
        });
    }

    return new Dictionary<string, object?>
    {
        ["kubeconfig"] = kubeconfig,
        ["ingressIp"] = ipAddress,
        ["managedClientId"] = identity.ClientId,
        ["azureDnsZone"] = dnsZoneName,
        ["azureDnsZoneResourceGroup"] = dnsZoneResourceGroup,
        ["apiDomain"] = $"api.{subdomain}.{dnsZoneName}",
        ["consoleDomain"] = $"app.{subdomain}.{dnsZoneName}",
    };
});
