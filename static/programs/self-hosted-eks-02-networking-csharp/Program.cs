using System.Collections.Generic;
using Pulumi;

return await Deployment.RunAsync(() =>
{
    var config = new Config();

    return new Dictionary<string, object?>
    {
        ["clusterName"] = config.Require("eksClusterName"),
        ["vpcId"] = config.Require("vpcId"),
        ["publicSubnetIds"] = config.RequireObject<string[]>("publicSubnetIds"),
        ["privateSubnetIds"] = config.RequireObject<string[]>("privateSubnetIds"),
    };
});
