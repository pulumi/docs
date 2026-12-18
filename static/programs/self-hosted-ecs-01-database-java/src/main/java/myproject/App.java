package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.ec2.SecurityGroup;
import com.pulumi.aws.ec2.SecurityGroupArgs;
import com.pulumi.aws.rds.Cluster;
import com.pulumi.aws.rds.ClusterArgs;
import com.pulumi.aws.rds.ClusterInstance;
import com.pulumi.aws.rds.ClusterInstanceArgs;
import com.pulumi.aws.rds.SubnetGroup;
import com.pulumi.aws.rds.SubnetGroupArgs;
import com.pulumi.random.RandomId;
import com.pulumi.random.RandomIdArgs;
import com.pulumi.random.RandomPassword;
import com.pulumi.random.RandomPasswordArgs;
import com.pulumi.resources.CustomResourceOptions;

import java.util.List;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    @SuppressWarnings("unchecked")
    public static void stack(Context ctx) {
        var config = ctx.config();
        var subnetIds = (List<String>) config.requireObject("dbSubnetIds", List.class);
        var instanceCount = config.getInteger("dbInstanceCount").orElse(2);
        var instanceType = config.get("dbInstanceType").orElse("db.r6g.large");
        var engine = "aurora-mysql";
        var engineVersion = "8.0.mysql_aurora.3.12.0";
        var protect = CustomResourceOptions.builder().protect(true).build();

        var securityGroup = new SecurityGroup("pulumi-db", SecurityGroupArgs.builder()
            .vpcId(config.require("vpcId"))
            .description("Self-hosted Pulumi Cloud database")
            .build());

        var subnetGroup = new SubnetGroup("pulumi-db", SubnetGroupArgs.builder()
            .subnetIds(subnetIds)
            .build());

        var password = new RandomPassword("pulumi-db", RandomPasswordArgs.builder()
            .length(16)
            .overrideSpecial("_")
            .special(true)
            .build());

        var finalSnapshotId = new RandomId("pulumi-db-final-snapshot", RandomIdArgs.builder()
            .prefix("snapshot-")
            .byteLength(6)
            .build());

        var cluster = new Cluster("pulumi-db", ClusterArgs.builder()
            .engine(engine)
            .engineVersion(engineVersion)
            .databaseName("pulumi")
            .masterUsername("pulumi")
            .masterPassword(password.result())
            .dbSubnetGroupName(subnetGroup.name())
            .vpcSecurityGroupIds(securityGroup.id().applyValue(List::of))
            .storageEncrypted(true)
            .backupRetentionPeriod(7)
            .copyTagsToSnapshot(true)
            .finalSnapshotIdentifier(finalSnapshotId.hex())
            .build(), protect);

        for (var i = 0; i < instanceCount; i++) {
            new ClusterInstance("pulumi-db-" + i, ClusterInstanceArgs.builder()
                .clusterIdentifier(cluster.id())
                .engine(engine)
                .engineVersion(engineVersion)
                .instanceClass(instanceType)
                .build(), protect);
        }

        ctx.export("dbEndpoint", cluster.endpoint());
        ctx.export("dbUsername", cluster.masterUsername());
        ctx.export("dbPassword", password.result().asSecret());
        ctx.export("dbSecurityGroupId", securityGroup.id());
    }
}
