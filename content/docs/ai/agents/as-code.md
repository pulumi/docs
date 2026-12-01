---
title: Define an agent in code
title_tag: Define an agent in code | Pulumi Agents
h1: Define an agent in code
pulumi_cloud_feature: pulumi-agents
meta_desc: Define a Pulumi Cloud agent and a failed stack update trigger in a Pulumi program.
menu:
    ai:
        name: Define an agent in code
        parent: ai-agents-create-manage
        identifier: ai-agents-as-code
        weight: 22
---

Define an agent and its trigger in the same Pulumi program so your team can review changes to both in a pull request. In this example, a failed stack update starts a task for the deployment troubleshooting agent. The agent reads the update and records what failed and what to try next in the task.

<span id="define-the-agent"></span>
<span id="add-a-schedule-or-event"></span>

The program reads three values from the stack's [Pulumi ESC environment](/docs/esc/guides/pulumi-iac/). `watchedProject` and `watchedStack` identify the stack to monitor. `agentRoleId` identifies the Pulumi Cloud role that lets the agent read the stack's updates.

{{< example-program path="agents-as-code" languages="typescript,python,go,csharp,java,yaml,hcl:main.tf:" >}}

<span id="deploy-and-update-the-agent"></span>

Run `pulumi up` to create both resources. After the next failed update, open **diagnose-failed-updates** under **Agents** > **Automations** in Pulumi Cloud. Select the task under **All runs** to read the diagnosis.
