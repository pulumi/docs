---
title_tag: "State and Backends | Pulumi Concepts"
meta_desc: Learn about how Pulumi manages infrastructure state, supported backend options, and how to use pulumi refresh to synchronize state with your cloud provider.
title: "State & backends"
h1: Managing state & backend options
keywords:
 - IaC
 - infrastructure state
 - state backend
 - pulumi refresh
 - drift detection
menu:
    iac:
        name: State & backends
        parent: iac-concepts
        weight: 70

aliases:
- /docs/reference/state/
- /docs/intro/concepts/state/
- /docs/concepts/state/
- /docs/iac/concepts/state
---

Pulumi stores metadata about your infrastructure so that it can manage your cloud resources. This metadata is called _state_. Each [stack](/docs/iac/concepts/stacks/) has its own state, and state is how Pulumi knows when and how to create, read, delete, or update cloud resources.

Pulumi stores state in a _backend_ of your choosing. A backend is an API and storage endpoint used by the CLI to coordinate updates, and read and write stack state whenever appropriate. Backend options include Pulumi Cloud — a secure, reliable hosted application with policies and safeguards for team collaboration — along with object storage in AWS S3, Microsoft Azure Blob Storage, Google Cloud Storage, any AWS S3 compatible server such as Minio or Ceph, a PostgreSQL database, or a local filesystem.

The default experience is to use the hosted Pulumi Cloud, which takes care of the state and backend details for you. Conversely, when using cloud storage or a local filesystem as your backend, you gain control over where your state is located at the expense of having to handle security, state management, auditing, and other concerns Pulumi Cloud would otherwise handle for you.

{{% notes type="info" %}}
Pulumi state does not include your cloud credentials. Credentials are kept local to your client &mdash; wherever the CLI runs &mdash; even when using the managed Pulumi Cloud backend. Pulumi _does_ store configuration and secrets, but encrypts those secrets using your chosen encryption provider. To learn more, see [Configuration and secrets](/docs/iac/concepts/secrets/).

This page covers the technical details of state management and backend configuration. To understand the benefits and features of Pulumi Cloud versus DIY backends, see [Pulumi Cloud vs. OSS](/docs/iac/guides/basics/pulumi-cloud-vs-oss/).
{{% /notes %}}

## Choosing a state backend

Pulumi supports two classes of state backend:

- **Pulumi Cloud**: a managed backend using the online or self-hosted Pulumi Cloud application. Pulumi Cloud is the default backend: after [installing the CLI](/docs/install/), the CLI prompts you to sign in the first time you run `pulumi login`.
- **DIY backend**: a "Do It Yourself" backend that stores state in an object store you manage—AWS S3, Azure Blob Storage, Google Cloud Storage, an S3-compatible server such as Minio or Ceph, a PostgreSQL database, or your local filesystem.

Pulumi's SDK works with all backends, although some details differ between them. For a full comparison of the two options—including the operational concerns each one entails—see [Pulumi Cloud vs. OSS](/docs/iac/guides/basics/pulumi-cloud-vs-oss/). For DIY backend setup instructions, see [Using a DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/).

## Logging into and out of state backends

The [`login` command](/docs/iac/cli/commands/pulumi_login/) logs you into a backend:

```sh
$ pulumi login
```

The [`logout` command](/docs/iac/cli/commands/pulumi_logout/) logs you out of the current backend.

```sh
$ pulumi logout
```

This removes the credentials for the current backend from `~/.pulumi/credentials.json`, and you must log in again before performing any further stack or state operations. To remove credentials for all backends at once, use `pulumi logout --all`.

To change backends, run `pulumi logout` followed by `pulumi login`.

When you're logged out, the basic form of `login` uses Pulumi Cloud by default. When you're already logged in, it stays on the current backend. If you wish to log in to a specific backend, pass the backend-specific URL as the sole argument:

```sh
$ pulumi login <backend-url>
```

Each backend has its own URL format:

| Backend | URL format |
|---------|------------|
| Pulumi Cloud | `https://api.pulumi.com`. This is the default when you run `pulumi login` with no argument. |
| Self-hosted Pulumi Cloud | The API URL of your instance, such as `https://api.pulumi.acmecorp.com`. |
| Local filesystem | `file://~`, or `file://<path>` for another directory. `pulumi login --local` is a shortcut for `pulumi login file://~`. |
| AWS S3 or an S3-compatible server | `s3://<bucket-name>` |
| Azure Blob Storage | `azblob://<container-path>` |
| Google Cloud Storage | `gs://<bucket-path>` |
| PostgreSQL | `postgres://<username>:<password>@<hostname>:<port>/<database>` |

Two other options save you from typing it every time:

1. Set the `PULUMI_BACKEND_URL` environment variable.
1. Set the `backend` property in the project's `Pulumi.yaml` config file:

```yaml
name: my-project
runtime: nodejs
backend:
  url: <backend-url>
```

For details on the various backend URL formats and options, see [Pulumi Cloud backend](#pulumi-cloud-backend) and [Using a DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/).

If you forget to log in, Pulumi prompts you automatically before you do anything that requires stacks or state.

After logging in, your credentials are recorded in the `~/.pulumi/credentials.json` file, and all later operations use the chosen backend. From time to time, Pulumi prints a helpful URL to your update or stack pages. For example, after an update completes, it prints a link to that update's details. You can always go there to see a full history of updates.

If you ever want to check what user is logged in, use the [`whoami` command](/docs/iac/cli/commands/pulumi_whoami/). To additionally see what backend is currently being used, pass the `--verbose` (or `-v`) flag:

```sh
$ pulumi whoami -v
User: <your-username>
Backend URL: https://app.pulumi.com/<your-username>
```

### Logging in without a prompt

In a terminal, `pulumi login` prompts for an access token when it logs in to Pulumi Cloud. A CI/CD job, a script, or a coding agent cannot answer that prompt, and in a non-interactive session the login fails when no token is available. To use a backend without a prompt, set environment variables before you run Pulumi commands:

- **Pulumi Cloud**: Set `PULUMI_ACCESS_TOKEN` to an [access token](/docs/administration/concepts/access-tokens/). The CLI uses the token and does not show the access token prompt. The token does not select the backend. If the current backend is a DIY backend, or the project sets `backend.url` in `Pulumi.yaml`, the CLI stays on that backend. To select Pulumi Cloud, pass its URL to `pulumi login` or set `PULUMI_BACKEND_URL`.
- **DIY backend**: Set `PULUMI_BACKEND_URL` to the backend URL, and supply the credentials for the storage service the way that service expects them. If the stack uses the default `passphrase` secrets provider, also set `PULUMI_CONFIG_PASSPHRASE` or `PULUMI_CONFIG_PASSPHRASE_FILE`. Without one of these variables, the CLI prompts for the passphrase, or fails when it cannot prompt.

For example, to use Pulumi Cloud:

```sh
$ export PULUMI_ACCESS_TOKEN=<access-token>
$ pulumi login https://api.pulumi.com
```

To use a DIY backend in AWS S3:

```sh
$ export PULUMI_BACKEND_URL=s3://<bucket-name>
$ export PULUMI_CONFIG_PASSPHRASE_FILE=<path-to-passphrase-file>
$ pulumi preview
```

For descriptions of these variables, see [Environment variables](/docs/iac/cli/environment-variables/). For complete pipeline setups, see [Continuous delivery](/docs/iac/operations/continuous-delivery/).

## Pulumi Cloud backend

{{< pulumi-cloud />}}

When you're logged out, running `pulumi login` without any argument logs into the default Pulumi Cloud backend:

```sh
$ pulumi login
```

This displays a prompt that asks for an [access token](/docs/administration/concepts/access-tokens/):

```
Manage your Pulumi stacks by logging in.
Run `pulumi login --help` for alternative login options.
Enter your access token from https://app.pulumi.com/account/tokens
    or hit <ENTER> to log in using your browser:
```

To automatically generate and use a new access token, hit `<ENTER>`. This opens a web browser to interact with Pulumi Cloud and request a token. If this is your first time using Pulumi Cloud, you are asked to authenticate using your chosen identity provider (GitHub, GitLab, Atlassian, SAML/SSO, or email).

To view your access tokens, or create a new one manually, view the [Access Tokens](https://app.pulumi.com/account/tokens) page. The page lists past tokens, when they were last used, and lets you revoke them.

To log into a self-hosted instance of Pulumi Cloud, pass its API URL to the `login` command:

```sh
$ pulumi login https://api.pulumi.acmecorp.com
```

Everything works the same as with the standard Pulumi Cloud, except that Pulumi targets your private instance instead of the shared one hosted at `app.pulumi.com`.

To learn how the Pulumi Cloud backend is designed—including why it never needs your cloud credentials—see [Pulumi Cloud architecture](/docs/iac/guides/basics/how-pulumi-works/#pulumi-cloud-architecture). If you are interested in hosting your own instance, see [Self-hosted Pulumi Cloud](/docs/administration/self-hosting/).

Pulumi Cloud can also store Terraform and OpenTofu state. See [Store Terraform state in Pulumi Cloud](/docs/integrations/terraform/state-backend/).

## Using a DIY backend

You can manage state yourself with a DIY backend that stores state in AWS S3, Azure Blob Storage, Google Cloud Storage, an S3-compatible server, a PostgreSQL database, or your local filesystem. For setup instructions and per-backend configuration details, see [Using a DIY backend](/docs/iac/operations/stack-management/using-a-diy-backend/).

## Migrating between state backends

`pulumi stack migrate` requires Pulumi CLI v3.254.0 or later. [Update the Pulumi CLI](/docs/install/) before migrating if you use an earlier version.

Use [`pulumi stack migrate`](/docs/iac/cli/commands/pulumi_stack_migrate/) to migrate a stack between different backends. The command migrates the stack to the backend where you are currently logged in and opens the source backend URL directly, so you do not need to log out of the target backend.

Migration updates the target stack's local configuration. When source and target stack names match, the command updates `Pulumi.<stack>.yaml` and creates a `.bak.*` backup. When the target stack has a different name, the command replaces any existing `Pulumi.<target>.yaml`, including its ESC environment imports. Save a copy of that file before migrating if you need its current contents.

For example, log out of your local backend, log in to Pulumi Cloud, then migrate `my-app-production`:

```sh
pulumi logout
pulumi login
pulumi stack migrate file://~ my-app-production
```

The command migrates the latest [checkpoint](#checkpoints) (the most recent snapshot of the stack's state) and configuration. It re-encrypts secrets in the configuration and state with the target stack's secrets provider. The source backend state remains unchanged.

Use `--target <org>/<project>/<stack>` to choose a different target stack name or location.

`pulumi stack migrate` does not migrate stacks between accounts in the same backend.
To move stacks between Pulumi Cloud organizations, [transfer them](/docs/administration/concepts/organizations/#transferring-stacks).
To copy a stack's state to another Pulumi Cloud account, run [`pulumi stack export`](/docs/iac/cli/commands/pulumi_stack_export/) on the source stack, create an empty stack in the other account, and run [`pulumi stack import`](/docs/iac/cli/commands/pulumi_stack_import/) on it.
This copies the state but not the stack's update history, and the import overwrites the target stack's state.
If the source stack uses service-managed secrets, contact Pulumi Support before copying it, because the target stack might not be able to decrypt the imported secrets.

## Refreshing state

Pulumi's state records what your infrastructure looked like after the last `pulumi up` or `pulumi refresh`. When you run `pulumi preview` or `pulumi up`, Pulumi compares this recorded state against the configuration declared in your program to determine which changes need to be made. It does not query each resource directly from your cloud provider on every run.

This means that if someone modifies a resource _outside_ of Pulumi (by editing it in the cloud provider's console, applying a change with a provider CLI, or by some other out-of-band means), that change is not automatically reflected in Pulumi's state. The next `pulumi up` or `pulumi preview` does not account for those changes, and can produce unexpected results, including overwriting them.

### Why Pulumi does not refresh automatically

Pulumi intentionally does not refresh state before every operation, for several reasons:

- **Performance**: Querying every resource's live state from the cloud provider can be slow, particularly for large stacks with hundreds or thousands of resources. Doing this implicitly on every `pulumi up` or `pulumi preview` would add significant latency for the typical case where no out-of-band changes have been made.
- **Explicit control**: Pulumi treats your program as the source of truth for desired state. Automatically reconciling out-of-band changes before each operation could cause your program and your actual infrastructure to diverge silently, or could cause Pulumi to preserve changes you intended to overwrite.
- **Predictability**: Keeping refresh explicit means you decide when and whether to incorporate external changes versus overwrite them, giving you confidence about what each `pulumi up` will do.

### Running `pulumi refresh`

To synchronize Pulumi's recorded state with the actual state of your cloud resources, run:

```sh
$ pulumi refresh
```

This command queries each resource in your stack from the cloud provider and updates Pulumi's state file to reflect any differences. If a resource has been deleted outside of Pulumi, Pulumi removes it from the state. If properties have changed, Pulumi updates the state to match.

`pulumi refresh` updates only the state. It does not modify your Pulumi program or apply any changes to your infrastructure. If you want to preserve external changes going forward, you also need to update your program to reflect the new configuration; otherwise, the next `pulumi up` will attempt to revert those properties back to what your program declares.

Run `pulumi refresh` when:

- Resources have been modified or deleted outside of Pulumi, such as through the cloud console or another tool.
- You are troubleshooting unexpected diffs during a `pulumi preview` and suspect the state may be stale.
- You want to verify that Pulumi's recorded state accurately reflects reality before running a `pulumi destroy`.

### Refreshing as part of an update

To refresh state and then apply your program's desired state in a single step, pass the `--refresh` flag to `pulumi up`:

```sh
$ pulumi up --refresh
```

Similarly, to preview what an update would look like after first refreshing state:

```sh
$ pulumi preview --refresh
```

### Automated drift detection

{{< pulumi-cloud "drift-detection" />}}

For teams that want to detect and remediate out-of-band changes on a schedule, Pulumi Cloud provides built-in [drift detection and remediation](/docs/deployments/concepts/drift/). With drift detection configured, Pulumi Cloud periodically runs a preview-only refresh (`pulumi refresh --preview-only`) against your stacks and alerts you (or optionally remediates automatically) when the actual state of your infrastructure diverges from Pulumi's recorded state.

To learn more, see [Drift detection](/docs/deployments/concepts/drift/) for the Pulumi Cloud feature, and [Detecting and reconciling drift](/docs/iac/operations/stack-management/drift/) for the CLI-side workflow (remediation vs. adoption, GitOps continuous reconciliation, and false-positive reduction).

## Advanced state

Pulumi is designed to abstract state management away from you so that you can work with declarative infrastructure as code. In certain advanced cases, you may want or need to interact with state more directly, especially when using DIY backends. In those cases, the following sections may be helpful.

### Importing existing resources

Pulumi supports importing resources that were already created outside of Pulumi, such as resources created using the cloud console, a cloud CLI or SDK, or even another infrastructure as code tool. Resource metadata is imported into your Pulumi state and source code is generated in your chosen language to match that state.

To learn more about importing existing resources, see [Importing infrastructure](/docs/iac/guides/migration/import/).

### Checkpoints

Pulumi state is usually stored in a transactional snapshot called a _checkpoint_. Pulumi records checkpoints early and often as it executes so that Pulumi can operate reliably, the way database transactions do. The basic functions of state allow Pulumi to diff your program's goal state against the last known update, recover from failure, and destroy resources accurately to clean up afterwards. The checkpoint format augments this with additional failure recovery capabilities in the face of partial failure.

The Pulumi Cloud backend records every checkpoint through a transactional API, making it possible to transparently recover from unusual failure scenarios such as network interruptions during updates. DIY backends also maintain checkpoint history (in the `.pulumi/history/` directory), but because they are fundamentally limited by the non-transactional protocols of blob storage, they cannot transparently recover from certain kinds of partial failures (read more about how Pulumi Cloud addresses this with [journaling](/blog/journaling/)). This same limitation is why DIY backends offer only a blunt instrument for tuning performance on large stacks: [skipping checkpoints](/docs/iac/cli/environment-variables/) altogether, trading durability for speed.

### State encryption

State is stored in your target backend in the form of checkpoints. With the Pulumi Cloud backend, all remote communication is done over TLS and data is encrypted at rest. With a DIY backend, encryption in transit and at rest depends on the configuration of the storage service that you manage. With both backends, Pulumi encrypts the [secrets](#secrets) in the state with the stack's encryption provider.

### Secrets

A Pulumi "secret" can be used to store sensitive configuration values like database passwords and cloud tokens, and will always be handled safely. Pulumi understands the transitive usage of that secret in your state and will ensure everything it touches is encrypted, no matter which backend you've chosen.

A secret can be created one of two ways: passing `--secret` to the `pulumi config set` command, or by [creating one programmatically](/docs/iac/concepts/secrets/#secrets). In both cases, the value is encrypted using your stack's chosen encryption provider. By default with Pulumi Cloud, a server-side HSM key is used, but you may customize the encryption provider if you'd like more control over keys, rotation, and so on.

To learn more about available encryption providers and how to customize your stack's, see [Configuring secrets encryption](/docs/iac/concepts/secrets/#configuring-secrets-encryption).

### Exporting and importing state

The `pulumi stack export` and `pulumi stack import` commands can be used to export the latest or a specific version of a stack's state. This can be used to inspect or even manually edit the contents for advanced use cases. For example, to write the latest state to a file and then import the file again:

```sh
$ pulumi stack export --file state.json
$ pulumi stack import --file state.json
```

Secret values stay encrypted in the exported file unless you pass `--show-secrets`. `pulumi stack import` removes pending operations from the state that it imports, so confirm the result of any interrupted operation in your cloud provider first. For usage details, see the [`pulumi stack export`](/docs/iac/cli/commands/pulumi_stack_export/) and [`pulumi stack import`](/docs/iac/cli/commands/pulumi_stack_import/) command references.

### Editing state manually

Although Pulumi was designed to shield you from manually needing to manage state, there are some circumstances where you will want or need to. This includes certain catastrophic failure scenarios, adding, deleting, renaming resources, and other advanced scenarios.

The Pulumi state file uses a human-readable JSON format. The precise JSON format these state files use is not documented, but is defined in the [`apitype` source code](https://github.com/pulumi/pulumi/tree/master/sdk/go/common/apitype/). The [`state` command](/docs/iac/cli/commands/pulumi_state/) includes commands for the most common edits, so you rarely need to edit the JSON yourself:

| Command | Purpose |
|---------|---------|
| [`pulumi state remove`](/docs/iac/cli/commands/pulumi_state_remove/) | Removes a resource from the state. Pulumi stops managing the resource but does not delete it from the cloud provider. |
| [`pulumi state rename`](/docs/iac/cli/commands/pulumi_state_rename/) | Renames a resource in the state. |
| [`pulumi state move`](/docs/iac/cli/commands/pulumi_state_move/) | Moves resources from one stack to another. |
| [`pulumi state unprotect`](/docs/iac/cli/commands/pulumi_state_unprotect/) | Clears the `protect` flag on a resource so that Pulumi can delete it. |
| [`pulumi state repair`](/docs/iac/cli/commands/pulumi_state_repair/) | Repairs an invalid state. It sorts resources that are out of order and removes references to resources that are no longer in the state. |

Except for `pulumi state repair`, these commands identify a resource by its URN. To list the URNs in a stack, run `pulumi stack --show-urns`.

## Troubleshooting state

The following table lists common state errors and the first action to take for each one:

| Symptom | Action |
|---------|--------|
| `error: [409] Conflict: Another update is currently in progress.` with Pulumi Cloud. | Confirm that no other update is running, then run `pulumi cancel`. If another update is running, `pulumi cancel` makes it fail. See [Update conflicts](/docs/iac/operations/troubleshooting/update-conflicts/). |
| `the stack is currently locked by <n> lock(s)` with a DIY backend. | The error lists the process that holds each lock. Wait for those processes to end. If none of them is still running, run `pulumi cancel`, which deletes every lock file for the stack. |
| `warning: Attempting to deploy or update resources with <n> pending operations from previous deployment.` | Check in your cloud provider whether each operation completed, then run `pulumi refresh`. In a non-interactive session, `pulumi refresh` does not clear pending creates unless you pass `--clear-pending-creates` or `--import-pending-creates`. See [Interrupted updates](/docs/iac/operations/troubleshooting/interrupted-updates/). |
| `error: read ".pulumi/meta.yaml"` with a DIY backend. | Check the storage credentials and permissions. See [DIY backend troubleshooting](/docs/iac/operations/stack-management/using-a-diy-backend/#troubleshooting). |
| A snapshot integrity error, which means that the state is invalid. | Save a copy of the state with `pulumi stack export --file backup.json`, then run `pulumi state repair`. |

{{% notes type="warning" %}}
In a non-interactive session, `pulumi cancel` and `pulumi state repair` do not ask for confirmation before they change the stack. `pulumi cancel` can leave the stack in an inconsistent state if a resource operation is in progress.
{{% /notes %}}

For other errors, see [Troubleshooting](/docs/iac/operations/troubleshooting/).
