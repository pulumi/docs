---
title_tag: "Pulumi ESC: Customer managed keys"
meta_desc: Bring your own encryption keys to protect data within Pulumi Cloud for enhanced security and compliance.
title: Customer managed keys
h1: Customer managed keys
menu:
  esc:
    parent: esc-concepts
    weight: 13
aliases:
  - /docs/esc/administration/customer-managed-keys/
pulumi_cloud_feature: customer-managed-keys
---

## Overview

Pulumi ESC supports customer managed keys (CMKs) to improve the security and compliance of your data. CMKs allow you
to use your own encryption keys to protect secrets in Pulumi ESC through an external
Key Management System (KMS).

CMKs encrypt data keys, which are used to encrypt secrets in Pulumi ESC. When you add your first CMK, all
existing data keys encrypted with the Pulumi-managed key will be automatically re-encrypted with the new CMK. The
encrypted secrets do not change.

Only organization admins can manage CMKs.

Each environment has its own data key.
To use your key, Pulumi Cloud assumes an IAM role you control through OIDC, and it decrypts an environment's data key each time a request needs it, without storing the decrypted key.
If you disable the key or remove the role's access to it, no environment in your organization can be opened or created, and no one can decrypt their secrets, including Pulumi.
CloudTrail in your AWS account records every use of the key.
For details, see [How customer managed keys protect your data](/docs/administration/concepts/customer-managed-keys/#how-customer-managed-keys-protect-your-data).

Customer managed keys support AWS KMS.
Besides ESC, they protect [other secrets Pulumi Cloud stores](/docs/administration/concepts/customer-managed-keys/#what-customer-managed-keys-protect) for your organization, such as integration credentials.
They don't encrypt stack secrets, which a stack's [secrets provider](/docs/iac/concepts/secrets/secrets-providers/) encrypts separately: with the default Pulumi Cloud secrets provider, a Pulumi-managed key protects each stack's key.
To keep Pulumi Cloud from decrypting a stack's secrets, use a [client-side secrets provider](/docs/iac/concepts/secrets/secrets-providers/#who-can-decrypt-stack-secrets) instead.
To compare the two, see [Choose between client-side secrets providers and customer managed keys](/docs/administration/guides/secrets-providers-vs-customer-managed-keys/).

## Why use customer managed keys?

Customer managed keys (CMKs) give you control over the encryption of your secrets in Pulumi ESC. By using your
own keys, you can:

- Meet strict security and compliance requirements.
- Control key access and auditing.
- [Revoke Pulumi Cloud's access](/docs/administration/concepts/customer-managed-keys/#revoking-pulumi-clouds-access-to-your-key) to your secrets at any time.

This approach enhances data security and aligns with organizational or regulatory policies.

## Learn more

- [Customer managed keys](/docs/administration/concepts/customer-managed-keys/): how customer managed keys work, what they protect, and how to view or disable them.
- [Set up customer managed keys](/docs/administration/guides/customer-managed-keys/set-up/): create the KMS key and IAM role, and add the key in Pulumi Cloud.
- [Secrets handling](/docs/iac/concepts/secrets/#customer-managed-keys): how ESC secrets and stack secrets are encrypted.
- [Secrets providers](/docs/iac/concepts/secrets/secrets-providers/#who-can-decrypt-stack-secrets): who can decrypt stack secrets with each provider.
- [ESC audit logs](/docs/esc/administration/audit-logs/): the operations recorded for your environments.
