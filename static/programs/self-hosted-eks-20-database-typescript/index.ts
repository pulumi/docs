import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";
import * as random from "@pulumi/random";

const config = new pulumi.Config();
const replicas = config.getNumber("dbReplicas") ?? 2;
const instanceType = config.get("dbInstanceType") ?? "db.r5.large";

const org = pulumi.getOrganization();
const stack = pulumi.getStack();
const iam = new pulumi.StackReference(`${org}/selfhosted-01-iam/${stack}`);
const network = new pulumi.StackReference(`${org}/selfhosted-02-networking/${stack}`);
const cluster = new pulumi.StackReference(`${org}/selfhosted-05-ekscluster/${stack}`);

const tags = { Project: "pulumi-k8s-aws-cluster", Owner: "pulumi" };
const engine = "aurora-mysql";
const engineVersion = "8.0.mysql_aurora.3.12.0";

const password = new random.RandomPassword("rds-aurora-db-password", {
    length: 16,
    overrideSpecial: "_",
    special: true,
});

const subnetGroup = new aws.rds.SubnetGroup("rds-aurora-db-subnets", {
    subnetIds: network.requireOutput("privateSubnetIds"),
    tags: tags,
});

const finalSnapshotIdentifier = new random.RandomId("rds-aurora-db-final-snapshot-identifier", {
    prefix: "snapshot-",
    byteLength: 6,
});

const db = new aws.rds.Cluster("rds-aurora-db-cluster", {
    backupRetentionPeriod: 7,
    databaseName: "pulumi",
    copyTagsToSnapshot: true,
    dbSubnetGroupName: subnetGroup.id,
    engine: engine,
    engineVersion: engineVersion,
    masterUsername: "pulumi",
    masterPassword: password.result,
    storageEncrypted: true,
    vpcSecurityGroupIds: [cluster.requireOutput("nodeSecurityGroupId")],
    finalSnapshotIdentifier: finalSnapshotIdentifier.hex,
    tags: tags,
}, {
    protect: true,
});

const parameterGroup = new aws.rds.ParameterGroup("database-instance-options", {
    family: "aurora-mysql8.0",
    parameters: [
        { name: "slow_query_log", value: "1" },
        { name: "long_query_time", value: "4.9" },
        { name: "log_queries_not_using_indexes", value: "1" },
        { name: "general_log", value: "1" },
        { name: "log_output", value: "FILE" },
        {
            name: "sql_mode",
            value: "ONLY_FULL_GROUP_BY,STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION",
        },
    ],
    tags: tags,
});

for (let i = 0; i < replicas; i++) {
    new aws.rds.ClusterInstance(`databaseInstance-${i}`, {
        clusterIdentifier: db.id,
        engine: engine,
        engineVersion: engineVersion,
        instanceClass: instanceType,
        dbParameterGroupName: parameterGroup.name,
        monitoringInterval: 5,
        monitoringRoleArn: iam.requireOutput("databaseMonitoringRoleArn"),
        tags: tags,
    }, {
        protect: true,
    });
}

export const dbConn = {
    host: db.endpoint,
    port: db.port.apply(port => port.toString()),
    username: db.masterUsername,
    password: pulumi.secret(password.result),
};
