package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.gcp.serviceaccount.Account;
import com.pulumi.gcp.serviceaccount.AccountArgs;
import com.pulumi.gcp.sql.Database;
import com.pulumi.gcp.sql.DatabaseArgs;
import com.pulumi.gcp.sql.DatabaseInstance;
import com.pulumi.gcp.sql.DatabaseInstanceArgs;
import com.pulumi.gcp.sql.User;
import com.pulumi.gcp.sql.UserArgs;
import com.pulumi.gcp.sql.inputs.DatabaseInstanceSettingsArgs;
import com.pulumi.gcp.sql.inputs.DatabaseInstanceSettingsBackupConfigurationArgs;
import com.pulumi.gcp.sql.inputs.DatabaseInstanceSettingsIpConfigurationArgs;
import com.pulumi.gcp.storage.Bucket;
import com.pulumi.gcp.storage.BucketArgs;
import com.pulumi.gcp.storage.BucketIAMMember;
import com.pulumi.gcp.storage.BucketIAMMemberArgs;
import com.pulumi.gcp.storage.HmacKey;
import com.pulumi.gcp.storage.HmacKeyArgs;
import com.pulumi.random.RandomPassword;
import com.pulumi.random.RandomPasswordArgs;
import com.pulumi.resources.CustomResourceOptions;

import java.util.LinkedHashMap;
import java.util.List;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        var config = ctx.config();
        var networkId = config.require("networkId");
        var dbInstanceType = config.get("dbInstanceType").orElse("db-custom-2-7680");
        var dbUser = config.get("dbUser").orElse("pulumiadmin");
        var protect = CustomResourceOptions.builder().protect(true).build();

        var buckets = new LinkedHashMap<String, Bucket>();
        for (var name : List.of("checkpoints", "policypacks", "esc")) {
            buckets.put(name, new Bucket("pulumi-" + name, BucketArgs.builder()
                .location("US")
                .uniformBucketLevelAccess(true)
                .build(), protect));
        }

        var serviceAccount = new Account("pulumi-api", AccountArgs.builder()
            .accountId("pulumi-selfhosted-api")
            .displayName("Self-hosted Pulumi Cloud API")
            .build(), protect);

        buckets.forEach((name, bucket) -> new BucketIAMMember("pulumi-api-" + name, BucketIAMMemberArgs.builder()
            .bucket(bucket.name())
            .role("roles/storage.objectAdmin")
            .member(serviceAccount.email().applyValue(e -> "serviceAccount:" + e))
            .build()));

        var hmacKey = new HmacKey("pulumi-api", HmacKeyArgs.builder()
            .serviceAccountEmail(serviceAccount.email())
            .build());

        var dbInstance = new DatabaseInstance("pulumi", DatabaseInstanceArgs.builder()
            .databaseVersion("MYSQL_8_0")
            .deletionProtection(true)
            .settings(DatabaseInstanceSettingsArgs.builder()
                .tier(dbInstanceType)
                .availabilityType("REGIONAL")
                .ipConfiguration(DatabaseInstanceSettingsIpConfigurationArgs.builder()
                    .ipv4Enabled(false)
                    .privateNetwork(networkId)
                    .sslMode("ALLOW_UNENCRYPTED_AND_ENCRYPTED")
                    .build())
                .backupConfiguration(DatabaseInstanceSettingsBackupConfigurationArgs.builder()
                    .enabled(true)
                    .binaryLogEnabled(true)
                    .startTime("03:00")
                    .build())
                .build())
            .build(), protect);

        var dbPassword = new RandomPassword("db-password", RandomPasswordArgs.builder()
            .length(20)
            .special(false)
            .build());

        var user = new User("pulumi", UserArgs.builder()
            .instance(dbInstance.name())
            .name(dbUser)
            .host("%")
            .password(dbPassword.result())
            .build(), protect);

        new Database("pulumi", DatabaseArgs.builder()
            .instance(dbInstance.name())
            .name("pulumi")
            .build(), protect);

        ctx.export("checkpointBucketName", buckets.get("checkpoints").name());
        ctx.export("policyBucketName", buckets.get("policypacks").name());
        ctx.export("escBucketName", buckets.get("esc").name());
        ctx.export("storageAccessKeyId", hmacKey.accessId());
        ctx.export("storageSecretAccessKey", hmacKey.secret().asSecret());
        ctx.export("dbHost", dbInstance.privateIpAddress());
        ctx.export("dbLogin", user.name());
        ctx.export("dbPassword", dbPassword.result().asSecret());
    }
}
