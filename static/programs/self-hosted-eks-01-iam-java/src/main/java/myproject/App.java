package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.iam.Policy;
import com.pulumi.aws.iam.PolicyArgs;
import com.pulumi.aws.iam.Role;
import com.pulumi.aws.iam.RoleArgs;
import com.pulumi.aws.iam.RolePolicyAttachment;
import com.pulumi.aws.iam.RolePolicyAttachmentArgs;
import com.pulumi.core.Output;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    static String assumeRolePolicy(String service) {
        return String.format(
            "{\"Version\": \"2012-10-17\", \"Statement\": [{\"Action\": \"sts:AssumeRole\", \"Effect\": \"Allow\", \"Principal\": {\"Service\": \"%s\"}}]}",
            service);
    }

    static void attach(String name, Role role, Output<String> policyArn) {
        new RolePolicyAttachment(name, RolePolicyAttachmentArgs.builder()
            .role(role.name())
            .policyArn(policyArn)
            .build());
    }

    public static void stack(Context ctx) {
        var baseName = ctx.config().require("baseName");

        var eksServiceRole = new Role(baseName + "-eksRole", RoleArgs.builder()
            .description("Allows EKS to manage clusters on your behalf.")
            .assumeRolePolicy(assumeRolePolicy("eks.amazonaws.com"))
            .build());
        attach(baseName + "-eksClusterPolicy", eksServiceRole,
            Output.of("arn:aws:iam::aws:policy/AmazonEKSClusterPolicy"));

        var eksInstanceRole = new Role(baseName + "-instanceRole", RoleArgs.builder()
            .assumeRolePolicy(assumeRolePolicy("ec2.amazonaws.com"))
            .build());

        var instancePolicyArns = List.of(
            "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
            "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
            "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",
            "arn:aws:iam::aws:policy/AmazonS3FullAccess");
        for (int i = 0; i < instancePolicyArns.size(); i++) {
            attach(baseName + "-instancePolicy-" + i, eksInstanceRole, Output.of(instancePolicyArns.get(i)));
        }

        String albPolicyDocument;
        try {
            albPolicyDocument = Files.readString(Path.of("alb-controller-policy.json"));
        } catch (IOException e) {
            throw new RuntimeException(e);
        }
        var albControllerPolicy = new Policy(baseName + "-albControllerPolicy", PolicyArgs.builder()
            .policy(albPolicyDocument)
            .build());
        attach(baseName + "-albControllerPolicy", eksInstanceRole, albControllerPolicy.arn());

        var opensearchPolicy = new Policy(baseName + "-opensearchPolicy", PolicyArgs.builder()
            .policy("{\"Version\": \"2012-10-17\", \"Statement\": [{\"Action\": [\"es:*\"], \"Effect\": \"Allow\", \"Resource\": \"*\"}]}")
            .build());
        attach(baseName + "-opensearchPolicy", eksInstanceRole, opensearchPolicy.arn());

        var databaseMonitoringRole = new Role(baseName + "-databaseMonitoringRole", RoleArgs.builder()
            .assumeRolePolicy(assumeRolePolicy("monitoring.rds.amazonaws.com"))
            .build());
        attach(baseName + "-databaseMonitoringPolicy", databaseMonitoringRole,
            Output.of("arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole"));

        ctx.export("eksServiceRoleName", eksServiceRole.name());
        ctx.export("eksServiceRoleArn", eksServiceRole.arn());
        ctx.export("eksInstanceRoleName", eksInstanceRole.name());
        ctx.export("eksInstanceRoleArn", eksInstanceRole.arn());
        ctx.export("databaseMonitoringRoleArn", databaseMonitoringRole.arn());
    }
}
