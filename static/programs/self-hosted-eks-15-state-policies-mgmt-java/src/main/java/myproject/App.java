package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.s3.Bucket;
import com.pulumi.aws.s3.BucketArgs;
import com.pulumi.resources.CustomResourceOptions;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        var baseName = ctx.config().require("baseName");
        var protect = CustomResourceOptions.builder().protect(true).build();

        var checkpointsBucket = new Bucket(baseName + "-checkpoints", BucketArgs.Empty, protect);
        var policypacksBucket = new Bucket(baseName + "-policypacks", BucketArgs.Empty, protect);
        var eventsBucket = new Bucket(baseName + "-events", BucketArgs.Empty, protect);

        ctx.export("checkpointsS3BucketName", checkpointsBucket.bucket());
        ctx.export("policyPacksS3BucketName", policypacksBucket.bucket());
        ctx.export("eventsS3BucketName", eventsBucket.bucket());
    }
}
