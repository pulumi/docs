import * as pulumi from "@pulumi/pulumi";
import * as aws from "@pulumi/aws";
import * as random from "@pulumi/random";

const config = new pulumi.Config();
const vpcId = config.require("vpcId");
const subnetIds = config.requireObject<string[]>("dbSubnetIds");
const instanceCount = config.getNumber("dbInstanceCount") ?? 2;
const instanceType = config.get("dbInstanceType") ?? "db.r6g.large";
const engine = "aurora-mysql";
const engineVersion = "8.0.mysql_aurora.3.12.0";

const securityGroup = new aws.ec2.SecurityGroup("pulumi-db", {
    vpcId: vpcId,
    description: "Self-hosted Pulumi Cloud database",
});

const subnetGroup = new aws.rds.SubnetGroup("pulumi-db", {
    subnetIds: subnetIds,
});

const password = new random.RandomPassword("pulumi-db", {
    length: 16,
    overrideSpecial: "_",
    special: true,
});

const finalSnapshotId = new random.RandomId("pulumi-db-final-snapshot", {
    prefix: "snapshot-",
    byteLength: 6,
});

const cluster = new aws.rds.Cluster("pulumi-db", {
    engine: engine,
    engineVersion: engineVersion,
    databaseName: "pulumi",
    masterUsername: "pulumi",
    masterPassword: password.result,
    dbSubnetGroupName: subnetGroup.name,
    vpcSecurityGroupIds: [securityGroup.id],
    storageEncrypted: true,
    backupRetentionPeriod: 7,
    copyTagsToSnapshot: true,
    finalSnapshotIdentifier: finalSnapshotId.hex,
}, { protect: true });

for (let i = 0; i < instanceCount; i++) {
    new aws.rds.ClusterInstance(`pulumi-db-${i}`, {
        clusterIdentifier: cluster.id,
        engine: engine,
        engineVersion: engineVersion,
        instanceClass: instanceType,
    }, { protect: true });
}

export const dbEndpoint = cluster.endpoint;
export const dbUsername = cluster.masterUsername;
export const dbPassword = pulumi.secret(password.result);
export const dbSecurityGroupId = securityGroup.id;
