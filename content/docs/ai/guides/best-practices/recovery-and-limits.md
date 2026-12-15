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

Assume an agent will eventually leave a stack in a state you didn't expect. This page covers the commands to keep from agents, how to recover when an update is interrupted, how to back up state, and how to stop an agent that's running.

## Commands to keep from agents

Approval modes don't check every shell command, so restrict these commands through the agent's Pulumi Cloud role and credentials. Instructions that tell an agent not to run a command don't enforce anything.

| Command | Why to keep it from an agent |
| --- | --- |
| `pulumi destroy` | Deletes the resources in a stack. |
| `pulumi refresh` without `--preview-only` | Writes what it finds in the cloud into the state file. Decide whether to remediate or adopt drift before you run it. |
| `pulumi cancel` | Revokes the lease on a stack. If you cancel another update, that update fails immediately. |
| `pulumi stack import` | Replaces a stack's state with the imported state, and removes pending operations from it. |
| `pulumi stack rm --force` | Removes the state file even when the stack still has resources. |
| `pulumi state` commands | Edit state directly. See [Editing state files](/docs/iac/operations/stack-management/editing-state-files/). |

The [RBAC scopes reference](/docs/administration/reference/rbac-scopes/) lists the stack scopes, such as `stack:cancel_update`, `stack:import`, and `stack:delete`. Leave out of an agent's role the scopes it doesn't need. For commands that act on a cloud account, the credentials the agent holds are the limit, so scope them as described in [Identity and credentials](/docs/ai/guides/best-practices/identity-and-credentials/).

Give the agent a safe alternative. `pulumi refresh --preview-only` detects drift without changing state or cloud resources.

## Interrupted updates and pending operations

When the CLI is interrupted during an update, because of a network partition, a killed process, or a crash, the engine may have started an operation without recording whether it finished. The next update warns about pending operations. Resources may exist that Pulumi doesn't know about.

Don't let an agent clear these on its own. First confirm in your cloud provider whether each interrupted operation completed. Then repair the stack with `pulumi refresh`. Clearing a pending create requires running `pulumi refresh` interactively. See [Interrupted updates](/docs/iac/operations/troubleshooting/interrupted-updates/).

If an agent hits one of these warnings, have it stop and report the pending operations and the resources involved, and have a person take it from there.

## Locks and conflicts

Pulumi Cloud allows one update per stack at a time by granting a lease. A `409` conflict means another update holds the lease, or an earlier update crashed without releasing it. `pulumi cancel` revokes the lease, but it fails the other update if one is still running.

Repeated conflicts usually mean that more than one `pulumi up` is reaching the same stack, for example an agent and a pipeline. Serialize updates per stack instead of cancelling and retrying. See [Update conflicts](/docs/iac/operations/troubleshooting/update-conflicts/).

## Back up and restore state

Back up the state of critical stacks, from an identity that isn't the agent's.

1. Export the state on a schedule with [`pulumi stack export`](/docs/iac/cli/commands/pulumi_stack_export/):

    ```bash
    pulumi stack export --file state.json
    ```

    Secret values stay encrypted in the exported file unless you pass `--show-secrets`. Store the file as carefully as you store the stack's secrets.

1. To restore from a file, use [`pulumi stack import`](/docs/iac/cli/commands/pulumi_stack_import/). Importing removes pending operations from the state, so confirm the result of any interrupted operation in your cloud provider first.

If you use a [DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/), you are responsible for your own backup and recovery process for the underlying storage.

### Restore a deleted stack

{{< pulumi-cloud "restore-deleted-stacks" />}}

An organization administrator can restore a deleted stack from the console. [Restoring a deleted stack](/docs/iac/operations/stack-management/restoring-deleted-stacks/) brings back the stack's state file and update history. It doesn't re-create cloud resources that a `pulumi destroy` removed. Only the last 25 deleted stacks in an organization are available for self-service restore.

## Stop a running agent

Know how to stop each kind of agent before you need to.

- **Pulumi Agent.** Select **Pause** on the agent's page to prevent new tasks and block further work in existing tasks. Pausing doesn't cancel work that's already executing. To cancel it, open the running task and select **Cancel**. Deleting an agent also doesn't cancel running work. See [Manage and troubleshoot agents](/docs/ai/agents/manage/#pause-future-work-and-stop-current-work).
- **Neo task.** Select **Cancel** beside the message box. See [Work with tasks](/docs/ai/agents/tasks/#interruptions-and-resuming).
- **Harness.** Stop the process, then revoke the agent's access. Deleting an access token immediately revokes its access, and all further operations that use it fail. For OIDC-issued tokens, remove or narrow the issuer's allow policy so that no new token can be issued.

Stopping an agent doesn't undo what it already did. After you stop it, check the stack for pending operations and a held lease.

## Next steps

- [Support and incident workflows](/docs/ai/guides/best-practices/support-and-incident-workflows/)
- [Protect critical stacks](/docs/ai/guides/best-practices/protect-critical-stacks/)
