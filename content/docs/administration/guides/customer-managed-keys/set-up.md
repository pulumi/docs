---
title_tag: Set up customer managed keys
meta_desc: Create an AWS KMS key and IAM role with Pulumi or in the AWS console, then add the key in Pulumi Cloud as your organization's customer managed key.
title: Set up customer managed keys
h1: Set up customer managed keys
menu:
  administration:
    name: Set up customer managed keys
    parent: administration-guides-customer-managed-keys
    identifier: administration-guides-customer-managed-keys-set-up
    weight: 1
aliases:
  - /docs/pulumi-cloud/customer-managed-keys/aws-kms/
  - /docs/pulumi-cloud/admin/customer-managed-keys/aws-kms/
  - /docs/administration/security-compliance/customer-managed-keys/aws-kms/
  - /docs/administration/guides/customer-managed-keys/aws-kms/
pulumi_cloud_feature: customer-managed-keys
---

A [customer managed key](/docs/administration/concepts/customer-managed-keys/) is a key in your AWS KMS account that Pulumi Cloud uses, through an IAM role you control, to protect your organization's ESC secrets and other secrets Pulumi Cloud stores, but not stack secrets.
To set one up, you create the key and the role in AWS, then add them in Pulumi Cloud.

## Prerequisites

- You're an admin of the Pulumi Cloud organization.
- You can create IAM OIDC providers, IAM roles, and KMS keys in the AWS account that will hold the key.

## Set up the OIDC provider

Pulumi Cloud gets AWS credentials for your key through an IAM OIDC provider for `https://api.pulumi.com/oidc`, with the audience `aws:<org-name>`.
An AWS account can have only one OIDC provider for this URL, and other things in the account share it, such as [Pulumi ESC with AWS](/docs/esc/guides/configuring-oidc/aws/).
Set it up once, separately from the key, so that replacing or removing a key never affects it.

Check whether the account already has one:

```bash
aws iam list-open-id-connect-providers
```

If it lists an ARN ending in `oidc-provider/api.pulumi.com/oidc`, add your organization's audience to it:

```bash
aws iam add-client-id-to-open-id-connect-provider \
  --open-id-connect-provider-arn <provider-arn> \
  --client-id aws:<org-name>
```

Otherwise, create it:

```bash
aws iam create-open-id-connect-provider \
  --url https://api.pulumi.com/oidc \
  --client-id-list aws:<org-name>
```

To do this in the [IAM console](https://console.aws.amazon.com/iam/) instead, select **Identity providers**.
If `api.pulumi.com/oidc` is listed, open it and add `aws:<org-name>` under **Audiences**.
Otherwise, select **Add provider**, select **OpenID Connect**, enter `https://api.pulumi.com/oidc` for **Provider URL** and `aws:<org-name>` for **Audience**, then select **Add provider**.

Note the OIDC provider's ARN.

## Create the role and key

Pulumi Cloud also needs two things for each key:

- An IAM role that trusts the OIDC provider, but only for your organization's customer managed key requests.
- A symmetric KMS key whose key policy lets the role use it.

You can create them with a Pulumi program or in the AWS console.

### With Pulumi

The [`aws-ts-cmk-pulumi-cloud`](/dev/examples/aws-ts-cmk-pulumi-cloud/) example creates the role and key, and uses the OIDC provider you set up.
It turns on automatic rotation for the key and [protects](/docs/iac/concepts/resources/options/protect/) it, so that `pulumi destroy` can't delete it while it still protects your data.

1. Create a project from the example, with its stack in the organization the key is for:

    ```bash
    pulumi new https://github.com/pulumi/examples/tree/master/aws-ts-cmk-pulumi-cloud --dir pulumi-cmk --stack <org-name>/dev
    cd pulumi-cmk
    ```

    When `pulumi new` asks for `oidcProviderArn`, enter the OIDC provider's ARN.
    To set it later, run `pulumi config set oidcProviderArn <arn>`.
    The program checks that the OIDC provider's audiences include `aws:<org-name>`.

    The key protects the organization the stack belongs to unless you set `pulumiOrganization` in the stack's configuration.

1. Deploy the stack, and then get the role and key ARNs:

    ```bash
    pulumi up
    pulumi stack output roleArn
    pulumi stack output keyArn
    ```

### In the AWS console

{{% notes type="warning" %}}
These steps follow the AWS console as it was when they were written.
If the console differs, see the AWS documentation for [creating a role for a web identity](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html) and [creating a KMS key](https://docs.aws.amazon.com/kms/latest/developerguide/create-symmetric-cmk.html).
{{% /notes %}}

To create the role:

1. In the IAM console, select **Roles**, then **Create role**.
1. Select **Web identity**, select `api.pulumi.com/oidc` as the **Identity provider** and `aws:<org-name>` as the **Audience**, then select **Next**.
1. Skip **Add permissions**: the key policy grants the role its access.
1. Name the role, then select **Create role**.
1. Open the role's **Trust relationships** tab, select **Edit trust policy**, and make sure it checks both the audience and the subject:

    ```json
    {
      "Version": "2012-10-17",
      "Statement": [
        {
          "Effect": "Allow",
          "Principal": {
            "Federated": "arn:aws:iam::123456789012:oidc-provider/api.pulumi.com/oidc"
          },
          "Action": "sts:AssumeRoleWithWebIdentity",
          "Condition": {
            "StringEquals": {
              "api.pulumi.com/oidc:aud": "aws:<org-name>",
              "api.pulumi.com/oidc:sub": "pulumi:cmk:pulumi.organization.login:<org-name>"
            }
          }
        }
      ]
    }
    ```

    The subject condition limits the role to Pulumi Cloud's customer managed key requests for your organization.

1. Note the role's ARN.

To create the key:

1. In the [KMS console](https://console.aws.amazon.com/kms/), select **Customer managed keys**, then **Create key**.
1. Select **Symmetric** and **Encrypt and decrypt**, then select **Next**.
1. Add an alias and labels as needed, then select **Next**.
1. Choose the key administrators, then select **Next**.
1. Under **Key users**, select the role you created, then select **Next**.
1. Check that the key policy lets the role use the key, then select **Finish**:

    ```json
    {
      "Sid": "Allow use of the key",
      "Effect": "Allow",
      "Principal": {
        "AWS": "arn:aws:iam::123456789012:role/<role-name>"
      },
      "Action": [
        "kms:Encrypt",
        "kms:Decrypt",
        "kms:GenerateDataKey"
      ],
      "Resource": "*"
    }
    ```

1. Note the key's ARN.

## Add the key in Pulumi Cloud

{{% notes type="info" %}}
When you add your organization's first customer managed key, it becomes the default, and Pulumi Cloud re-encrypts all of the organization's data keys with it.
The encrypted data itself doesn't change.
A banner on the **Customer managed keys** page shows the re-encryption's progress.
{{% /notes %}}

1. In Pulumi Cloud, navigate to **Settings** > **Access management** > **Customer managed keys**.
1. Select **Add customer-managed key**, then select **AWS KMS**.
1. For **Name**, enter a unique name for the key.
1. Enter the **Role ARN**.
1. Enter the **Key ARN**: the key's ARN, which contains `:key/`, not an alias ARN, which contains `:alias/`.
   Pulumi Cloud doesn't accept alias ARNs.
1. Select **Add**.

Before it saves the key, Pulumi Cloud checks that it can assume the role, generate a data key with your key, and decrypt it.

## Troubleshooting

If the check fails, Pulumi Cloud reports `Failed to access Customer Managed Key with OIDC`, along with the subject and audience of the token it used and the error from AWS:

- **`Not authorized to perform sts:AssumeRoleWithWebIdentity`**: the role doesn't trust the token.
  Check that the role ARN is right, that the OIDC provider's audiences include the audience shown, and that the trust policy's `aud` and `sub` conditions match the audience and subject shown.
- **An `AccessDenied` error from KMS**: the role can't use the key.
  Check that the key policy grants the role `kms:Encrypt`, `kms:Decrypt`, and `kms:GenerateDataKey`, and that the key ARN is right.

## Next steps

- [Rotate the key, move to a different key, or stop using customer managed keys](/docs/administration/guides/customer-managed-keys/rotate-or-stop-using/).
- Learn [how to revoke Pulumi Cloud's access to your key](/docs/administration/concepts/customer-managed-keys/#revoking-pulumi-clouds-access-to-your-key), and what happens when you do.
- [Audit your key's use](/docs/administration/concepts/customer-managed-keys/#auditing-key-use) in AWS CloudTrail.
