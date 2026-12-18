using System.Collections.Generic;
using Pulumi;
using Aws = Pulumi.Aws;

return await Deployment.RunAsync(() =>
{
    var baseName = new Config().Require("baseName");
    var protect = new CustomResourceOptions { Protect = true };

    var escBucket = new Aws.S3.Bucket($"{baseName}-esc", new(), protect);

    return new Dictionary<string, object?>
    {
        ["escBucketName"] = escBucket.BucketName,
    };
});
