package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.core.Output;
import com.pulumi.gcp.compute.Address;
import com.pulumi.gcp.compute.AddressArgs;
import com.pulumi.gcp.container.Cluster;
import com.pulumi.gcp.container.ClusterArgs;
import com.pulumi.gcp.container.inputs.ClusterIpAllocationPolicyArgs;
import com.pulumi.gcp.container.inputs.ClusterReleaseChannelArgs;
import com.pulumi.kubernetes.Provider;
import com.pulumi.kubernetes.ProviderArgs;
import com.pulumi.kubernetes.core.v1.Namespace;
import com.pulumi.kubernetes.core.v1.NamespaceArgs;
import com.pulumi.kubernetes.helm.v3.Release;
import com.pulumi.kubernetes.helm.v3.ReleaseArgs;
import com.pulumi.kubernetes.helm.v3.inputs.RepositoryOptsArgs;
import com.pulumi.kubernetes.meta.v1.inputs.ObjectMetaArgs;
import com.pulumi.resources.CustomResourceOptions;

import java.util.Map;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        var config = ctx.config();
        var releaseChannel = config.get("releaseChannel").orElse("REGULAR");
        var region = ctx.config("gcp").require("region");

        var cluster = new Cluster("pulumi-selfhosted", ClusterArgs.builder()
            .location(region)
            .network(config.require("networkName"))
            .subnetwork(config.require("subnetworkName"))
            .enableAutopilot(true)
            .ipAllocationPolicy(ClusterIpAllocationPolicyArgs.builder().build())
            .releaseChannel(ClusterReleaseChannelArgs.builder().channel(releaseChannel).build())
            .deletionProtection(false)
            .build(), CustomResourceOptions.builder().protect(true).build());

        var kubeconfig = Output.tuple(cluster.name(), cluster.masterAuth(), cluster.endpoint())
            .applyValue(t -> String.join("\n",
                "apiVersion: v1",
                "kind: Config",
                "clusters:",
                "- name: " + t.t1,
                "  cluster:",
                "    certificate-authority-data: " + t.t2.clusterCaCertificate().orElse(""),
                "    server: https://" + t.t3,
                "contexts:",
                "- name: " + t.t1,
                "  context:",
                "    cluster: " + t.t1,
                "    user: " + t.t1,
                "current-context: " + t.t1,
                "users:",
                "- name: " + t.t1,
                "  user:",
                "    exec:",
                "      apiVersion: client.authentication.k8s.io/v1beta1",
                "      command: gke-gcloud-auth-plugin",
                "      provideClusterInfo: true",
                ""))
            .asSecret();

        var ingressIp = new Address("ingress-ip", AddressArgs.builder()
            .region(region)
            .addressType("EXTERNAL")
            .build());

        var provider = new Provider("provider", ProviderArgs.builder()
            .kubeconfig(kubeconfig)
            .build());
        var k8sOpts = CustomResourceOptions.builder().provider(provider).build();

        var ingressNamespace = new Namespace("ingress-nginx", NamespaceArgs.builder()
            .metadata(ObjectMetaArgs.builder().name("ingress-nginx").build())
            .build(), k8sOpts);

        new Release("ingress-nginx", ReleaseArgs.builder()
            .chart("ingress-nginx")
            .version("4.11.3")
            .namespace(ingressNamespace.metadata().applyValue(m -> m.name().orElse("")))
            .repositoryOpts(RepositoryOptsArgs.builder().repo("https://kubernetes.github.io/ingress-nginx").build())
            .values(ingressIp.address().applyValue(ip -> Map.<String, Object>of(
                "controller", Map.of(
                    "replicaCount", 2,
                    "service", Map.of(
                        "externalTrafficPolicy", "Local",
                        "loadBalancerIP", ip)))))
            .build(), k8sOpts);

        ctx.export("kubeconfig", kubeconfig);
        ctx.export("ingressAddress", ingressIp.address());
    }
}
