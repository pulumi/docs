---
title: Customer managed keys
title_tag: Pulumi Cloud customer managed key guides
h1: Customer managed keys
meta_desc: Set up a customer managed key in AWS KMS for Pulumi Cloud, rotate it, move to a different key, or go back to Pulumi-managed keys.
menu:
  administration:
    name: Customer managed keys
    parent: administration-guides
    identifier: administration-guides-customer-managed-keys
    weight: 5
pulumi_cloud_feature: customer-managed-keys
---

A [customer managed key](/docs/administration/concepts/customer-managed-keys/) is a key in your AWS KMS account that Pulumi Cloud uses, through an IAM role you control, to protect your organization's secrets.
These guides cover a key's lifecycle, from adding it to Pulumi Cloud to replacing it or going back to Pulumi-managed keys.

- [Set up customer managed keys](/docs/administration/guides/customer-managed-keys/set-up/): create the KMS key and IAM role with Pulumi or in the AWS console, and add the key in Pulumi Cloud.
- [Rotate or stop using customer managed keys](/docs/administration/guides/customer-managed-keys/rotate-or-stop-using/): rotate the key material, move to a different key, or go back to Pulumi-managed keys.

## Learn more

- [Customer managed keys](/docs/administration/concepts/customer-managed-keys/): how customer managed keys protect your data, what they protect, and how to revoke Pulumi Cloud's access to your key.
- [`aws-ts-cmk-pulumi-cloud`](/dev/examples/aws-ts-cmk-pulumi-cloud/): a Pulumi program that creates the AWS resources for a customer managed key.
