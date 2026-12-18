import json

import pulumi
import pulumi_aws as aws

config = pulumi.Config()
base_name = config.require("baseName")


def assume_role_policy(service):
    return json.dumps({
        "Version": "2012-10-17",
        "Statement": [{
            "Action": "sts:AssumeRole",
            "Effect": "Allow",
            "Principal": {"Service": service},
        }],
    })


eks_service_role = aws.iam.Role(f"{base_name}-eksRole",
    description="Allows EKS to manage clusters on your behalf.",
    assume_role_policy=assume_role_policy("eks.amazonaws.com"))

aws.iam.RolePolicyAttachment(f"{base_name}-eksClusterPolicy",
    role=eks_service_role.name,
    policy_arn="arn:aws:iam::aws:policy/AmazonEKSClusterPolicy")

eks_instance_role = aws.iam.Role(f"{base_name}-instanceRole",
    assume_role_policy=assume_role_policy("ec2.amazonaws.com"))

instance_policy_arns = [
    "arn:aws:iam::aws:policy/AmazonEC2ContainerRegistryReadOnly",
    "arn:aws:iam::aws:policy/AmazonEKSWorkerNodePolicy",
    "arn:aws:iam::aws:policy/AmazonEKS_CNI_Policy",
    "arn:aws:iam::aws:policy/AmazonS3FullAccess",
]
for i, policy_arn in enumerate(instance_policy_arns):
    aws.iam.RolePolicyAttachment(f"{base_name}-instancePolicy-{i}",
        role=eks_instance_role.name,
        policy_arn=policy_arn)

with open("alb-controller-policy.json") as f:
    alb_controller_policy = aws.iam.Policy(f"{base_name}-albControllerPolicy", policy=f.read())

aws.iam.RolePolicyAttachment(f"{base_name}-albControllerPolicy",
    role=eks_instance_role.name,
    policy_arn=alb_controller_policy.arn)

opensearch_policy = aws.iam.Policy(f"{base_name}-opensearchPolicy",
    policy=json.dumps({
        "Version": "2012-10-17",
        "Statement": [{"Action": ["es:*"], "Effect": "Allow", "Resource": "*"}],
    }))

aws.iam.RolePolicyAttachment(f"{base_name}-opensearchPolicy",
    role=eks_instance_role.name,
    policy_arn=opensearch_policy.arn)

database_monitoring_role = aws.iam.Role(f"{base_name}-databaseMonitoringRole",
    assume_role_policy=assume_role_policy("monitoring.rds.amazonaws.com"))

aws.iam.RolePolicyAttachment(f"{base_name}-databaseMonitoringPolicy",
    role=database_monitoring_role.name,
    policy_arn="arn:aws:iam::aws:policy/service-role/AmazonRDSEnhancedMonitoringRole")

pulumi.export("eksServiceRoleName", eks_service_role.name)
pulumi.export("eksServiceRoleArn", eks_service_role.arn)
pulumi.export("eksInstanceRoleName", eks_instance_role.name)
pulumi.export("eksInstanceRoleArn", eks_instance_role.arn)
pulumi.export("databaseMonitoringRoleArn", database_monitoring_role.arn)
