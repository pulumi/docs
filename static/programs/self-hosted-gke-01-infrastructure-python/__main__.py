import pulumi
import pulumi_gcp as gcp
import pulumi_random as random

config = pulumi.Config()
network_id = config.require("networkId")
db_instance_type = config.get("dbInstanceType") or "db-custom-2-7680"
db_user = config.get("dbUser") or "pulumiadmin"
protect = pulumi.ResourceOptions(protect=True)


def bucket(name):
    return gcp.storage.Bucket(name, location="US", uniform_bucket_level_access=True, opts=protect)


checkpoint_bucket = bucket("pulumi-checkpoints")
policy_bucket = bucket("pulumi-policypacks")
esc_bucket = bucket("pulumi-esc")

service_account = gcp.serviceaccount.Account(
    "pulumi-api",
    account_id="pulumi-selfhosted-api",
    display_name="Self-hosted Pulumi Cloud API",
    opts=protect,
)

for name, b in [("checkpoints", checkpoint_bucket), ("policypacks", policy_bucket), ("esc", esc_bucket)]:
    gcp.storage.BucketIAMMember(
        f"pulumi-api-{name}",
        bucket=b.name,
        role="roles/storage.objectAdmin",
        member=service_account.email.apply(lambda e: f"serviceAccount:{e}"),
    )

hmac_key = gcp.storage.HmacKey("pulumi-api", service_account_email=service_account.email)

db_instance = gcp.sql.DatabaseInstance(
    "pulumi",
    database_version="MYSQL_8_0",
    deletion_protection=True,
    settings={
        "tier": db_instance_type,
        "availability_type": "REGIONAL",
        "ip_configuration": {
            "ipv4_enabled": False,
            "private_network": network_id,
            "ssl_mode": "ALLOW_UNENCRYPTED_AND_ENCRYPTED",
        },
        "backup_configuration": {
            "enabled": True,
            "binary_log_enabled": True,
            "start_time": "03:00",
        },
    },
    opts=protect,
)

db_admin_password = random.RandomPassword("db-password", length=20, special=False)

user = gcp.sql.User(
    "pulumi",
    instance=db_instance.name,
    name=db_user,
    host="%",
    password=db_admin_password.result,
    opts=protect,
)

gcp.sql.Database("pulumi", instance=db_instance.name, name="pulumi", opts=protect)

pulumi.export("checkpointBucketName", checkpoint_bucket.name)
pulumi.export("policyBucketName", policy_bucket.name)
pulumi.export("escBucketName", esc_bucket.name)
pulumi.export("storageAccessKeyId", hmac_key.access_id)
pulumi.export("storageSecretAccessKey", pulumi.Output.secret(hmac_key.secret))
pulumi.export("dbHost", db_instance.private_ip_address)
pulumi.export("dbLogin", user.name)
pulumi.export("dbPassword", pulumi.Output.secret(db_admin_password.result))
