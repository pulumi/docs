package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.deployment.Deployment;
import com.pulumi.pulumiservice.api.AgentAutomationV2;
import com.pulumi.pulumiservice.api.AgentAutomationV2Args;
import com.pulumi.pulumiservice.api_agents.Definition;
import com.pulumi.pulumiservice.api_agents.DefinitionArgs;
import java.util.List;
import java.util.Map;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        final var config = ctx.config();
        final var orgName = Deployment.getInstance().getOrganizationName();

        final var agent = new Definition("agent", DefinitionArgs.builder()
            .orgName(orgName)
            .name("deployment-troubleshooting")
            .displayName("Deployment Troubleshooting")
            .purpose("Explain why a stack update failed and suggest the next step.")
            .customInstructions(String.join(" ",
                "Read the failed update that triggered this task and quote the error that explains the failure.",
                "Identify the affected resource if the update names one.",
                "Suggest a fix, or say what additional information you need to diagnose the failure."))
            .roleId(config.require("agentRoleId"))
            .build());

        new AgentAutomationV2("failed-update", AgentAutomationV2Args.builder()
            .orgName(orgName)
            .name("diagnose-failed-updates")
            .kind("triggered")
            .trigger(Map.of(
                "type", "stack_operation",
                "quietPeriodSeconds", 30,
                "stacks", List.of(Map.of(
                    "routingProject", config.require("watchedProject"),
                    "name", config.require("watchedStack"))),
                "operations", List.of("update"),
                "results", List.of("failed")))
            .task(Map.of(
                "agentDefinitionId", agent.definitionID(),
                "toolExecutionMode", "cloud",
                "message", Map.of(
                    "type", "user_message",
                    "content", "Diagnose the failed stack update.")))
            .build());
    }
}
