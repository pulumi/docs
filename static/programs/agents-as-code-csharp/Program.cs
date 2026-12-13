using System.Collections.Generic;
using Pulumi;
using PulumiService = Pulumi.PulumiService;

return await Deployment.RunAsync(() =>
{
    var config = new Config();
    var orgName = Deployment.Instance.OrganizationName;

    var agent = new PulumiService.Api.Agents.Definition("agent", new()
    {
        OrgName = orgName,
        Name = "deployment-troubleshooting",
        DisplayName = "Deployment Troubleshooting",
        Purpose = "Explain why a stack update failed and suggest the next step.",
        CustomInstructions = string.Join(" ", new[]
        {
            "Read the failed update that triggered this task and quote the error that explains the failure.",
            "Identify the affected resource if the update names one.",
            "Suggest a fix, or say what additional information you need to diagnose the failure.",
        }),
        RoleId = config.Require("agentRoleId"),
    });

    new PulumiService.Api.AgentAutomationV2("failed-update", new()
    {
        OrgName = orgName,
        Name = "diagnose-failed-updates",
        Kind = "triggered",
        Trigger = new Dictionary<string, object?>
        {
            ["type"] = "stack_operation",
            ["quietPeriodSeconds"] = 30,
            ["stacks"] = new[]
            {
                new Dictionary<string, object?>
                {
                    ["routingProject"] = config.Require("watchedProject"),
                    ["name"] = config.Require("watchedStack"),
                },
            },
            ["operations"] = new[] { "update" },
            ["results"] = new[] { "failed" },
        },
        Task = new Dictionary<string, object?>
        {
            ["agentDefinitionId"] = agent.DefinitionID,
            ["toolExecutionMode"] = "cloud",
            ["message"] = new Dictionary<string, object?>
            {
                ["type"] = "user_message",
                ["content"] = "Diagnose the failed stack update.",
            },
        },
    });
});
