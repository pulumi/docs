---
title_tag: Recovery and limits for agent operations | Pulumi Docs
meta_desc: Recover from interrupted updates and mistakes, back up and restore state, stop a running agent, and know which commands to keep away from agents.
title: Recovery and limits
h1: Recovery and limits for agent operations
menu:
  ai:
    name: Recovery and limits
    parent: ai-best-practices
    identifier: ai-best-practices-recovery
    weight: 40
aliases: []
---

Assume an agent will eventually leave a stack in a state you didn't expect. You can limit the damage by keeping certain commands away from agents and backing up your state. You should also know how to recover from an interrupted update and how to stop an agent that's running.

## Commands to keep from agents

Use the agent's Pulumi Cloud role and credentials to restrict these commands. Approval modes don't check every shell command, and telling an agent not to run something doesn't stop it from doing so.

| Command | Why to keep it from an agent |
| --- | --- |
| `pulumi destroy` | Deletes the resources in a stack. |
| `pulumi refresh` without `--preview-only` | Writes what it finds in the cloud into the state file. Decide whether to remediate or adopt drift before you run it. |
| `pulumi cancel` | Revokes the lease on a stack. If you cancel another update, that update fails immediately. |
| `pulumi stack import` | Replaces a stack's state with the imported state, and removes pending operations from it. |
| `pulumi stack rm --force` | Removes the state file even when the stack still has resources. |
| `pulumi state` commands | Edit state directly. See [Editing state files](/docs/iac/operations/stack-management/editing-state-files/). |

The [RBAC scopes reference](/docs/administration/reference/rbac-scopes/) lists the stack scopes, such as `stack:cancel_update`, `stack:import`, and `stack:delete`. Leave any scopes the agent doesn't need out of its role. For commands that act on a cloud account, the only limit is the credentials the agent holds, so scope those as described in [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/).

To let an agent check for drift safely, have it run `pulumi refresh --preview-only`, which doesn't change state or cloud resources.

## Interrupted updates and pending operations

If a network partition, a killed process, or a crash interrupts the CLI during an update, the engine may have started an operation without recording whether it finished. The next update warns you about pending operations, and there may be resources in your cloud account that Pulumi doesn't know about.

Don't let an agent clear these on its own. If it hits one of these warnings, have it stop, report the pending operations and the resources involved, and leave the rest to a person.

To repair the stack, first check in your cloud provider whether each interrupted operation completed, then run `pulumi refresh`. You have to run it interactively to clear a pending create. See [Interrupted updates](/docs/iac/operations/troubleshooting/interrupted-updates/).

## Locks and conflicts

Pulumi Cloud uses a lease to allow only one update per stack at a time. A `409` conflict means that another update holds the lease, or that an earlier one crashed without releasing it. You can revoke the lease with `pulumi cancel`, but if the other update is still running, that makes it fail.

If you keep seeing conflicts, there's usually more than one `pulumi up` reaching the same stack, such as one from an agent and one from a pipeline. Canceling and retrying won't fix that, so set things up to run one update at a time per stack. See [Update conflicts](/docs/iac/operations/troubleshooting/update-conflicts/).

## Back up and restore state

Back up the state of your critical stacks, and use an identity other than the agent's to do it.

1. Export the state on a schedule with [`pulumi stack export`](/docs/iac/cli/commands/pulumi_stack_export/):

    ```bash
    pulumi stack export --file state.json
    ```

    Secret values stay encrypted in the exported file unless you pass `--show-secrets`. Store the file as carefully as you store the stack's secrets.

1. To restore from a file, use [`pulumi stack import`](/docs/iac/cli/commands/pulumi_stack_import/). Importing removes pending operations from the state, so confirm the result of any interrupted operation in your cloud provider first.

If you use a [DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/), you're responsible for backing up and recovering the underlying storage yourself.

### Restore a deleted stack

{{< pulumi-cloud "restore-deleted-stacks" />}}

An organization administrator can restore a deleted stack from the console. [Restoring a deleted stack](/docs/iac/operations/stack-management/restoring-deleted-stacks/) brings back the stack's state file and update history. It doesn't re-create cloud resources that a `pulumi destroy` removed. Only the last 25 deleted stacks in an organization are available for self-service restore.

## Stop a running agent

Learn how to stop each kind of agent before you need to:

- For a Pulumi Agent, select **Pause** on the agent's page to prevent new tasks and block further work in existing tasks. Pausing doesn't cancel work that's already executing. To cancel it, open the running task and select **Cancel**. Deleting an agent also doesn't cancel running work. See [Manage and troubleshoot agents](/docs/ai/agents/manage/#pause-future-work-and-stop-current-work).
- For a Neo task, select **Cancel** beside the message box. See [Work with tasks](/docs/ai/agents/tasks/#interruptions-and-resuming).
- For a harness, stop the process, then revoke the agent's access. Deleting an access token immediately revokes its access, and all further operations that use it fail. For OIDC-issued tokens, remove or narrow the issuer's allow policy so that no new token can be issued.

Stopping an agent doesn't undo what it's already done, so check the stack afterward for pending operations and a held lease.

## Next steps

- [Support and incident workflows](/docs/ai/guides/best-practices/support-and-incident-workflows/)
- [Protect critical stacks](/docs/ai/guides/best-practices/protect-critical-stacks/)
