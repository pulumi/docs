---
title_tag: Configure OpenID Connect for AWS | Pulumi ESC
meta_desc: Give Pulumi ESC environments short-lived AWS credentials with OIDC, with one IAM role for each environment you choose.
title: AWS
h1: Configuring OpenID Connect for AWS
menu:
  esc:
    name: AWS
    parent: esc-guides-configuring-oidc
    weight: 1
aliases:
  - /docs/esc/environments/configuring-oidc/aws/
  - /docs/esc/providers/login/oidc-setup/aws/
  - /docs/esc/concepts/providers/login/oidc-setup/aws/
---

The [`aws-login`](/docs/esc/providers/login/aws-login/) provider gives a Pulumi ESC environment short-lived AWS credentials through OpenID Connect (OIDC).
No access key is created or stored.
This guide shows how to set up the trust in AWS, configure the environment, and keep each IAM role limited to the environments you choose.

## How it works

When an environment that uses `fn::open::aws-login` is opened:

1. Pulumi ESC issues an OIDC token signed by `https://api.pulumi.com/oidc`.
   Its audience is `aws:<your-org>`, and its subject names the environment.
   See [Default token claim](/docs/esc/guides/configuring-oidc/#default-token-claim) for the full list of claims.
1. Pulumi ESC calls AWS STS `AssumeRoleWithWebIdentity` with the token and the role's ARN.
   STS checks the token against the account's **OIDC provider** for `https://api.pulumi.com/oidc`, then against the role's **trust policy**.
1. The environment returns the role's temporary credentials.

Three settings decide who can get credentials:

| Setting | Where | What it controls |
|:--------|:------|:-----------------|
| Audiences (client IDs) | OIDC provider | Which Pulumi organizations' tokens the account accepts at all. Pulumi Cloud sets the audience from the organization that opens the environment, so another organization can't request yours. |
| `aud` condition | Role trust policy | Which organization can assume the role. |
| `sub` condition | Role trust policy | Which environments can assume the role. This is the main authorization decision. |

## Prerequisites

* Permission to create IAM roles in the AWS account and, if the account doesn't have one yet, an OIDC provider.
* If the account already has an OIDC provider for `https://api.pulumi.com/oidc`, permission to add an audience to it.
  An account can have only one, so check first with `aws iam list-open-id-connect-providers`.

{{< notes type="warning" >}}
This guide follows AWS documentation, which can change.
For the current details, see AWS's [Create an OpenID Connect (OIDC) identity provider in IAM](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_providers_create_oidc.html) and [Create a role for OpenID Connect federation](https://docs.aws.amazon.com/IAM/latest/UserGuide/id_roles_create_for-idp_oidc.html).
{{< /notes >}}

## Set up with a Pulumi program

The [AWS OIDC example](/dev/examples/aws-ts-oidc-provider-pulumi-cloud/) is a Pulumi program that sets up everything in this guide, including the ESC environments: one for Pulumi programs, with `AdministratorAccess` by default, and a read-only one for [Discovery](/docs/discovery-governance/).
It creates the account's OIDC provider, or, if you set `createOidcProvider` to `false`, uses the one the account already has.
To use it, create a project from the example and deploy it:

```bash
pulumi new https://github.com/pulumi/examples/tree/master/aws-ts-oidc-provider-pulumi-cloud
pulumi up
```

The example's README lists its configuration, such as the policies and the session duration.

## Set up with the AWS CLI

These commands create the same trust as the Pulumi program, for one role and one environment.
Replace the placeholders:

* `<org>`: your Pulumi organization.
* `<esc-project>/<environment>`: the ESC project and environment that will hold the login, such as `aws/prod`.
* `<account-id>`: the AWS account that holds the role.

1. Register Pulumi Cloud as the account's OIDC provider, or, if the account already has one, add your organization's audience to it:

    ```bash
    aws iam create-open-id-connect-provider \
      --url https://api.pulumi.com/oidc \
      --client-id-list aws:<org>
    ```

    ```bash
    aws iam add-client-id-to-open-id-connect-provider \
      --open-id-connect-provider-arn arn:aws:iam::<account-id>:oidc-provider/api.pulumi.com/oidc \
      --client-id aws:<org>
    ```

    AWS fetches the provider's certificate thumbprint itself, so you don't need to pass one.

1. Save the role's trust policy as `trust-policy.json`:

    ```json
    {
      "Version": "2012-10-17",
      "Statement": [
        {
          "Effect": "Allow",
          "Principal": {
            "Federated": "arn:aws:iam::<account-id>:oidc-provider/api.pulumi.com/oidc"
          },
          "Action": "sts:AssumeRoleWithWebIdentity",
          "Condition": {
            "StringEquals": {
              "api.pulumi.com/oidc:aud": "aws:<org>",
              "api.pulumi.com/oidc:sub": "pulumi:environments:pulumi.organization.login:<org>:currentEnvironment.name:<esc-project>/<environment>"
            }
          }
        }
      ]
    }
    ```

    The `sub` condition is the subject the environment presents when it sets `subjectAttributes: [currentEnvironment.name]`, as in step 4.
    It names the environment that defines `fn::open::aws-login`, even when another environment imports it.
    See [How attributes resolve across imported environments](/docs/esc/guides/configuring-oidc/#how-attributes-resolve-across-imported-environments).

1. Create the role and attach a policy to it:

    ```bash
    aws iam create-role \
      --role-name pulumi-esc-prod \
      --assume-role-policy-document file://trust-policy.json

    aws iam attach-role-policy \
      --role-name pulumi-esc-prod \
      --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
    ```

    For which policy to attach, see [Choosing policies](#choosing-policies).

1. Create the environment.
   In the [Pulumi Cloud console](https://app.pulumi.com/), or with [`pulumi env init`](/docs/iac/cli/commands/pulumi_env_init/), create `<esc-project>/<environment>` with this definition:

    ```yaml
    values:
      aws:
        login:
          fn::open::aws-login:
            oidc:
              roleArn: arn:aws:iam::<account-id>:role/pulumi-esc-prod
              sessionName: pulumi-esc
              duration: 1h
              subjectAttributes:
                - currentEnvironment.name
      environmentVariables:
        AWS_ACCESS_KEY_ID: ${aws.login.accessKeyId}
        AWS_SECRET_ACCESS_KEY: ${aws.login.secretAccessKey}
        AWS_SESSION_TOKEN: ${aws.login.sessionToken}
    ```

    Set `duration` explicitly.
    It defaults to `2h`, but a role allows one-hour sessions unless you raise its maximum; see [Session duration](#session-duration).
    For what each value does, see [`aws-login`](/docs/esc/providers/login/aws-login/).

1. Check that the environment returns credentials:

    ```bash
    pulumi env open <org>/<esc-project>/<environment>
    ```

To give another environment its own access, create another role whose `sub` condition names that environment.

## Set up with the Pulumi CLI

{{< experimental-feature />}}

The [`pulumi env setup aws`](/docs/iac/cli/commands/pulumi_env_setup_aws/) command (Pulumi CLI v3.261.0 and later) does the same steps as the AWS CLI section in each account you select.
It creates the OIDC provider or adds your organization's audience to the existing one, creates a role that trusts only the new environment, and creates that environment.
Log in to Pulumi Cloud first with `pulumi login`, then run:

```bash
pulumi env setup aws --policy AdministratorAccess
```

`--policy` accepts `AdministratorAccess`, `ReadOnlyAccess`, or any policy ARN; see [Choosing policies](#choosing-policies).
Pass `--account` to choose the AWS accounts, `--sso` to sign in through AWS IAM Identity Center and set up several accounts in one run, and `--yes` to skip the confirmation prompts.

The command sets `duration: 1h` and leaves the role's maximum session duration at one hour.

## Use the credentials

To use the credentials in a Pulumi program, add the environment to the stack's configuration file, `Pulumi.<stack>.yaml`.
The Pulumi AWS provider then reads the credentials from the environment variables:

```yaml
environment:
  - <esc-project>/<environment>
```

To run a CLI such as `aws` or `kubectl` with the credentials, use [`pulumi env run`](/docs/iac/cli/commands/pulumi_env_run/):

```bash
pulumi env run <org>/<esc-project>/<environment> -- aws s3 ls
```

Because the trust policy names the environment that defines the login, every stack and environment that imports it gets the same credentials, with no change to the role.

## Session duration

The credentials last as long as the `duration` input of [`aws-login`](/docs/esc/providers/login/aws-login/#inputs), which defaults to `2h`.
A role's maximum session duration defaults to one hour, and STS rejects a longer `duration`, so either set `duration: 1h` or raise the role's maximum.

A Pulumi operation that runs longer than the session fails once the credentials expire.
To allow longer sessions, up to 12 hours, raise the role's maximum and set `duration` to match:

```bash
aws iam update-role --role-name pulumi-esc-prod --max-session-duration 7200
```

## Choosing policies

* **For Pulumi programs**, use `AdministratorAccess`, which is what `pulumi env setup aws` suggests.
  The policy needs to cover everything your stacks deploy, and a program that creates IAM roles, as many do for Lambda functions or EC2 instances, needs IAM permissions.
* **For Pulumi programs that don't manage IAM**, `PowerUserAccess` is enough.
* **For Discovery scans and other read-only tools**, use `ReadOnlyAccess`, in an environment of its own with a role of its own.

You can attach narrower policies instead, but then every new resource type a program manages can need another permission, and its updates fail until someone grants it.
To narrow one environment's session without changing the role, set `policyArns` in [`aws-login`](/docs/esc/providers/login/aws-login/#scoping-down-a-session).

## Security considerations

* **Always add a `sub` condition.**
  A role ARN isn't secret.
  If the trust policy checks only the audience, or matches the subject with a wildcard such as `…:env:*`, any environment in your organization can assume the role.
* **Use one role per environment.**
  A trust policy is one document, so stacks that each add a subject to a shared role overwrite each other's changes.
  A role per environment also makes it clear which environment has which access.
* **Control who can open those environments.**
  Anyone who can open an environment can assume its role, and so can anyone who can open an environment that [imports](/docs/esc/concepts/imports/) it.
  Control access with [Pulumi Cloud role-based access control](/docs/administration/concepts/rbac/).
* **Keep the OIDC provider in one place.**
  AWS allows only one OIDC provider per issuer URL in an account.
  Trusting another environment doesn't need a change to the provider, only another role.
  See [Sharing the OIDC provider](#sharing-the-oidc-provider).

## Sharing the OIDC provider

Because an account has only one OIDC provider for `https://api.pulumi.com/oidc`, a second `create-open-id-connect-provider` call, or a second Pulumi stack that creates it, fails with `EntityAlreadyExists`.

* **Create the provider in one stack, or outside Pulumi.**
  Other stacks look it up with [`aws.iam.getOpenIdConnectProvider`](/registry/packages/aws/api-docs/iam/getopenidconnectprovider/) and use its ARN in their trust policies:

    ```typescript
    import * as aws from "@pulumi/aws";

    const provider = aws.iam.getOpenIdConnectProviderOutput({
        url: "https://api.pulumi.com/oidc",
    });
    ```

* **Change the audiences with the AWS CLI.**
  The provider's audiences, its client IDs, are a single list, and neither `aws.iam.OpenIdConnectProvider` nor `aws-native:iam:OidcProvider` has a separate resource for one client ID.
  You add an audience for each Pulumi organization that uses the account, and the bare `<org>` audience for [Pulumi Deployments](/docs/deployments/guides/oidc/aws/).
  Add or remove one with `aws iam add-client-id-to-open-id-connect-provider` and `aws iam remove-client-id-from-open-id-connect-provider`, which leave the other audiences alone.
  If a stack owns the provider, set [`ignoreChanges: ["clientIdLists"]`](/docs/iac/concepts/resources/options/ignorechanges/) on it, so its next update doesn't remove audiences added that way.

## Environments in the default project

Environments in the legacy `default` project get tokens with the bare `<org>` audience instead of `aws:<org>`.
To use one of them, add `<org>` to the OIDC provider's audiences and use it in the trust policy's `aud` condition.
New environments can't be created in the `default` project.

## Troubleshooting

### Not authorized to perform sts:AssumeRoleWithWebIdentity

```text
could not authenticate with AWS.

Please ensure that your trust relationship is correct.
Subject: "pulumi:environments:pulumi.organization.login:<org>:currentEnvironment.name:<esc-project>/<environment>"
Audience: "aws:<org>"
...
api error AccessDenied: Not authorized to perform sts:AssumeRoleWithWebIdentity
```

The token's audience or subject doesn't match the role's trust policy.
Compare the `Subject` and `Audience` in the error with the role's `sub` and `aud` conditions.

* Check that the `aud` condition is `aws:<org>`, with the organization that owns the environment.
* Check that the `sub` condition names this environment, and that the environment sets `subjectAttributes: [currentEnvironment.name]`.
  Without `subjectAttributes`, the subject is `pulumi:environments:org:<org>:env:<esc-project>/<environment>` when you open the environment directly, and `pulumi:environments:org:<org>:env:<yaml>` when a Pulumi stack opens it, so no single `sub` condition matches both.
  Environment names are case-sensitive.
* Check that the role's principal is the account's OIDC provider for `api.pulumi.com/oidc`.

### Web identity token could not be validated

```text
InvalidIdentityToken: The web identity token provided could not be validated. See the AssumeRoleWithWebIdentity documentation for requirements.
```

The account's OIDC provider doesn't list your organization's audience.
Add it with `aws iam add-client-id-to-open-id-connect-provider`; see [Sharing the OIDC provider](#sharing-the-oidc-provider).

### Duration exceeds the role's maximum session duration

```text
api error ValidationError: The requested DurationSeconds exceeds the MaxSessionDuration set for this role.
```

The environment asks for a longer session than the role allows.
If the environment doesn't set `duration`, it asks for the `2h` default.
See [Session duration](#session-duration).

### Provider already exists

```text
An error occurred (EntityAlreadyExists) when calling the CreateOpenIDConnectProvider operation: An OIDC provider with the URL https://api.pulumi.com/oidc already exists.
```

The account already has an OIDC provider for `https://api.pulumi.com/oidc`.
Add your organization's audience to it instead of creating another; see [Sharing the OIDC provider](#sharing-the-oidc-provider).
