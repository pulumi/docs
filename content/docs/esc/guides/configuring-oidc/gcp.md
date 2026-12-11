---
title_tag: Configure OpenID Connect for Google Cloud | Pulumi ESC
meta_desc: Give Pulumi ESC environments short-lived Google Cloud credentials with OIDC, limited to your Pulumi organization and the environments you choose.
title: Google Cloud
h1: Configuring OpenID Connect for Google Cloud
menu:
  esc:
    name: Google Cloud
    parent: esc-guides-configuring-oidc
    weight: 5
aliases:
  - /docs/esc/environments/configuring-oidc/gcp/
  - /docs/esc/providers/login/oidc-setup/gcp/
  - /docs/esc/concepts/providers/login/oidc-setup/gcp/
---

The [`gcp-login`](/docs/esc/providers/login/gcp-login/) provider gives a Pulumi ESC environment short-lived Google Cloud credentials through OpenID Connect (OIDC) and [workload identity federation](https://cloud.google.com/iam/docs/workload-identity-federation).
No service account key is created or stored.
This guide shows how to set up the trust in Google Cloud, configure the environment, and keep access limited to your Pulumi organization and to the environments you choose.

## How it works

When an environment that uses `fn::open::gcp-login` is opened:

1. Pulumi ESC issues an OIDC token signed by `https://api.pulumi.com/oidc`.
   Its audience is `gcp:<your-org>`, and its claims name the organization, the environment, and the user who opened it.
   See [Default token claim](/docs/esc/guides/configuring-oidc/#default-token-claim) for the full list.
1. Pulumi ESC exchanges the token with Google's Security Token Service.
   A **workload identity pool provider** checks the issuer, the audience, and an optional attribute condition, then maps the token's claims to a federated identity.
1. Pulumi ESC uses the federated identity to impersonate a **service account**.
   Google allows this only if the service account grants `roles/iam.workloadIdentityUser` to that identity.
1. The environment returns the service account's access token.

Three settings decide who can get credentials:

| Setting | Where | What it controls |
|:--------|:------|:-----------------|
| Allowed audience | Provider | Only tokens for `gcp:<your-org>` are accepted. Pulumi Cloud sets the audience from the organization that opens the environment, so another organization can't request it. |
| Attribute condition | Provider | Which tokens the pool accepts at all. This guide requires the `org` claim to be your organization. |
| `roles/iam.workloadIdentityUser` binding | Service account | Which environments can act as the service account. This is the main authorization decision. |

## Prerequisites

* A Google Cloud project to hold the workload identity pool and the service accounts, and `roles/owner` on it.
  The service accounts can be granted roles on other projects too.
* The IAM, IAM Service Account Credentials, and Security Token Service APIs (`iam.googleapis.com`, `iamcredentials.googleapis.com`, and `sts.googleapis.com`) enabled in that project.
* If your Google Cloud organization enforces the `constraints/iam.workloadIdentityPoolProviders` org policy, add `https://api.pulumi.com/oidc` to its allowed issuer URIs.

{{< notes type="warning" >}}
This guide follows Google Cloud's documentation, which can change.
For the current details, see Google Cloud's [workload identity federation with other providers](https://cloud.google.com/iam/docs/workload-identity-federation-with-other-providers) and [best practices for workload identity federation](https://cloud.google.com/iam/docs/best-practices-for-using-workload-identity-federation).
{{< /notes >}}

## Set up with a Pulumi program

The [Google Cloud OIDC example](/dev/examples/gcp-ts-oidc-provider-pulumi-cloud/) is a Pulumi program that sets up everything in this guide, including the ESC environments: one for Pulumi programs, with `roles/editor` by default, and a read-only one for [Discovery](/docs/discovery-governance/).
To use it, create a project from the example, which prompts for the Google Cloud project to use, and deploy it:

```bash
pulumi new https://github.com/pulumi/examples/tree/master/gcp-ts-oidc-provider-pulumi-cloud
pulumi up
```

The example's README lists its configuration, such as the target projects, the roles, and the credential lifetime.

## Set up with the gcloud CLI

These commands create the same trust as the Pulumi program, for one service account and one environment.
Replace the placeholders:

* `<org>`: your Pulumi organization.
* `<esc-project>/<environment>`: the ESC project and environment that will hold the login, such as `gcp/prod`.
* `<project-id>` and `<project-number>`: the Google Cloud project that holds the pool and the service account.
  Find the number with `gcloud projects describe <project-id> --format="value(projectNumber)"`.

1. Create the workload identity pool:

    ```bash
    gcloud iam workload-identity-pools create pulumi-esc \
      --project <project-id> --location global
    ```

1. Create the provider:

    ```bash
    gcloud iam workload-identity-pools providers create-oidc pulumi-esc \
      --project <project-id> --location global \
      --workload-identity-pool pulumi-esc \
      --issuer-uri https://api.pulumi.com/oidc \
      --allowed-audiences gcp:<org> \
      --attribute-mapping "google.subject=assertion.trigger_user + '@' + assertion.current_env,attribute.env=assertion.current_env" \
      --attribute-condition "assertion.org == '<org>'"
    ```

    The attribute mapping does two things:

    * `attribute.env` is the environment that defines `fn::open::gcp-login`, even when another environment imports it.
      The service account binding in step 4 matches on it.
    * `google.subject` names the user and the environment, so Cloud Audit Logs record both.
      See [Audit logs](#audit-logs).

1. Create the service account and grant it roles on each project it manages:

    ```bash
    gcloud iam service-accounts create pulumi-esc --project <project-id>

    gcloud projects add-iam-policy-binding <project-id> \
      --member serviceAccount:pulumi-esc@<project-id>.iam.gserviceaccount.com \
      --role roles/editor
    ```

    For which roles to grant, see [Choosing roles](#choosing-roles).

1. Let the environment impersonate the service account:

    ```bash
    gcloud iam service-accounts add-iam-policy-binding \
      pulumi-esc@<project-id>.iam.gserviceaccount.com \
      --project <project-id> \
      --role roles/iam.workloadIdentityUser \
      --member "principalSet://iam.googleapis.com/projects/<project-number>/locations/global/workloadIdentityPools/pulumi-esc/attribute.env/<esc-project>/<environment>"
    ```

    Run this once for each environment that should use the service account.

1. Create the environment.
   In the [Pulumi Cloud console](https://app.pulumi.com/), or with [`pulumi env init`](/docs/iac/cli/commands/pulumi_env_init/), create `<esc-project>/<environment>` with this definition:

    ```yaml
    values:
      gcp:
        login:
          fn::open::gcp-login:
            project: <project-number>
            oidc:
              workloadPoolId: pulumi-esc
              providerId: pulumi-esc
              serviceAccount: pulumi-esc@<project-id>.iam.gserviceaccount.com
      pulumiConfig:
        gcp:project: <project-id>
      environmentVariables:
        GOOGLE_PROJECT: <project-id>
        GOOGLE_CLOUD_PROJECT: <project-id>
        CLOUDSDK_CORE_PROJECT: <project-id>
        GOOGLE_OAUTH_ACCESS_TOKEN: ${gcp.login.accessToken}
        CLOUDSDK_AUTH_ACCESS_TOKEN: ${gcp.login.accessToken}
    ```

    For what each value does, see [`gcp-login`](/docs/esc/providers/login/gcp-login/).

1. Check that the environment returns credentials:

    ```bash
    pulumi env open <org>/<esc-project>/<environment>
    ```

    IAM changes can take a few minutes to take effect.
    Until then, this fails with a [permission denied error](#permission-denied-when-getting-an-access-token).

## Set up with the Pulumi CLI

{{< experimental-feature />}}

The [`pulumi env setup gcp`](/docs/iac/cli/commands/pulumi_env_setup_gcp/) command (Pulumi CLI v3.261.0 and later) creates a workload identity pool and provider, a service account with the role you choose, and an ESC environment that uses it, in each project you select.
It authenticates with Google Application Default Credentials, so run `gcloud auth application-default login` first, then log in to Pulumi Cloud with `pulumi login` and run:

```bash
pulumi env setup gcp --policy roles/editor
```

`--policy` accepts any role.
Use `roles/editor` for an environment that Pulumi programs use, `roles/owner` if those programs manage IAM, and `roles/viewer` for one that only [Discovery](/docs/discovery-governance/) uses; see [Choosing roles](#choosing-roles).
Pass `--project-id` to choose the Google Cloud projects, and `--yes` to skip the confirmation prompts.

The command binds the service account to the environment's exact subject rather than to `attribute.env`, and sets `subjectAttributes: [currentEnvironment.name]` in the environment so the subject matches.
It doesn't set an attribute condition or a credential lifetime longer than one hour.

## Use the credentials

To use the credentials in a Pulumi program, add the environment to the stack's configuration file, `Pulumi.<stack>.yaml`.
The Pulumi Google Cloud provider then uses the environment's project and access token:

```yaml
environment:
  - <esc-project>/<environment>
```

To run a CLI such as `gcloud` or `kubectl` with the credentials, use [`pulumi env run`](/docs/iac/cli/commands/pulumi_env_run/):

```bash
pulumi env run <org>/<esc-project>/<environment> -- gcloud storage buckets list
```

## Credential lifetime

The access token lasts one hour by default.
A Pulumi operation that runs longer fails once the token expires, so set the `oidc.tokenLifetime` input of [`gcp-login`](/docs/esc/providers/login/gcp-login/#inputs) to cover your longest operation, such as `2h`.

Google Cloud allows up to 12 hours, but only for service accounts listed in the `constraints/iam.allowServiceAccountCredentialLifetimeExtension` org policy.
To allow it on the project that holds the service account, save this policy as `lifetime-policy.yaml`:

```yaml
name: projects/<project-id>/policies/iam.allowServiceAccountCredentialLifetimeExtension
spec:
  rules:
    - values:
        allowedValues:
          - pulumi-esc@<project-id>.iam.gserviceaccount.com
```

Then apply it:

```bash
gcloud org-policies set-policy lifetime-policy.yaml
```

Setting an org policy requires `roles/orgpolicy.policyAdmin`, which Google Cloud grants only at the organization level, and a project that belongs to a Google Cloud organization.
The policy replaces any existing policy for this constraint on the project.

## Choosing roles

* **For Pulumi programs that don't manage IAM**, use `roles/editor`.
  It can create and manage most resources, but it has no `setIamPolicy` permissions, so it can't grant roles.
* **For Pulumi programs that manage IAM**, such as granting a role on a bucket, a service account, or a Cloud Run service, use `roles/owner`.
  It's the only basic role with the `setIamPolicy` permissions that requires.
  Because the service account can grant itself any access, control who can open the environment as you would any other owner credential.
* **For Discovery scans and other read-only tools**, use `roles/viewer`, in an environment of its own with a service account of its own.

You can grant narrower predefined roles instead of `roles/editor` or `roles/owner`, but then every new resource type a program manages can need another role, and its updates fail until someone grants it.

## Security considerations

* **Limit the pool to your organization.**
  The allowed audience already limits tokens to your organization.
  The attribute condition `assertion.org == '<org>'` states the same rule in the pool itself, so it still holds if you later add audiences for your other Pulumi organizations.
* **Bind each service account to specific environments.**
  Bind `roles/iam.workloadIdentityUser` to `principalSet://…/attribute.env/<esc-project>/<environment>` for each environment.
  A binding to `principalSet://…/workloadIdentityPools/<pool>/*` lets every token the pool accepts impersonate the service account.
* **Control who can open those environments.**
  Anyone who can open an environment can act as its service account, and so can anyone who can open an environment that [imports](/docs/esc/concepts/imports/) it, because `current_env` names the environment that defines the login.
  Control access with [Pulumi Cloud role-based access control](/docs/administration/concepts/rbac/).
* **Add bindings without replacing them.**
  In a Pulumi program, grant roles with `gcp.serviceaccount.IAMMember` and `gcp.projects.IAMMember`, which each add one member.
  `IAMBinding` owns every member of a role and `IAMPolicy` owns the whole policy, so stacks that use them overwrite each other's bindings.
* **Use one pool per Pulumi organization.**
  A provider's allowed audiences are one list, and Google [recommends one provider per pool](https://cloud.google.com/iam/docs/best-practices-for-using-workload-identity-federation).
  To trust another Pulumi organization, create another pool and provider.

## Audit logs

With the attribute mapping in this guide, Cloud Audit Logs record the federated identity, `<user>@<esc-project>/<environment>`, on every change made with the credentials.
Admin Activity audit logs are always on, so this needs no configuration.
The entry's `protoPayload.authenticationInfo` names the service account and, in `serviceAccountDelegationInfo`, the identity behind it:

```json
"authenticationInfo": {
  "principalEmail": "pulumi-esc@my-project-12345.iam.gserviceaccount.com",
  "serviceAccountDelegationInfo": [
    {
      "principalSubject": "principal://iam.googleapis.com/projects/123456789012/locations/global/workloadIdentityPools/pulumi-esc/subject/alice@gcp/prod"
    }
  ]
}
```

To list every change made through an environment:

```bash
gcloud logging read --project <project-id> \
  'protoPayload.authenticationInfo.serviceAccountDelegationInfo.principalSubject:"@gcp/prod"'
```

Google limits the mapped subject to 127 bytes, so the user login, ESC project, and environment name together must stay under about 125 characters.

## Binding to the subject

Instead of `attribute.env`, you can bind a service account to the token's exact subject.
`pulumi env setup gcp` sets up pools this way.
It's no more secure than the `attribute.env` binding: both trust exactly one environment and the environments that import it.
It has two drawbacks: audit logs show only the environment, not the user who opened it, and it leaves less room for the environment name.
Use it only to match a pool that's already set up this way.
To bind to the subject, use a principal like this one:

```text
principal://iam.googleapis.com/projects/<project-number>/locations/global/workloadIdentityPools/<pool-id>/subject/<subject>
```

Map `google.subject` to `assertion.sub`, and set `subjectAttributes` in the environment:

```yaml
values:
  gcp:
    login:
      fn::open::gcp-login:
        project: <project-number>
        oidc:
          workloadPoolId: <pool-id>
          providerId: <provider-id>
          serviceAccount: <service-account-email>
          subjectAttributes:
            - currentEnvironment.name
```

The subject is then `pulumi:environments:pulumi.organization.login:<org>:currentEnvironment.name:<esc-project>/<environment>`.
For how attributes form the subject, see [Custom token claim](/docs/esc/guides/configuring-oidc/#custom-token-claim).

Always set `subjectAttributes` when you bind to the subject.
The default subject, `pulumi:environments:org:<org>:env:<esc-project>/<environment>`, names the environment that was *opened*, so it changes for every stack or environment that imports this one, and no single binding matches them all.

The fixed subject prefix uses about 70 bytes of Google's 127-byte limit, plus the organization name, which leaves less room for the environment name than the `attribute.env` binding does.

## Troubleshooting

### Credential rejected by the attribute condition

```text
status code 400: {"error":"unauthorized_client","error_description":"The given credential is rejected by the attribute condition."}
```

The token's claims don't match the provider's attribute condition.
Check that the organization in the condition matches the organization that owns the environment.
If the condition checks `assertion.sub`, check that the environment sets the `subjectAttributes` it expects.

### Permission denied when getting an access token

```text
generating impersonation token: status code 403: {
  "error": {
    "message": "Permission 'iam.serviceAccounts.getAccessToken' denied on resource (or it may not exist). ..."
```

The token exchange worked, but the service account doesn't trust this environment.

* New bindings can take a few minutes to take effect.
* Check the `roles/iam.workloadIdentityUser` binding on the service account against the environment name, or against the `Subject` that the error message prints if you bind to the subject.
  Environment names are case-sensitive.

### Token lifetime longer than one hour rejected

```text
Access tokens for service account <email> can not have lifetimes of more than 1 hour. Use the Org Policy Constraint constraints/iam.allowServiceAccountCredentialLifetimeExtension to allow up to 12 hours.
```

`tokenLifetime` is longer than one hour, and the org policy doesn't list the service account.
See [Credential lifetime](#credential-lifetime).
After you set the policy, it can take a few minutes to take effect.

If `gcloud org-policies set-policy` fails because the Org Policy API requires a quota project, add `--billing-project <project-id>`.

### Subject longer than 127 bytes

```text
status code 400: {"error":"invalid_request","error_description":"The size of mapped attribute google.subject exceeds the 127 bytes limit. ..."}
```

The subject that the attribute mapping produces is too long.
Shorten the ESC project or environment name, or, if you set `subjectAttributes`, remove attributes such as `pulumi.user.login`.

### Pool or provider not found

```text
status code 400: {"error":"invalid_target","error_description":"The target service indicated by the \"audience\" parameters is invalid. This might either be because the pool or provider is disabled or deleted or because it doesn't exist."}
```

Check that `project` is the number of the project that holds the pool, and that `workloadPoolId` and `providerId` match the pool and provider.

### Invalid audience

```text
status code 400: {"error":"invalid_request","error_description":"Invalid value for \"audience\". This value should be the full resource name of the Identity Provider. ..."}
```

The environment sets `oidc.region` to something other than `global`.
Workload identity pools are global, so remove `oidc.region` or set it to `global`; see [`gcp-login`](/docs/esc/providers/login/gcp-login/#inputs).
