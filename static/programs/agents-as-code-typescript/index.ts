import * as pulumi from "@pulumi/pulumi";
import * as pulumiservice from "@pulumi/pulumiservice";

const config = new pulumi.Config();
const orgName = pulumi.getOrganization();

const agent = new pulumiservice.api.agents.Definition("agent", {
    orgName,
    name: "deployment-troubleshooting",
    displayName: "Deployment Troubleshooting",
    purpose: "Explain why a stack update failed and suggest the next step.",
    customInstructions: [
        "Read the failed update that triggered this task and quote the error that explains the failure.",
        "Identify the affected resource if the update names one.",
        "Suggest a fix, or say what additional information you need to diagnose the failure.",
    ].join(" "),
    roleId: config.require("agentRoleId"),
});

new pulumiservice.api.AgentAutomationV2("failed-update", {
    orgName,
    name: "diagnose-failed-updates",
    kind: "triggered",
    trigger: {
        type: "stack_operation",
        quietPeriodSeconds: 30,
        stacks: [{
            routingProject: config.require("watchedProject"),
            name: config.require("watchedStack"),
        }],
        operations: ["update"],
        results: ["failed"],
    },
    task: {
        agentDefinitionId: agent.definitionID,
        toolExecutionMode: "cloud",
        message: {
            type: "user_message",
            content: "Diagnose the failed stack update.",
        },
    },
});
