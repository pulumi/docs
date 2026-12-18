import * as pulumi from "@pulumi/pulumi";
import * as gcp from "@pulumi/gcp";
import * as random from "@pulumi/random";

const config = new pulumi.Config();
const networkId = config.require("networkId");
const dbInstanceType = config.get("dbInstanceType") ?? "db-custom-2-7680";
const dbUser = config.get("dbUser") ?? "pulumiadmin";

const bucket = (name: string) => new gcp.storage.Bucket(name, {
    location: "US",
    uniformBucketLevelAccess: true,
}, { protect: true });

const checkpointBucket = bucket("pulumi-checkpoints");
const policyBucket = bucket("pulumi-policypacks");
const escBucket = bucket("pulumi-esc");

const serviceAccount = new gcp.serviceaccount.Account("pulumi-api", {
    accountId: "pulumi-selfhosted-api",
    displayName: "Self-hosted Pulumi Cloud API",
}, { protect: true });

for (const [name, b] of [["checkpoints", checkpointBucket], ["policypacks", policyBucket], ["esc", escBucket]] as const) {
    new gcp.storage.BucketIAMMember(`pulumi-api-${name}`, {
        bucket: b.name,
        role: "roles/storage.objectAdmin",
        member: pulumi.interpolate`serviceAccount:${serviceAccount.email}`,
    });
}

const hmacKey = new gcp.storage.HmacKey("pulumi-api", {
    serviceAccountEmail: serviceAccount.email,
});

const dbInstance = new gcp.sql.DatabaseInstance("pulumi", {
    databaseVersion: "MYSQL_8_0",
    deletionProtection: true,
    settings: {
        tier: dbInstanceType,
        availabilityType: "REGIONAL",
        ipConfiguration: {
            ipv4Enabled: false,
            privateNetwork: networkId,
            sslMode: "ALLOW_UNENCRYPTED_AND_ENCRYPTED",
        },
        backupConfiguration: {
            enabled: true,
            binaryLogEnabled: true,
            startTime: "03:00",
        },
    },
}, { protect: true });

const dbAdminPassword = new random.RandomPassword("db-password", {
    length: 20,
    special: false,
});

const user = new gcp.sql.User("pulumi", {
    instance: dbInstance.name,
    name: dbUser,
    host: "%",
    password: dbAdminPassword.result,
}, { protect: true });

new gcp.sql.Database("pulumi", {
    instance: dbInstance.name,
    name: "pulumi",
}, { protect: true });

export const checkpointBucketName = checkpointBucket.name;
export const policyBucketName = policyBucket.name;
export const escBucketName = escBucket.name;
export const storageAccessKeyId = hmacKey.accessId;
export const storageSecretAccessKey = pulumi.secret(hmacKey.secret);
export const dbHost = dbInstance.privateIpAddress;
export const dbLogin = user.name;
export const dbPassword = pulumi.secret(dbAdminPassword.result);
