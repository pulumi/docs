import pulumi
import pulumi_pulumiservice as pulumiservice

config = pulumi.Config()
org_name = pulumi.get_organization()

agent = pulumiservice.api.agents.Definition("agent",
    org_name=org_name,
    name="deployment-troubleshooting",
    display_name="Deployment Troubleshooting",
    purpose="Explain why a stack update failed and suggest the next step.",
    custom_instructions=" ".join([
        "Read the failed update that triggered this task and quote the error that explains the failure.",
        "Identify the affected resource if the update names one.",
        "Suggest a fix, or say what additional information you need to diagnose the failure.",
    ]),
    role_id=config.require("agentRoleId"))

pulumiservice.api.AgentAutomationV2("failed-update",
    org_name=org_name,
    name="diagnose-failed-updates",
    kind="triggered",
    trigger={
        "type": "stack_operation",
        "quietPeriodSeconds": 30,
        "stacks": [{
            "routingProject": config.require("watchedProject"),
            "name": config.require("watchedStack"),
        }],
        "operations": ["update"],
        "results": ["failed"],
    },
    task={
        "agentDefinitionId": agent.definition_id,
        "toolExecutionMode": "cloud",
        "message": {
            "type": "user_message",
            "content": "Diagnose the failed stack update.",
        },
    })
