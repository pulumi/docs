package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.ec2.LaunchTemplate;
import com.pulumi.aws.ec2.LaunchTemplateArgs;
import com.pulumi.aws.ec2.inputs.LaunchTemplateMetadataOptionsArgs;
import com.pulumi.aws.eks.inputs.NodeGroupLaunchTemplateArgs;
import com.pulumi.aws.eks.inputs.NodeGroupScalingConfigArgs;
import com.pulumi.aws.eks.inputs.NodeGroupTaintArgs;
import com.pulumi.aws.iam.Role;
import com.pulumi.core.Output;
import com.pulumi.eks.Cluster;
import com.pulumi.eks.ClusterArgs;
import com.pulumi.eks.ManagedNodeGroup;
import com.pulumi.eks.ManagedNodeGroupArgs;
import com.pulumi.eks.enums.AuthenticationMode;
import com.pulumi.resources.ComponentResourceOptions;
import com.pulumi.resources.StackReference;

import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    @SuppressWarnings("unchecked")
    static Output<List<String>> stringList(StackReference ref, String name) {
        return ref.requireOutput(name).applyValue(v -> ((List<Object>) v).stream()
            .map(Object::toString)
            .collect(Collectors.toList()));
    }

    static Output<String> string(StackReference ref, String name) {
        return ref.requireOutput(name).applyValue(Object::toString);
    }

    public static void stack(Context ctx) {
        var config = ctx.config();
        var baseName = config.require("baseName");
        var standardInstanceType = config.get("standardNodeGroupInstanceType").orElse("t3.xlarge");
        var pulumiInstanceType = config.get("pulumiNodeGroupInstanceType").orElse("t3.xlarge");

        var org = ctx.organizationName();
        var stack = ctx.stackName();
        var iam = new StackReference(org + "/selfhosted-01-iam/" + stack);
        var network = new StackReference(org + "/selfhosted-02-networking/" + stack);

        var eksServiceRole = Role.get("eksServiceRole", string(iam, "eksServiceRoleName"), null, null);
        var eksInstanceRole = Role.get("eksInstanceRole", string(iam, "eksInstanceRoleName"), null, null);
        var privateSubnetIds = stringList(network, "privateSubnetIds");
        var tags = Map.of("Project", "pulumi-k8s-aws-cluster", "Owner", "pulumi");

        var cluster = new Cluster(baseName, ClusterArgs.builder()
            .name(string(network, "clusterName"))
            .authenticationMode(AuthenticationMode.Api)
            .serviceRole(eksServiceRole)
            .instanceRole(eksInstanceRole)
            .vpcId(string(network, "vpcId"))
            .publicSubnetIds(stringList(network, "publicSubnetIds"))
            .privateSubnetIds(privateSubnetIds)
            .nodeAssociatePublicIpAddress(false)
            .skipDefaultNodeGroup(true)
            .version(config.get("clusterVersion").orElse("1.36"))
            .createOidcProvider(false)
            .enabledClusterLogTypes("api", "audit", "authenticator", "controllerManager", "scheduler")
            .tags(tags)
            .build(), ComponentResourceOptions.builder()
                .protect(true)
                .build());

        var launchTemplate = new LaunchTemplate(baseName + "-ng-managed-launch-template", LaunchTemplateArgs.builder()
            .vpcSecurityGroupIds(cluster.nodeSecurityGroupId().applyValue(List::of))
            .metadataOptions(LaunchTemplateMetadataOptionsArgs.builder()
                .httpTokens(config.get("httpTokens").orElse("required"))
                .httpPutResponseHopLimit(config.getInteger("httpPutResponseHopLimit").orElse(2))
                .build())
            .build());

        var launchTemplateSpec = NodeGroupLaunchTemplateArgs.builder()
            .id(launchTemplate.id())
            .version(launchTemplate.latestVersion().applyValue(String::valueOf))
            .build();

        new ManagedNodeGroup(baseName + "-ng-managed-standard", ManagedNodeGroupArgs.builder()
            .cluster(cluster)
            .instanceTypes(standardInstanceType)
            .launchTemplate(launchTemplateSpec)
            .nodeRoleArn(eksInstanceRole.arn())
            .subnetIds(privateSubnetIds)
            .scalingConfig(NodeGroupScalingConfigArgs.builder()
                .desiredSize(config.getInteger("standardNodeGroupDesiredCapacity").orElse(2))
                .minSize(config.getInteger("standardNodeGroupMinSize").orElse(2))
                .maxSize(config.getInteger("standardNodeGroupMaxSize").orElse(5))
                .build())
            .tags(tags)
            .build());

        new ManagedNodeGroup(baseName + "-ng-managed-pulumi", ManagedNodeGroupArgs.builder()
            .cluster(cluster)
            .instanceTypes(pulumiInstanceType)
            .launchTemplate(launchTemplateSpec)
            .nodeRoleArn(eksInstanceRole.arn())
            .subnetIds(privateSubnetIds)
            .scalingConfig(NodeGroupScalingConfigArgs.builder()
                .desiredSize(config.getInteger("pulumiNodeGroupDesiredCapacity").orElse(3))
                .minSize(config.getInteger("pulumiNodeGroupMinSize").orElse(3))
                .maxSize(config.getInteger("pulumiNodeGroupMaxSize").orElse(5))
                .build())
            .labels(Map.of("self-hosted-pulumi", "true"))
            .taints(NodeGroupTaintArgs.builder()
                .key("self-hosted-pulumi")
                .value("true")
                .effect("NO_SCHEDULE")
                .build())
            .tags(tags)
            .build());

        ctx.export("kubeconfig", Output.ofSecret(cluster.kubeconfigJson()));
        ctx.export("clusterName", cluster.eksCluster().applyValue(c -> c.name()));
        ctx.export("nodeSecurityGroupId", cluster.nodeSecurityGroupId());
        ctx.export("nodeGroupInstanceType", Output.of(pulumiInstanceType));
    }
}
