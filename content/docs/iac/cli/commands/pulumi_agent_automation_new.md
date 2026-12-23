---
# This file is auto-generated from github.com/pulumi/pulumi/v3/pkg/cmd/pulumi/markdown
title: "pulumi agent automation new | CLI commands"
aliases:
  - /docs/reference/cli/pulumi_agent_automation_new/
  - /docs/iac/cli/commands/pulumi_agent_automation_create/
  - /docs/reference/cli/pulumi_agent_automation_create/
  - /docs/iac/cli/commands/pulumi_agent_automation_setup/
  - /docs/reference/cli/pulumi_agent_automation_setup/
meta_desc: "Reference for the pulumi agent automation new command: create a scheduled or triggered automation. Usage, flags, and examples for the Pulumi CLI."
---



[EXPERIMENTAL] Create a scheduled or triggered automation

## Synopsis

[EXPERIMENTAL] Create a scheduled or triggered automation.

Creates an automation that starts a task for an agent, with the given prompt. Pass one of
--schedule, --webhook, or --stack-operation to choose what starts the tasks. That choice
can't change after the automation is created.

A webhook automation prints the URL to send events to, and a secret that authenticates
them. The secret is shown only once.

```
pulumi agent automation new [flags]
```

## Examples

```
  # Start a task every Monday at 09:00 UTC
  pulumi agent automation new --name "Weekly drift check" --agent drift-fixer \
      --prompt "Check the production stacks for drift" --schedule "0 9 * * 1"

  # Start a task when an update of a stack fails
  pulumi agent automation new --name "Explain failed updates" --agent troubleshooter \
      --prompt "Explain why the update failed" --stack-operation \
      --stack acme/web/prod --operation update --result failed

  # Start a task when Datadog sends an alert
  pulumi agent automation new --name "Investigate alerts" --agent on-call \
      --prompt "Investigate this alert" --webhook datadog
```

## Options

```
      --agent string            The name of the agent that runs the automation's tasks
  -h, --help                    help for new
      --name string             A name for the automation
      --operation stringArray   A stack operation that starts a task when it finishes; may be repeated. One of: update, preview, refresh, destroy, import, rename, detect-drift, remediate-drift
      --org string              The organization that owns the automation. Defaults to the default organization
      --output string           Output format. Supported values are: default and json (default "default")
      --prompt string           What each task that the automation starts should do
      --quiet-period int        For a webhook or stack operations, the seconds without a new event after which the next event starts a new task, from 1 to 3600 (default 30)
      --result stringArray      A result of the stack operation that starts a task; may be repeated. One of: succeeded, failed, canceled
      --schedule string         Start a task on a schedule, given as a five-field cron expression in UTC
      --stack stringArray       The name of a stack whose operations start a task; may be repeated
      --stack-operation         Start a task when an operation on a stack finishes; choose which with --stack, --operation, and --result
      --webhook string          Start a task when a webhook receives an event from this kind of sender: generic, pagerduty, datadog, honeycomb, sentry
```

## Options inherited from parent commands

```
      --color string                 Colorize output. Choices are: always, never, raw, auto (default "auto")
  -C, --cwd string                   Run pulumi as if it had been started in another directory
      --disable-integrity-checking   Disable integrity checking of checkpoint files
  -e, --emoji                        Enable emojis in the output
  -Q, --fully-qualify-stack-names    Show fully-qualified stack names
      --logflow                      Flow log settings to child processes (like plugins)
      --logtostderr                  Log to stderr instead of to files
      --memprofilerate int           Enable more precise (and expensive) memory allocation profiles by setting runtime.MemProfileRate
      --non-interactive              Disable interactive mode for all commands
      --otel-metrics string          Export CLI and descendant RSS as OpenTelemetry metrics (file:// for OTLP JSONL, grpc:// or https:// for collectors)
      --otel-traces string           Export OpenTelemetry traces to the specified endpoint. Use file:// for local JSON files, grpc:// or https:// for remote collectors
      --profiling string             Emit CPU and memory profiles and an execution trace to '[filename].[pid].{cpu,mem,trace}', respectively
      --tracing file:                Emit tracing to the specified endpoint. Use the file: scheme to write tracing data to a local file
  -v, --verbose int                  Enable verbose logging (e.g., v=3); anything >3 is very verbose
```

## SEE ALSO

* [pulumi agent automation](/docs/iac/cli/commands/pulumi_agent_automation/)	 - [EXPERIMENTAL] Manage scheduled and triggered automations

###### Auto generated by spf13/cobra on 23-Dec-2026
