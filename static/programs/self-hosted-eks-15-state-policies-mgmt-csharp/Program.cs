using System.Collections.Generic;
using Pulumi;
using Aws = Pulumi.Aws;

return await Deployment.RunAsync(() =>
{
    var baseName = new Config().Require("baseName");
    var protect = new CustomResourceOptions { Protect = true };

    var checkpointsBucket = new Aws.S3.Bucket($"{baseName}-checkpoints", new(), protect);
    var policypacksBucket = new Aws.S3.Bucket($"{baseName}-policypacks", new(), protect);
    var eventsBucket = new Aws.S3.Bucket($"{baseName}-events", new(), protect);

    return new Dictionary<string, object?>
    {
        ["checkpointsS3BucketName"] = checkpointsBucket.BucketName,
        ["policyPacksS3BucketName"] = policypacksBucket.BucketName,
        ["eventsS3BucketName"] = eventsBucket.BucketName,
    };
});
