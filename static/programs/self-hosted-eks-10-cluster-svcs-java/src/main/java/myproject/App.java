package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.ec2.SecurityGroup;
import com.pulumi.aws.ec2.SecurityGroupArgs;
import com.pulumi.aws.ec2.SecurityGroupRule;
import com.pulumi.aws.ec2.SecurityGroupRuleArgs;
import com.pulumi.aws.eks.Addon;
import com.pulumi.aws.eks.AddonArgs;
import com.pulumi.core.Output;
import com.pulumi.kubernetes.Provider;
import com.pulumi.kubernetes.ProviderArgs;
import com.pulumi.kubernetes.core.v1.ServiceAccount;
import com.pulumi.kubernetes.core.v1.ServiceAccountArgs;
import com.pulumi.kubernetes.helm.v3.Release;
import com.pulumi.kubernetes.helm.v3.ReleaseArgs;
import com.pulumi.kubernetes.helm.v3.inputs.RepositoryOptsArgs;
import com.pulumi.kubernetes.meta.v1.inputs.ObjectMetaArgs;
import com.pulumi.resources.CustomResourceOptions;
import com.pulumi.resources.StackReference;

import java.util.Map;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    static Output<String> string(StackReference ref, String name) {
        return ref.requireOutput(name).applyValue(Object::toString);
    }

    public static void stack(Context ctx) {
        var baseName = ctx.config().require("baseName");

        var org = ctx.organizationName();
        var stack = ctx.stackName();
        var network = new StackReference(org + "/selfhosted-02-networking/" + stack);
        var cluster = new StackReference(org + "/selfhosted-05-ekscluster/" + stack);

        var clusterName = string(cluster, "clusterName");
        var vpcId = string(network, "vpcId");

        var provider = new Provider("provider", ProviderArgs.builder()
            .kubeconfig(string(cluster, "kubeconfig"))
            .deleteUnreachable(true)
            .build());

        new Addon("coreDns", AddonArgs.builder()
            .addonName("coredns")
            .clusterName(clusterName)
            .addonVersion("v1.11.4-eksbuild.2")
            .build());

        var albSecurityGroup = new SecurityGroup(baseName + "-albSecurityGroup", SecurityGroupArgs.builder()
            .vpcId(vpcId)
            .revokeRulesOnDelete(true)
            .tags(clusterName.applyValue(name -> Map.of(
                "Name", baseName + "-albSecurityGroup",
                "kubernetes.io/cluster/" + name, "owned")))
            .build());

        new SecurityGroupRule(baseName + "-nodeAlbIngressRule", SecurityGroupRuleArgs.builder()
            .description("Allow ALBs to communicate with workers")
            .type("ingress")
            .fromPort(0)
            .toPort(65535)
            .protocol("tcp")
            .securityGroupId(string(cluster, "nodeSecurityGroupId"))
            .sourceSecurityGroupId(albSecurityGroup.id())
            .build());

        new SecurityGroupRule(baseName + "-albInternetEgressRule", SecurityGroupRuleArgs.builder()
            .description("Allow external internet access")
            .type("egress")
            .fromPort(0)
            .toPort(0)
            .protocol("-1")
            .cidrBlocks("0.0.0.0/0")
            .securityGroupId(albSecurityGroup.id())
            .build());

        for (int port : new int[] {80, 443}) {
            new SecurityGroupRule(baseName + "-albInternetIngressRule-" + port, SecurityGroupRuleArgs.builder()
                .description("Allow internet clients to reach the ALBs on port " + port)
                .type("ingress")
                .fromPort(port)
                .toPort(port)
                .protocol("tcp")
                .cidrBlocks("0.0.0.0/0")
                .securityGroupId(albSecurityGroup.id())
                .build());
        }

        var albServiceAccount = new ServiceAccount("albServiceAccount", ServiceAccountArgs.builder()
            .metadata(ObjectMetaArgs.builder()
                .name("aws-load-balancer-controller")
                .namespace("kube-system")
                .build())
            .build(), CustomResourceOptions.builder()
                .provider(provider)
                .build());

        new Release("albhelm", ReleaseArgs.builder()
            .chart("aws-load-balancer-controller")
            .version("1.10.1")
            .namespace("kube-system")
            .repositoryOpts(RepositoryOptsArgs.builder()
                .repo("https://aws.github.io/eks-charts")
                .build())
            .values(Output.tuple(clusterName, vpcId, albServiceAccount.metadata().applyValue(m -> m.name().orElse("")))
                .applyValue(t -> Map.<String, Object>of(
                    "clusterName", t.t1,
                    "vpcId", t.t2,
                    "serviceAccount", Map.of("create", false, "name", t.t3))))
            .build(), CustomResourceOptions.builder()
                .provider(provider)
                .build());

        ctx.export("albSecurityGroupId", albSecurityGroup.id());
    }
}
