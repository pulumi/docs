package main

import (
	"strings"

	"github.com/pulumi/pulumi-pulumiservice/sdk/go/pulumiservice/api"
	"github.com/pulumi/pulumi-pulumiservice/sdk/go/pulumiservice/api/agents"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)

func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		cfg := config.New(ctx, "")
		orgName := pulumi.String(ctx.Organization())

		agent, err := agents.NewDefinition(ctx, "agent", &agents.DefinitionArgs{
			OrgName:     orgName,
			Name:        pulumi.String("deployment-troubleshooting"),
			DisplayName: pulumi.String("Deployment Troubleshooting"),
			Purpose:     pulumi.String("Explain why a stack update failed and suggest the next step."),
			CustomInstructions: pulumi.String(strings.Join([]string{
				"Read the failed update that triggered this task and quote the error that explains the failure.",
				"Identify the affected resource if the update names one.",
				"Suggest a fix, or say what additional information you need to diagnose the failure.",
			}, " ")),
			RoleId: pulumi.String(cfg.Require("agentRoleId")),
		})
		if err != nil {
			return err
		}

		_, err = api.NewAgentAutomationV2(ctx, "failed-update", &api.AgentAutomationV2Args{
			OrgName: orgName,
			Name:    pulumi.String("diagnose-failed-updates"),
			Kind:    pulumi.String("triggered"),
			Trigger: pulumi.Any(map[string]interface{}{
				"type":               "stack_operation",
				"quietPeriodSeconds": 30,
				"stacks": []map[string]string{{
					"routingProject": cfg.Require("watchedProject"),
					"name":           cfg.Require("watchedStack"),
				}},
				"operations": []string{"update"},
				"results":    []string{"failed"},
			}),
			Task: pulumi.Any(map[string]interface{}{
				"agentDefinitionId": agent.DefinitionID,
				"toolExecutionMode": "cloud",
				"message": map[string]string{
					"type":    "user_message",
					"content": "Diagnose the failed stack update.",
				},
			}),
		})
		return err
	})
}
