import pulumi
import pulumi_aws as aws
import pulumi_eks as eks

config = pulumi.Config()
base_name = config.require("baseName")
cluster_version = config.get("clusterVersion") or "1.34"
standard_instance_type = config.get("standardNodeGroupInstanceType") or "t3.xlarge"
pulumi_instance_type = config.get("pulumiNodeGroupInstanceType") or "t3.xlarge"

org = pulumi.get_organization()
stack = pulumi.get_stack()
iam = pulumi.StackReference(f"{org}/selfhosted-01-iam/{stack}")
network = pulumi.StackReference(f"{org}/selfhosted-02-networking/{stack}")

eks_service_role = aws.iam.Role.get("eksServiceRole", iam.require_output("eksServiceRoleName"))
eks_instance_role = aws.iam.Role.get("eksInstanceRole", iam.require_output("eksInstanceRoleName"))
private_subnet_ids = network.require_output("privateSubnetIds")
tags = {"Project": "pulumi-k8s-aws-cluster", "Owner": "pulumi"}

cluster = eks.Cluster(base_name,
    name=network.require_output("clusterName"),
    authentication_mode=eks.AuthenticationMode.API,
    service_role=eks_service_role,
    instance_role=eks_instance_role,
    vpc_id=network.require_output("vpcId"),
    public_subnet_ids=network.require_output("publicSubnetIds"),
    private_subnet_ids=private_subnet_ids,
    node_associate_public_ip_address=False,
    skip_default_node_group=True,
    version=cluster_version,
    create_oidc_provider=False,
    enabled_cluster_log_types=["api", "audit", "authenticator", "controllerManager", "scheduler"],
    tags=tags,
    opts=pulumi.ResourceOptions(protect=True))

launch_template = aws.ec2.LaunchTemplate(f"{base_name}-ng-managed-launch-template",
    vpc_security_group_ids=[cluster.node_security_group_id],
    metadata_options={
        "http_tokens": config.get("httpTokens") or "required",
        "http_put_response_hop_limit": config.get_int("httpPutResponseHopLimit") or 2,
    })

launch_template_spec = {
    "id": launch_template.id,
    "version": launch_template.latest_version.apply(str),
}

eks.ManagedNodeGroup(f"{base_name}-ng-managed-standard",
    cluster=cluster,
    instance_types=[standard_instance_type],
    launch_template=launch_template_spec,
    node_role_arn=eks_instance_role.arn,
    subnet_ids=private_subnet_ids,
    scaling_config={
        "desired_size": config.get_int("standardNodeGroupDesiredCapacity") or 2,
        "min_size": config.get_int("standardNodeGroupMinSize") or 2,
        "max_size": config.get_int("standardNodeGroupMaxSize") or 5,
    },
    tags=tags)

eks.ManagedNodeGroup(f"{base_name}-ng-managed-pulumi",
    cluster=cluster,
    instance_types=[pulumi_instance_type],
    launch_template=launch_template_spec,
    node_role_arn=eks_instance_role.arn,
    subnet_ids=private_subnet_ids,
    scaling_config={
        "desired_size": config.get_int("pulumiNodeGroupDesiredCapacity") or 3,
        "min_size": config.get_int("pulumiNodeGroupMinSize") or 3,
        "max_size": config.get_int("pulumiNodeGroupMaxSize") or 5,
    },
    labels={"self-hosted-pulumi": "true"},
    taints=[{"key": "self-hosted-pulumi", "value": "true", "effect": "NO_SCHEDULE"}],
    tags=tags)

pulumi.export("kubeconfig", pulumi.Output.secret(cluster.kubeconfig_json))
pulumi.export("clusterName", cluster.eks_cluster.name)
pulumi.export("region", aws.config.region)
pulumi.export("nodeSecurityGroupId", cluster.node_security_group_id)
pulumi.export("nodeGroupInstanceType", pulumi_instance_type)
