terraform {
  required_providers {
    pulumiservice = {
      source  = "pulumi/pulumi/pulumiservice"
      version = "1.10.1"
    }
  }
}

variable "agentRoleId" {
  type = string
}

variable "watchedProject" {
  type = string
}

variable "watchedStack" {
  type = string
}

resource "pulumiservice_api_agents_definition" "agent" {
  org_name     = pulumi.organization
  name         = "deployment-troubleshooting"
  display_name = "Deployment Troubleshooting"
  purpose      = "Explain why a stack update failed and suggest the next step."
  custom_instructions = join(" ", [
    "Read the failed update that triggered this task and quote the error that explains the failure.",
    "Identify the affected resource if the update names one.",
    "Suggest a fix, or say what additional information you need to diagnose the failure.",
  ])
  role_id = var.agentRoleId
}

resource "pulumiservice_api_agent_automation_v2" "failed-update" {
  org_name = pulumi.organization
  name     = "diagnose-failed-updates"
  kind     = "triggered"
  trigger = {
    "type"               = "stack_operation"
    "quietPeriodSeconds" = 30
    "stacks" = [{
      "routingProject" = var.watchedProject
      "name"           = var.watchedStack
    }]
    "operations" = ["update"]
    "results"    = ["failed"]
  }
  task = {
    "agentDefinitionId" = pulumiservice_api_agents_definition.agent.definition_id
    "toolExecutionMode" = "cloud"
    "message" = {
      "type"    = "user_message"
      "content" = "Diagnose the failed stack update."
    }
  }
}
