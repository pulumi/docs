---
title_tag: "Pulumi Cloud: Customer managed keys"
meta_desc: Bring your own encryption keys to protect data within Pulumi Cloud for enhanced security and compliance.
title: "Customer managed keys"
h1: Customer managed keys
menu:
  administration:
    parent: administration-concepts
    weight: 11
    identifier: administration-concepts-customer-managed-keys
aliases:
  - /docs/pulumi-cloud/customer-managed-keys/
  - /docs/pulumi-cloud/admin/customer-managed-keys/
  - /docs/administration/security-compliance/customer-managed-keys/
pulumi_cloud_feature: customer-managed-keys
---

## Overview

Pulumi Cloud supports customer managed keys (CMKs) to improve the security and compliance of your data. CMKs allow you
to use your own encryption keys to protect sensitive data in Pulumi Cloud through an external
Key Management System (KMS).

CMKs encrypt data keys, which are used to encrypt data in Pulumi Cloud. When you add your first CMK, all
existing data keys encrypted with the Pulumi-managed key will be automatically re-encrypted with the new CMK. The
encrypted data itself does not change.

Only organization admins can manage CMKs.

Customer managed keys protect Pulumi ESC secrets and other secrets Pulumi Cloud stores for your organization, but not stack secrets.
See [What customer managed keys protect](#what-customer-managed-keys-protect).

## How customer managed keys protect your data

Pulumi Cloud uses envelope encryption.
It encrypts each ESC environment's secrets with a data key for that environment, and each other kind of protected data with a data key of its own.
It stores data keys only in encrypted form, encrypted with your organization's key: your customer managed key if you've added one, or a Pulumi-managed key if you haven't.

Pulumi Cloud has no standing access to your key.
To use it, Pulumi Cloud issues itself a short-lived OIDC token for your organization and exchanges it for temporary credentials for the IAM role you configured.
The token's subject is `pulumi:cmk:pulumi.organization.login:<org-name>` and its audience is `aws:<org-name>`, so a role whose trust policy checks both accepts only requests made on behalf of your organization.

When a request needs protected data, Pulumi Cloud calls AWS KMS to decrypt the data key, uses the key for that request, and then discards it.
It never stores decrypted data keys, so every request that reads or writes protected data needs your key at that moment.

### What customer managed keys protect

Your customer managed key protects the data keys for:

- **Pulumi ESC**: the secrets in each [environment](/docs/esc/concepts/environments/).
- **Version control integrations**: the webhook secret of a [Custom VCS integration](/docs/integrations/version-control/custom-vcs/), and the workspace access token of a [Bitbucket integration](/docs/integrations/version-control/bitbucket/).
- **Pulumi Neo**: the credentials of [MCP integrations](/docs/ai/integrations/external-mcp-servers/), the credentials of [model providers](/docs/ai/agents/model-providers/), and the password that protects each task's saved workspace.
- **Audit log export**: the secret access key used to [export audit logs to S3-compatible storage](/docs/administration/guides/audit-logs/aws-s3/).

Customer managed keys don't protect stack secrets, because stack secrets are encrypted somewhere else.
A stack's [secrets provider](/docs/iac/concepts/secrets/secrets-providers/) encrypts them, not your organization's key.
With the default Pulumi Cloud secrets provider, the Pulumi CLI sends secret values to Pulumi Cloud, which encrypts them with a key for that stack.
A Pulumi-managed key protects each stack's key, and adding a customer managed key doesn't change that.
With any other secrets provider, the CLI encrypts secrets with your own key before they reach Pulumi Cloud.
To keep Pulumi Cloud from decrypting a stack's secrets, use one of those [client-side secrets providers](/docs/iac/concepts/secrets/secrets-providers/#who-can-decrypt-stack-secrets).
To compare the two, see [Choose between client-side secrets providers and customer managed keys](/docs/administration/guides/secrets-providers-vs-customer-managed-keys/).

### Revoking Pulumi Cloud's access to your key

Because Pulumi Cloud decrypts a data key each time it needs one, you can cut off its access to protected data from AWS:

- **Disable the KMS key, or remove the role from the key policy.** This takes effect on Pulumi Cloud's next request, within seconds.
- **Change the role's trust policy.** Pulumi Cloud caches the role's temporary credentials for up to an hour, so some requests keep succeeding until those credentials expire while others fail. To end them at once, also [revoke the role's active sessions](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_use_revoke-sessions.html).

While Pulumi Cloud can't use your key, every request that needs protected data fails.
In Pulumi ESC, that's more than secrets: no environment in the organization can be opened or created, including environments that contain no secrets, and no secret can be set.
You can still list environments and read their definitions, with secrets shown as ciphertext.
ESC reports that your organization's encryption key is unavailable, and why: for example, `the key is disabled or scheduled for deletion`, or `Pulumi is not permitted to use the key`.
Pulumi Cloud holds only encrypted data keys, so no one at Pulumi can decrypt the data either.

To restore access, re-enable the key or restore the role's permissions.
Pulumi Cloud uses the key again on its next request, within seconds: no data is lost, and you don't need to change anything in Pulumi Cloud.

If you delete the KMS key, the data it protects can never be decrypted, by you or by Pulumi.
AWS waits at least seven days before it deletes a key that's scheduled for deletion, and you can [cancel the deletion](https://docs.aws.amazon.com/kms/latest/developerguide/deleting-keys-scheduling-key-deletion.html) during that time.
To stop using a key without losing data, [disable it in Pulumi Cloud](#disabling-a-customer-managed-key) first, while the key is still usable: re-encrypting data keys with another key requires decrypting them with the old one.

### Auditing key use

Pulumi Cloud uses your key through your IAM role, so AWS CloudTrail in the key's account records each use, and in many cases failed attempts too:

- `AssumeRoleWithWebIdentity` events when Pulumi Cloud gets temporary credentials for the role.
  Pulumi Cloud calls AWS STS in `us-east-1` (or the first Region of the AWS GovCloud, China, or ISO partition), so look for these events there, whatever Region the key is in.
- `Decrypt`, `GenerateDataKey`, and `Encrypt` events in the key's Region for each operation on the key, made by the role with the session name `pulumi-cmk-session`.
  Each event's encryption context has an `aad` value that identifies the customer managed key in Pulumi Cloud.

### Supported key services

AWS KMS is the only supported key service.
The key must be a symmetric encryption key.
If you need another key service, [contact us](/contact/).

## Viewing customer managed keys

To view customer managed keys:

1. As an admin, expand the organization’s **Settings** menu.
1. Select **Access management**.
1. Select the **Customer managed keys** tab.

The **Customer managed keys** page displays the following details for each key:

- **Name**: The unique name of the key provided by an admin.
- **Type**: The encryption key type, such as AWS KMS.
- **Default**: Indicates if the key is the default encryption key for the organization. All new data keys responsible
  for encrypting data created by your organization will be encrypted with this key.
- **Set as default**: A button to set the key as the default encryption key. This option is unavailable for keys already
  set as default or undergoing re-encryption.
- **Disable**: A button to disable the key. This option is unavailable for default keys or keys undergoing
  re-encryption.

Until you set a key as the default, Pulumi Cloud treats the most recently added key as the default, so adding a key changes which key encrypts new data keys.
Keys you've disabled no longer appear on the page.

## Adding a customer managed key

To add a customer managed key, you create a KMS key and an IAM role in AWS, with a Pulumi program or in the AWS console, and then add them in Pulumi Cloud.
See [Set up customer managed keys](/docs/administration/guides/customer-managed-keys/set-up/).

{{% notes type="info" %}}
When the first customer managed key is added, all data keys encrypted with the Pulumi-managed key will be automatically
re-encrypted with the new customer managed key. The encrypted data itself does not change.
{{% /notes %}}

## Disabling a customer managed key

Disabling a key stops Pulumi Cloud from encrypting new data keys with it, and re-encrypts the data keys it protects with another customer managed key that you choose.
Pulumi Cloud needs the old key until the re-encryption finishes.
You can't disable your organization's default key, so set another key as the default first.
See [Replace the key with a different key](/docs/administration/guides/customer-managed-keys/rotate-or-stop-using/#replace-the-key-with-a-different-key).

## Disabling all customer managed keys

Disabling all keys re-encrypts every data key they protect with a Pulumi-managed key, which returns your organization to Pulumi-managed encryption.
See [Stop using customer managed keys](/docs/administration/guides/customer-managed-keys/rotate-or-stop-using/#stop-using-customer-managed-keys).

## Learn more

- [Set up customer managed keys](/docs/administration/guides/customer-managed-keys/set-up/): create the KMS key and IAM role with Pulumi or in the AWS console, and add the key in Pulumi Cloud.
- [Rotate or stop using customer managed keys](/docs/administration/guides/customer-managed-keys/rotate-or-stop-using/): rotate the key material, move to a different key, or go back to Pulumi-managed keys.
- [Customer managed keys in Pulumi ESC](/docs/esc/concepts/customer-managed-keys/): what customer managed keys mean for ESC environments.
- [Secrets providers](/docs/iac/concepts/secrets/secrets-providers/#who-can-decrypt-stack-secrets): who can decrypt stack secrets with each provider.
- [Secrets providers vs. customer managed keys](/docs/administration/guides/secrets-providers-vs-customer-managed-keys/): choose how to limit what Pulumi Cloud can decrypt.
- [Audit logs](/docs/administration/concepts/audit-logs/): Pulumi Cloud records when a customer managed key is added, set as the default, or disabled.
- [Logging AWS KMS API calls with AWS CloudTrail](https://docs.aws.amazon.com/kms/latest/developerguide/logging-using-cloudtrail.html): find and filter the events your key produces.
- [Key policies in AWS KMS](https://docs.aws.amazon.com/kms/latest/developerguide/key-policies.html): control which principals can use your key.
- [Enable and disable keys](https://docs.aws.amazon.com/kms/latest/developerguide/enabling-keys.html): turn Pulumi Cloud's access to your key off and back on.
