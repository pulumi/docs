using System.Collections.Generic;
using Pulumi;
using Kubernetes = Pulumi.Kubernetes;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var baseName = config.Require("baseName");
    var adminPassword = config.RequireSecret("opensearchPassword");

    var org = Deployment.Instance.OrganizationName;
    var stack = Deployment.Instance.StackName;
    var iam = new StackReference($"{org}/selfhosted-01-iam/{stack}");
    var cluster = new StackReference($"{org}/selfhosted-05-ekscluster/{stack}");

    var serviceAccount = iam.RequireOutput("eksServiceRoleName").Apply(v => (string)v);
    const string openSearchVersion = "3.7.0";

    var provider = new Kubernetes.Provider("k8s-provider", new()
    {
        KubeConfig = cluster.RequireOutput("kubeconfig").Apply(v => (string)v),
    });
    var k8sOpts = new CustomResourceOptions { Provider = provider };

    var ns = new Kubernetes.Core.V1.Namespace($"{baseName}-opensearch-ns", new()
    {
        Metadata = new Kubernetes.Types.Inputs.Meta.V1.ObjectMetaArgs { Name = "pulumi-service" },
    }, k8sOpts);

    InputMap<object> Values(Dictionary<string, object> extra)
    {
        var values = new InputMap<object>
        {
            ["imageTag"] = openSearchVersion,
            ["image"] = new Dictionary<string, object> { ["tag"] = openSearchVersion },
            ["extraEnvs"] = new[]
            {
                new Dictionary<string, object>
                {
                    ["name"] = "OPENSEARCH_INITIAL_ADMIN_PASSWORD",
                    ["value"] = adminPassword,
                },
            },
            ["rbac"] = new Dictionary<string, object>
            {
                ["serviceAccountName"] = serviceAccount,
                ["automountServiceAccountToken"] = true,
            },
            ["serviceAccountName"] = serviceAccount,
        };
        foreach (var (key, value) in extra)
        {
            values[key] = value;
        }
        return values;
    }

    var repo = new Kubernetes.Types.Inputs.Helm.V3.RepositoryOptsArgs
    {
        Repo = "https://opensearch-project.github.io/helm-charts/",
    };

    new Kubernetes.Helm.V3.Release("opensearch", new()
    {
        Chart = "opensearch",
        Version = openSearchVersion,
        Namespace = ns.Metadata.Apply(m => m.Name),
        RepositoryOpts = repo,
        Values = Values(new()
        {
            ["roles"] = new[] { "master", "ingest", "data", "remote_cluster_client" },
            ["replicas"] = 3,
            ["opensearchJavaOpts"] = "-Xmx1024M -Xms1024M",
            ["persistence"] = new Dictionary<string, object> { ["enabled"] = false },
            ["resources"] = new Dictionary<string, object>
            {
                ["requests"] = new Dictionary<string, string> { ["memory"] = "2Gi", ["cpu"] = "1000m" },
                ["limits"] = new Dictionary<string, string> { ["memory"] = "2Gi", ["cpu"] = "1000m" },
            },
            ["sysctlInit"] = new Dictionary<string, object> { ["enabled"] = true },
        }),
    }, k8sOpts);

    new Kubernetes.Helm.V3.Release("opensearch-dashboards", new()
    {
        Chart = "opensearch-dashboards",
        Version = openSearchVersion,
        Namespace = ns.Metadata.Apply(m => m.Name),
        RepositoryOpts = repo,
        Values = Values(new()
        {
            ["replicas"] = 1,
            ["resources"] = new Dictionary<string, object>
            {
                ["requests"] = new Dictionary<string, string> { ["memory"] = "1Gi", ["cpu"] = "500m" },
                ["limits"] = new Dictionary<string, string> { ["memory"] = "1Gi", ["cpu"] = "500m" },
            },
            ["service"] = new Dictionary<string, object> { ["type"] = "NodePort" },
        }),
    }, k8sOpts);

    return new Dictionary<string, object?>
    {
        ["openSearchEndpoint"] = "https://opensearch-cluster-master:9200",
        ["openSearchUser"] = "admin",
        ["openSearchPassword"] = adminPassword,
        ["openSearchNamespaceName"] = ns.Metadata.Apply(m => m.Name),
    };
});
