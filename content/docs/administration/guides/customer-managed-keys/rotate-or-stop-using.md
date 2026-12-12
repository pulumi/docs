---
title_tag: Rotate or stop using customer managed keys
meta_desc: Rotate a customer managed key, replace it with another key, or go back to Pulumi-managed keys, and what happens to your data when you do.
title: Rotate or stop using customer managed keys
h1: Rotate or stop using customer managed keys
menu:
  administration:
    name: Rotate or stop using customer managed keys
    parent: administration-guides-customer-managed-keys
    identifier: administration-guides-customer-managed-keys-rotate
    weight: 2
pulumi_cloud_feature: customer-managed-keys
---

You can rotate a [customer managed key](/docs/administration/concepts/customer-managed-keys/) without changing anything in Pulumi Cloud, replace it with a different key, or go back to Pulumi-managed keys.
Replacing a key and going back to Pulumi-managed keys both re-encrypt your organization's data keys, which needs the old key.

## Rotate the key material

AWS KMS [automatic key rotation](https://docs.aws.amazon.com/kms/latest/developerguide/rotate-keys.html) replaces the key's cryptographic material on a schedule.
The key's ARN stays the same, and KMS keeps the earlier material so it can still decrypt data keys encrypted before the rotation.
Pulumi Cloud keeps working without any change.

To turn it on, open the key in the [KMS console](https://console.aws.amazon.com/kms/), select **Key rotation**, and select **Automatically rotate this KMS key**.
The [`aws-ts-cmk-pulumi-cloud`](/dev/examples/aws-ts-cmk-pulumi-cloud/) example turns it on for you.

## Replace the key with a different key

To move your data to a different KMS key, for example one in another AWS account or one with a different IAM role, add the new key, make it the default, and then disable the old one:

1. [Create the new key and role](/docs/administration/guides/customer-managed-keys/set-up/#create-the-aws-resources), and [add the key in Pulumi Cloud](/docs/administration/guides/customer-managed-keys/set-up/#add-the-key-in-pulumi-cloud).
   With the example program, create another stack in the same project, such as `<org-name>/rotation`, and set `oidcProviderArn` to the identity provider the first stack created or used.
1. On the **Customer Managed Keys** page, open the new key's menu and select **Set as default**.
   Pulumi Cloud encrypts new data keys with the default key.
   If you've never set a default, the newest key is already the default, but setting it explicitly keeps a later key from taking over.
1. Open the old key's menu and select **Disable**.
   For **Name of reencryption key**, choose the new key, then select **Disable**.

Pulumi Cloud then re-encrypts every data key the old key protects with the new key, and shows a banner until it's done.
It switches the data keys over all at once when it finishes, so your organization keeps working on the old key in the meantime.

Keep the old key enabled and the old role's access in place until the banner disappears.
If the re-encryption fails, for example because Pulumi Cloud can't use the old key, no data keys move: they stay with the old key, so anything that needs them fails until the old key is usable again.
Restore the old key's access, then select **retry the reencryption process** in the banner.

Once it's done, the old key protects nothing in Pulumi Cloud, and you can disable or delete it and its role in AWS.
The old key no longer appears on the **Customer Managed Keys** page, and you can't re-enable it: to use it again, add it as a new key.

If you created the old key with the example program and its stack also created the identity provider, `pulumi destroy` on that stack deletes the provider, which the new key's role still needs.
Instead, destroy the role and the resources that depend on it, take the provider out of the stack's state without deleting it, and then remove the stack:

```bash
pulumi state unprotect --all
pulumi destroy --target 'urn:pulumi:<stack>::<project>::aws:iam/role:Role::pulumi-cloud-cmk' --target-dependents
pulumi state delete 'urn:pulumi:<stack>::<project>::aws:iam/openIdConnectProvider:OpenIdConnectProvider::pulumi-cloud-oidc'
pulumi destroy
pulumi stack rm
```

Run `pulumi stack --show-urns` to see the stack's URNs.

## Stop using customer managed keys

To go back to Pulumi-managed keys:

1. On the **Customer Managed Keys** page, select the settings icon, then **Disable all customer-managed keys**.
1. Select **Disable all** to confirm.

Pulumi Cloud disables every customer managed key in your organization and re-encrypts every data key they protect with a Pulumi-managed key.
As when you replace a key, keep your keys and roles usable until the banner disappears, and retry from the banner if the re-encryption fails.

After that, Pulumi Cloud no longer uses your KMS keys, and protects your organization's data with keys Pulumi manages.
Disabling or deleting a KMS key in AWS no longer affects your data in Pulumi Cloud, and you can no longer [revoke Pulumi Cloud's access](/docs/administration/concepts/customer-managed-keys/#revoking-pulumi-clouds-access-to-your-key) to it.

You can then remove the AWS resources.
If you created them with the example program, follow its cleanup steps, which remove the key's protection before running `pulumi destroy`.
Removing the identity provider breaks anything else that uses it, such as [Pulumi ESC environments that log in to AWS](/docs/esc/guides/configuring-oidc/aws/), so keep it if anything still does.
