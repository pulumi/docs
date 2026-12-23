package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.rds.Cluster;
import com.pulumi.aws.rds.ClusterArgs;
import com.pulumi.aws.rds.ClusterInstance;
import com.pulumi.aws.rds.ClusterInstanceArgs;
import com.pulumi.aws.rds.ParameterGroup;
import com.pulumi.aws.rds.ParameterGroupArgs;
import com.pulumi.aws.rds.SubnetGroup;
import com.pulumi.aws.rds.SubnetGroupArgs;
import com.pulumi.aws.rds.enums.EngineType;
import com.pulumi.aws.rds.inputs.ParameterGroupParameterArgs;
import com.pulumi.core.Output;
import com.pulumi.random.RandomId;
import com.pulumi.random.RandomIdArgs;
import com.pulumi.random.RandomPassword;
import com.pulumi.random.RandomPasswordArgs;
import com.pulumi.resources.CustomResourceOptions;
import com.pulumi.resources.StackReference;

import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    static Output<String> string(StackReference ref, String name) {
        return ref.requireOutput(name).applyValue(Object::toString);
    }

    static ParameterGroupParameterArgs param(String name, String value) {
        return ParameterGroupParameterArgs.builder().name(name).value(value).build();
    }

    @SuppressWarnings("unchecked")
    public static void stack(Context ctx) {
        var config = ctx.config();
        var replicas = config.getInteger("dbReplicas").orElse(2);
        var instanceType = config.get("dbInstanceType").orElse("db.r5.large");

        var org = ctx.organizationName();
        var stack = ctx.stackName();
        var iam = new StackReference(org + "/selfhosted-01-iam/" + stack);
        var network = new StackReference(org + "/selfhosted-02-networking/" + stack);
        var cluster = new StackReference(org + "/selfhosted-05-ekscluster/" + stack);

        var tags = Map.of("Project", "pulumi-k8s-aws-cluster", "Owner", "pulumi");
        var engine = "aurora-mysql";
        var engineVersion = "8.0.mysql_aurora.3.12.0";
        var protect = CustomResourceOptions.builder().protect(true).build();

        var password = new RandomPassword("rds-aurora-db-password", RandomPasswordArgs.builder()
            .length(16)
            .overrideSpecial("_")
            .special(true)
            .build());

        var subnetGroup = new SubnetGroup("rds-aurora-db-subnets", SubnetGroupArgs.builder()
            .subnetIds(network.requireOutput("privateSubnetIds").applyValue(v -> ((List<Object>) v).stream()
                .map(Object::toString)
                .collect(Collectors.toList())))
            .tags(tags)
            .build());

        var finalSnapshotIdentifier = new RandomId("rds-aurora-db-final-snapshot-identifier", RandomIdArgs.builder()
            .prefix("snapshot-")
            .byteLength(6)
            .build());

        var db = new Cluster("rds-aurora-db-cluster", ClusterArgs.builder()
            .backupRetentionPeriod(7)
            .databaseName("pulumi")
            .copyTagsToSnapshot(true)
            .dbSubnetGroupName(subnetGroup.id())
            .engine(engine)
            .engineVersion(engineVersion)
            .masterUsername("pulumi")
            .masterPassword(password.result())
            .storageEncrypted(true)
            .vpcSecurityGroupIds(string(cluster, "nodeSecurityGroupId").applyValue(List::of))
            .finalSnapshotIdentifier(finalSnapshotIdentifier.hex())
            .tags(tags)
            .build(), protect);

        var parameterGroup = new ParameterGroup("database-instance-options", ParameterGroupArgs.builder()
            .family("aurora-mysql8.0")
            .parameters(
                param("slow_query_log", "1"),
                param("long_query_time", "4.9"),
                param("log_queries_not_using_indexes", "1"),
                param("general_log", "1"),
                param("log_output", "FILE"),
                param("sql_mode", "ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION"))
            .tags(tags)
            .build());

        for (int i = 0; i < replicas; i++) {
            new ClusterInstance("databaseInstance-" + i, ClusterInstanceArgs.builder()
                .clusterIdentifier(db.id())
                .engine(EngineType.AuroraMysql)
                .engineVersion(engineVersion)
                .instanceClass(instanceType)
                .dbParameterGroupName(parameterGroup.name())
                .monitoringInterval(5)
                .monitoringRoleArn(string(iam, "databaseMonitoringRoleArn"))
                .tags(tags)
                .build(), protect);
        }

        ctx.export("dbConn", Output.tuple(db.endpoint(), db.port(), db.masterUsername(), password.result())
            .applyValue(t -> Map.of(
                "host", t.t1,
                "port", String.valueOf(t.t2),
                "username", t.t3,
                "password", t.t4))
            .asSecret());
    }
}
