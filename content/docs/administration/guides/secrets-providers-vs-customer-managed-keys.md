---
title_tag: "Client-Side Secrets Providers vs. Customer Managed Keys"
meta_desc: Compare client-side secrets providers with customer managed keys in Pulumi ESC to choose how to limit what Pulumi Cloud can decrypt.
title: Secrets providers vs. customer managed keys
h1: Choose between client-side secrets providers and customer managed keys
menu:
    administration:
        name: Secrets providers vs. CMKs
        parent: administration-guides
        weight: 99
        identifier: administration-guides-secrets-providers-vs-cmks
---

By default, Pulumi Cloud can decrypt your stack secrets and your Pulumi ESC secrets.
To limit what Pulumi Cloud can decrypt, you have two options:

- **A client-side secrets provider for stack secrets**: `awskms`, `azurekeyvault`, `gcpkms`, `hashivault`, or `passphrase`.
  The Pulumi CLI encrypts and decrypts stack secrets on the machine where it runs, and Pulumi Cloud never has the key.
  See [Secrets providers](/docs/iac/concepts/secrets/secrets-providers/).
- **Secrets in Pulumi ESC, protected by a customer managed key**.
  Pulumi Cloud encrypts each environment's data key with a key in your AWS KMS account, and it decrypts secrets only while it can use that key.
  See [How customer managed keys protect your data](/docs/administration/concepts/customer-managed-keys/#how-customer-managed-keys-protect-your-data).

Neither option is strictly better.
A client-side secrets provider gives Pulumi Cloud no access to stack secrets at all, but every identity that runs the CLI against the stack needs permission to use the key.
A customer managed key gives Pulumi Cloud access that you can audit and revoke, and only Pulumi Cloud needs permission to use the key, so you manage who can read secrets in one place, through Pulumi Cloud [RBAC](/docs/administration/concepts/rbac/).

## Comparison

| | Client-side secrets provider | Customer managed key in Pulumi ESC |
|---|---|---|
| **What it protects** | Secrets in the configuration and state of each stack that uses the key. One key can serve many stacks. | Secrets in ESC environments, and [other secrets Pulumi Cloud stores](/docs/administration/concepts/customer-managed-keys/#what-customer-managed-keys-protect) for your organization, such as integration credentials. Not stack secrets. |
| **Who can decrypt** | Anyone with permission to use the key (or the passphrase) and the stack's ciphertext. Pulumi Cloud can't, unless you [give it access to the key](#when-pulumi-cloud-can-still-decrypt). | Pulumi Cloud, while it can use your key, on behalf of anyone with [Environment Open](/docs/administration/concepts/rbac/permission-sets/#environment-permission-sets) on the environment |
| **Who needs key permissions** | Every identity that runs the CLI against the stack: developers, CI runners, and [Pulumi Deployments](/docs/deployments/) runners | Only Pulumi Cloud, through an IAM role you create |
| **Where access is managed** | In your key management service, plus stack access in Pulumi Cloud to get the ciphertext | In Pulumi Cloud RBAC, through environment permissions |
| **Audit trail** | Your key management service's logs record each identity's use of the key. Pulumi Cloud's [audit log](/docs/administration/concepts/audit-logs/) records stack operations. | Your AWS CloudTrail [records each use of the key](/docs/administration/concepts/customer-managed-keys/#auditing-key-use) by Pulumi Cloud. Pulumi Cloud's audit log records who opened each environment. |
| **Revocation** | Remove an identity's permission on the key | Disable the key or remove the IAM role from the key policy, and Pulumi Cloud can't decrypt anything the key protects within seconds. See [Revoking Pulumi Cloud's access to your key](/docs/administration/concepts/customer-managed-keys/#revoking-pulumi-clouds-access-to-your-key). |
| **Pulumi Cloud features affected** | Some features that read stack secrets don't work. See [Pulumi Cloud features with a client-side secrets provider](/docs/iac/concepts/secrets/secrets-providers/#pulumi-cloud-features-with-a-client-side-secrets-provider). | None while the key is usable. If you revoke access, no environment in the organization can be opened, even one without secrets, so stacks and deployments that import environments fail too. |
| **Setup effort** | Configure the key, then grant key permissions to every identity that runs the CLI | [Create the key and IAM role](/docs/administration/guides/customer-managed-keys/set-up/) once, with a Pulumi program or in the AWS console, then add the key in Pulumi Cloud |
| **Migration effort** | Run [`pulumi stack change-secrets-provider`](/docs/iac/cli/commands/pulumi_stack_change-secrets-provider/) on each stack, then rotate the secrets it held. See [Migrating an existing stack](#migrating-an-existing-stack). | Adding the first key re-encrypts existing data keys automatically. Moving stack secrets into ESC is a separate step. |
| **Supported key services** | AWS KMS, Azure Key Vault, Google Cloud KMS, HashiCorp Vault Transit, or a passphrase | AWS KMS |
| **Editions** | All, and DIY backends | {{< pulumi-cloud-editions "customer-managed-keys" >}} |

## When to choose a client-side secrets provider

Choose a client-side secrets provider when Pulumi Cloud must not be able to decrypt the secret under any circumstances, for example to meet a requirement that a SaaS vendor never handles the plain text.

Expect more work to keep access consistent.
Every developer, CI pipeline, and Deployments runner that works on the stack needs its own permission on the key, and you manage that access in your key management service, separately from stack access in Pulumi Cloud.
Pulumi Cloud also can't help you with those secrets: features that read stack secrets in Pulumi Cloud see only ciphertext.

### When Pulumi Cloud can still decrypt

A client-side secrets provider keeps Pulumi Cloud out only as long as nothing Pulumi runs can use your key.
Pulumi Cloud can decrypt your stack secrets if you give it access to the key in any of these ways:

- **Pulumi-hosted deployment runners.**
  A [Pulumi Deployments](/docs/deployments/) run on a Pulumi-hosted runner decrypts secrets on Pulumi's infrastructure, so giving those runners credentials for your key, or the passphrase, gives Pulumi Cloud access.
  To keep decryption on your own infrastructure, use [customer-managed runners](/docs/administration/guides/customer-managed-runners/).
- **Key credentials in Pulumi ESC.**
  An ESC environment that stores the passphrase, or issues cloud credentials that can use the key, for example through a [login provider](/docs/esc/providers/login/), lets Pulumi Cloud reach the key whenever the environment is opened.
- **A key policy that trusts Pulumi's OIDC issuer.**
  If a role that can use the key trusts tokens from `api.pulumi.com/oidc`, Pulumi Cloud can obtain credentials for that role.

### Migrating an existing stack

{{% notes type="warning" %}}
Changing a stack's secrets provider doesn't protect the secrets it already held.
`pulumi stack change-secrets-provider` re-encrypts only the stack's configuration and its latest checkpoint.
Earlier checkpoints in the stack's update history stay encrypted with the previous secrets provider, and Pulumi Cloud has no way to re-encrypt them.
If the stack used the default Pulumi Cloud secrets provider, Pulumi Cloud can still decrypt every secret in those checkpoints.
{{% /notes %}}

Treat every secret the stack held before the migration as readable by Pulumi Cloud, and rotate those secrets after you migrate, so that the old ciphertext decrypts only to values that no longer work.
Rotation is the only step that protects those secrets, and it takes work for each one: issue a new value at its source, update the stack, and revoke the old value.

If the previous secrets provider used a key you control, you can also revoke access to that key or delete it.
That makes the secrets in earlier checkpoints unreadable to everyone, including you.
`pulumi stack export --version` still exports a checkpoint, but you can't decrypt its secrets or roll back to it.

The same applies when you move secrets out of stack configuration into Pulumi ESC: earlier checkpoints keep the secrets encrypted with the stack's previous secrets provider.

## When to choose a customer managed key

{{< pulumi-cloud "customer-managed-keys" />}}

Choose a customer managed key when you want to control and audit Pulumi Cloud's access to your secrets, and revoke it if you need to, without distributing key permissions to every person and system that uses them.
Only Pulumi Cloud uses the key, so who can read secrets is decided in one place, by environment permissions in Pulumi Cloud RBAC.
ESC also lets stacks share secrets instead of setting them separately in each stack, and fetch them from systems such as AWS Secrets Manager or issue short-lived cloud credentials through [ESC providers](/docs/esc/providers/).

Pulumi Cloud still decrypts secrets whenever an environment is opened, so this option doesn't fit a requirement that Pulumi Cloud never sees the plain text.

## Combining the two

The options cover different secrets, so you can use both.
For example, keep secrets that several stacks share in ESC, protected by a customer managed key, and use a client-side secrets provider for the secrets that stay in each stack's configuration and state, such as secret outputs from your resources.

When you combine them, remember that a stack's secrets provider doesn't apply to values the stack imports from ESC.
Pulumi Cloud decrypts those values when the environment is opened, before the CLI encrypts any of them with the stack's secrets provider.

## What each option leaves exposed

Neither option protects these:

- **Values that aren't marked secret.**
  Pulumi Cloud and anyone with read access to the stack or environment can read them.
  Mark sensitive values as secret in both stack configuration and ESC environments, and mark sensitive resource outputs as secret in your program. See [Secrets](/docs/iac/concepts/secrets/).
- **Stack history from before you migrated.**
  Earlier checkpoints, and earlier commits of the stack configuration file in version control, stay encrypted with the previous secrets provider.
  Rotate the secrets after you migrate.
  See [Migrating an existing stack](#migrating-an-existing-stack).
- **ESC values that a stack imports.**
  As described in [Combining the two](#combining-the-two), Pulumi Cloud decrypts them when the environment is opened, whatever the stack's secrets provider.
- **Anyone who can decrypt.**
  Whoever can decrypt a secret, through the key or through a Pulumi Cloud permission that decrypts, such as `stack:decrypt` or `environment:open`, can read it in plain text and pass it on.
  Grant decrypt access only to people and systems that should read every secret it unlocks.
  See [Least privilege](/docs/administration/guides/least-privilege/).
