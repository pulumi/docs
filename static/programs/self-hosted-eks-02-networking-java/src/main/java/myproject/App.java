package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;

import java.util.List;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    @SuppressWarnings("unchecked")
    public static void stack(Context ctx) {
        var config = ctx.config();

        ctx.export("clusterName", config.require("eksClusterName"));
        ctx.export("vpcId", config.require("vpcId"));
        ctx.export("publicSubnetIds", config.requireObject("publicSubnetIds", List.class));
        ctx.export("privateSubnetIds", config.requireObject("privateSubnetIds", List.class));
    }
}
