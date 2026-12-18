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

        var escBucket = new Bucket(baseName + "-esc", BucketArgs.Empty, protect);

        ctx.export("escBucketName", escBucket.bucket());
    }
}
