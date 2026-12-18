import pulumi
import pulumi_aws as aws
import pulumi_kubernetes as k8s

config = pulumi.Config()
base_name = config.require("baseName")

org = pulumi.get_organization()
stack = pulumi.get_stack()
network = pulumi.StackReference(f"{org}/selfhosted-02-networking/{stack}")
cluster = pulumi.StackReference(f"{org}/selfhosted-05-ekscluster/{stack}")

cluster_name = cluster.require_output("clusterName")
vpc_id = network.require_output("vpcId")
node_security_group_id = cluster.require_output("nodeSecurityGroupId")

provider = k8s.Provider("provider",
    kubeconfig=cluster.require_output("kubeconfig"),
    delete_unreachable=True)

aws.eks.Addon("coreDns",
    addon_name="coredns",
    cluster_name=cluster_name,
    addon_version="v1.11.4-eksbuild.2")

alb_security_group = aws.ec2.SecurityGroup(f"{base_name}-albSecurityGroup",
    vpc_id=vpc_id,
    revoke_rules_on_delete=True,
    tags=cluster_name.apply(lambda name: {
        "Name": f"{base_name}-albSecurityGroup",
        f"kubernetes.io/cluster/{name}": "owned",
    }))

aws.ec2.SecurityGroupRule(f"{base_name}-nodeAlbIngressRule",
    description="Allow ALBs to communicate with workers",
    type="ingress",
    from_port=0,
    to_port=65535,
    protocol="tcp",
    security_group_id=node_security_group_id,
    source_security_group_id=alb_security_group.id)

aws.ec2.SecurityGroupRule(f"{base_name}-albInternetEgressRule",
    description="Allow external internet access",
    type="egress",
    from_port=0,
    to_port=0,
    protocol="-1",
    cidr_blocks=["0.0.0.0/0"],
    security_group_id=alb_security_group.id)

for port in [80, 443]:
    aws.ec2.SecurityGroupRule(f"{base_name}-albInternetIngressRule-{port}",
        description=f"Allow internet clients to reach the ALBs on port {port}",
        type="ingress",
        from_port=port,
        to_port=port,
        protocol="tcp",
        cidr_blocks=["0.0.0.0/0"],
        security_group_id=alb_security_group.id)

alb_service_account = k8s.core.v1.ServiceAccount("albServiceAccount",
    metadata={"name": "aws-load-balancer-controller", "namespace": "kube-system"},
    opts=pulumi.ResourceOptions(provider=provider))

k8s.helm.v3.Release("albhelm",
    chart="aws-load-balancer-controller",
    version="1.10.1",
    namespace="kube-system",
    repository_opts={"repo": "https://aws.github.io/eks-charts"},
    values={
        "clusterName": cluster_name,
        "vpcId": vpc_id,
        "serviceAccount": {
            "create": False,
            "name": alb_service_account.metadata.name,
        },
    },
    opts=pulumi.ResourceOptions(provider=provider))

pulumi.export("albSecurityGroupId", alb_security_group.id)
