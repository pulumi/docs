import pulumi

config = pulumi.Config()

pulumi.export("clusterName", config.require("eksClusterName"))
pulumi.export("vpcId", config.require("vpcId"))
pulumi.export("publicSubnetIds", config.require_object("publicSubnetIds"))
pulumi.export("privateSubnetIds", config.require_object("privateSubnetIds"))
