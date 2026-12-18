using System.Collections.Generic;
using Pulumi;
using Gcp = Pulumi.Gcp;
using K8s = Pulumi.Kubernetes;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var releaseChannel = config.Get("releaseChannel") ?? "REGULAR";
    var region = new Config("gcp").Require("region");

    var cluster = new Gcp.Container.Cluster("pulumi-selfhosted", new()
    {
        Location = region,
        Network = config.Require("networkName"),
        Subnetwork = config.Require("subnetworkName"),
        EnableAutopilot = true,
        IpAllocationPolicy = new Gcp.Container.Inputs.ClusterIpAllocationPolicyArgs(),
        ReleaseChannel = new Gcp.Container.Inputs.ClusterReleaseChannelArgs { Channel = releaseChannel },
        DeletionProtection = false,
    }, new CustomResourceOptions { Protect = true });

    var kubeconfig = Output.CreateSecret(Output.Tuple(cluster.Name, cluster.MasterAuth, cluster.Endpoint).Apply(t => $@"apiVersion: v1
kind: Config
clusters:
- name: {t.Item1}
  cluster:
    certificate-authority-data: {t.Item2.ClusterCaCertificate}
    server: https://{t.Item3}
contexts:
- name: {t.Item1}
  context:
    cluster: {t.Item1}
    user: {t.Item1}
current-context: {t.Item1}
users:
- name: {t.Item1}
  user:
    exec:
      apiVersion: client.authentication.k8s.io/v1beta1
      command: gke-gcloud-auth-plugin
      provideClusterInfo: true
"));

    var ingressIp = new Gcp.Compute.Address("ingress-ip", new()
    {
        Region = region,
        AddressType = "EXTERNAL",
    });

    var provider = new K8s.Provider("provider", new() { KubeConfig = kubeconfig });
    var k8sOpts = new CustomResourceOptions { Provider = provider };

    var ingressNamespace = new K8s.Core.V1.Namespace("ingress-nginx", new()
    {
        Metadata = new K8s.Types.Inputs.Meta.V1.ObjectMetaArgs { Name = "ingress-nginx" },
    }, k8sOpts);

    new K8s.Helm.V3.Release("ingress-nginx", new()
    {
        Chart = "ingress-nginx",
        Version = "4.11.3",
        Namespace = ingressNamespace.Metadata.Apply(m => m.Name),
        RepositoryOpts = new K8s.Types.Inputs.Helm.V3.RepositoryOptsArgs { Repo = "https://kubernetes.github.io/ingress-nginx" },
        Values = new InputMap<object>
        {
            ["controller"] = new Dictionary<string, object>
            {
                ["replicaCount"] = 2,
                ["service"] = ingressIp.IPAddress.Apply(ip => new Dictionary<string, object>
                {
                    ["externalTrafficPolicy"] = "Local",
                    ["loadBalancerIP"] = ip,
                }),
            },
        },
    }, k8sOpts);

    return new Dictionary<string, object?>
    {
        ["kubeconfig"] = kubeconfig,
        ["ingressAddress"] = ingressIp.IPAddress,
    };
});
