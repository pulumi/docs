package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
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

import java.util.HashMap;
import java.util.List;
import java.util.Map;

public class App {
    static final String OPENSEARCH_VERSION = "3.7.0";

    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    static Output<Map<String, Object>> values(Output<String> serviceAccount, Output<String> adminPassword,
                                              Map<String, Object> extra) {
        return Output.tuple(serviceAccount, adminPassword).applyValue(t -> {
            var values = new HashMap<String, Object>(extra);
            values.put("imageTag", OPENSEARCH_VERSION);
            values.put("image", Map.of("tag", OPENSEARCH_VERSION));
            values.put("extraEnvs", List.of(Map.of("name", "OPENSEARCH_INITIAL_ADMIN_PASSWORD", "value", t.t2)));
            values.put("rbac", Map.of("serviceAccountName", t.t1, "automountServiceAccountToken", true));
            values.put("serviceAccountName", t.t1);
            return values;
        });
    }

    public static void stack(Context ctx) {
        var config = ctx.config();
        var baseName = config.require("baseName");
        var adminPassword = config.requireSecret("opensearchPassword");

        var org = ctx.organizationName();
        var stack = ctx.stackName();
        var iam = new StackReference(org + "/selfhosted-01-iam/" + stack);
        var cluster = new StackReference(org + "/selfhosted-05-ekscluster/" + stack);
        var serviceAccount = iam.requireOutput("eksServiceRoleName").applyValue(Object::toString);

        var provider = new Provider("k8s-provider", ProviderArgs.builder()
            .kubeconfig(cluster.requireOutput("kubeconfig").applyValue(Object::toString))
            .build());
        var k8sOpts = CustomResourceOptions.builder().provider(provider).build();

        var namespace = new Namespace(baseName + "-opensearch-ns", NamespaceArgs.builder()
            .metadata(ObjectMetaArgs.builder().name("pulumi-service").build())
            .build(), k8sOpts);
        var namespaceName = namespace.metadata().applyValue(m -> m.name().orElse(""));
        var repo = RepositoryOptsArgs.builder().repo("https://opensearch-project.github.io/helm-charts/").build();

        new Release("opensearch", ReleaseArgs.builder()
            .chart("opensearch")
            .version(OPENSEARCH_VERSION)
            .namespace(namespaceName)
            .repositoryOpts(repo)
            .values(values(serviceAccount, adminPassword, Map.of(
                "roles", List.of("master", "ingest", "data", "remote_cluster_client"),
                "replicas", 3,
                "opensearchJavaOpts", "-Xmx1024M -Xms1024M",
                "persistence", Map.of("enabled", false),
                "resources", Map.of(
                    "requests", Map.of("memory", "2Gi", "cpu", "1000m"),
                    "limits", Map.of("memory", "2Gi", "cpu", "1000m")),
                "sysctlInit", Map.of("enabled", true))))
            .build(), k8sOpts);

        new Release("opensearch-dashboards", ReleaseArgs.builder()
            .chart("opensearch-dashboards")
            .version(OPENSEARCH_VERSION)
            .namespace(namespaceName)
            .repositoryOpts(repo)
            .values(values(serviceAccount, adminPassword, Map.of(
                "replicas", 1,
                "resources", Map.of(
                    "requests", Map.of("memory", "1Gi", "cpu", "500m"),
                    "limits", Map.of("memory", "1Gi", "cpu", "500m")),
                "service", Map.of("type", "NodePort"))))
            .build(), k8sOpts);

        ctx.export("openSearchEndpoint", Output.of("https://opensearch-cluster-master:9200"));
        ctx.export("openSearchUser", Output.of("admin"));
        ctx.export("openSearchPassword", adminPassword);
        ctx.export("openSearchNamespaceName", namespaceName);
    }
}
