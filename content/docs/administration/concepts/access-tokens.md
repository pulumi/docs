---
title_tag: "Pulumi Cloud: Access Tokens"
meta_desc: Learn about the various types of access tokens for Pulumi Cloud.
title: Access tokens
h1: Pulumi Cloud access tokens
menu:
  administration:
    name: Access tokens
    parent: administration-concepts
    weight: 8
aliases:
- /docs/administration/access-identity/access-tokens/
- /docs/intro/pulumi-service/organization-access-tokens/
- /docs/intro/pulumi-cloud/organization-access-tokens/
- /docs/intro/pulumi-service/team-access-tokens/
- /docs/intro/pulumi-cloud/team-access-tokens/
- /docs/pulumi-cloud/access-management/organization-access-tokens/
- /docs/pulumi-cloud/access-management/team-access-tokens/
- /docs/pulumi-cloud/access-management/access-tokens/
---

Use access tokens to sign into Pulumi Cloud via the CLI or automate your usage of Pulumi Cloud using the REST API. Learn more about the REST API in the [Pulumi Cloud REST API docs](/docs/reference/cloud-rest-api/).

The token you use for `pulumi login` also authorizes the [`pulumi api`](/docs/iac/cli/api/) command, which calls any REST API endpoint directly from the CLI without needing to set the `Authorization` header yourself.

Pulumi offers three types of access tokens:

1. **Personal tokens**, which carry the permissions of the individual user who created them. Personal tokens are available to all Pulumi Cloud users.
1. **Organization tokens**, which authenticate as the organization itself rather than any individual user. Actions taken with organization tokens appear in audit logs attributed to the organization. Organization tokens are available in the Essentials, Pro, and Enterprise editions.
1. **Team tokens**, which authenticate as a specific team within an organization rather than any individual user. Actions taken with team tokens are attributed to the team's [service principal](#how-team-tokens-are-identified). Team tokens are only available to Pro and Enterprise customers.

When using tokens, be mindful of the following security best practices:

* Organization and team access tokens are machine tokens that are not connected to a user account, and therefore should only be used in scenarios like CI/CD pipelines, where the Pulumi actions are not being performed directly by a particular user.
* Tokens can optionally be assigned an expiration period of up to two years, at which point the token will no longer be valid for any Pulumi operation. Expired tokens cannot be refreshed or reactivated. It's strongly recommended that you assign an expiration to your token to encourage token rotation and improve your organization's security posture. Organization administrators can make expiries mandatory with an [access token expiry policy](#access-token-expiry-policy).
* Access tokens can create stacks if the organization's access management settings permit all members to do so, or if the token's assigned role includes the `stack:create` scope. Admin organization tokens always have this capability. A stack created with a token carries an automatic [creator grant](/docs/administration/concepts/rbac/#creator-grants) of the Stack Admin permission set, including deletion. That grant is held by the identity the token authenticates as (the organization for an organization token, or the team's service principal for a team token), not by the person who created the token, and it persists for as long as the stack exists. To keep a long-lived token from accumulating Stack Admin on every stack it creates, transfer the stack's ownership to a break-glass user once the stack exists, from the stack's **Settings** > **Access** page. See [RBAC](/docs/administration/concepts/rbac/) for more on how org-wide settings and role scopes interact.

## Personal access tokens

Personal access tokens carry the same permissions as your Pulumi Cloud user. This includes all organization memberships, team memberships, and role assignments that apply to you across every Pulumi Cloud organization you belong to.

### Creating personal access tokens

To create an access token:

1. Select **Personal access tokens** from the user menu.
1. Select **Create token**, which will open a dialog.
1. Optionally, you may assign a description for additional context.
1. Choose an expiration period of up to two years. You may also choose that the token does not expire.
1. Select **Create token** in the dialog to create the token.

It is strongly recommended that you choose an expiration period for all access tokens you create.

### Deleting personal access tokens

To delete an access token:

1. Select **Personal access tokens** from the user menu.
1. Select **Delete token** from the 3-dot menu at the end of the table row.

## Organization access tokens {#creating-an-organization-access-token}

{{< pulumi-cloud "org-team-access-tokens" />}}

Organization tokens authenticate as the organization itself rather than any individual user. They are the recommended token type for any automated or non-interactive workflow, including:

* **CI/CD pipelines**: deploying infrastructure updates without tying operations to an individual's account.
* **Drift detection**: monitoring stacks across the organization for configuration drift.
* **Policy enforcement**: running compliance checks or applying policy packs programmatically.
* **Org-level reporting**: querying stack state or resource data for dashboards and auditing.

Unlike personal tokens, organization tokens are scoped to a single organization and are not affected when team members join or leave. By assigning a [custom role](/docs/administration/concepts/rbac/roles/) with only the scopes your automation needs, you can follow the principle of least privilege and limit the blast radius of any single token.

### What organization tokens can do

An organization token can do anything its assigned [RBAC role](/docs/administration/concepts/rbac/roles/) permits. By assigning different roles, you can scope a token to exactly the operations your automation needs — for example, a token that can only read stack state, or one that can deploy updates to a specific set of stacks. If no role is assigned at creation time, the token gets the [permissions for tokens without a role](#organization-wide-role-settings).

A token without a role can't administer the organization. It can't manage members, teams, roles, access tokens, OIDC issuers, webhooks, or policies, and it can't read audit logs. Assign a role to any token that needs one of these, and prefer a role for every token, so that the token can do only what its automation needs.

Organizations on the restricted [permission mode](/docs/administration/concepts/rbac/permission-modes/) require a role for every organization token.

Actions taken by organization tokens appear in audit logs attributed to the organization rather than an individual user, with the token's unique name surfaced in every event.

### Who can manage organization tokens

Any organization admin can create, view, and delete organization tokens via **Settings** > **Access Management** > **Access Tokens**. Tokens are not owned by the admin who created them — if that person leaves the organization, other admins retain full access. Each token's name must be unique across all organization and team tokens in the organization, including deleted tokens, so that tokens can be reliably identified in audit logs and incident response.

Creating or deleting an organization token requires a user credential, such as a personal access token. A request authenticated with an organization or team access token fails with `403 Forbidden: Machine tokens are not allowed to perform this operation`, whatever role the token has, including Admin. This is a security control: if a token could create organization tokens, a leaked token could create new ones and keep access after the original was revoked. To automate organization token management, for example with the [Pulumi Cloud provider](/registry/packages/pulumiservice/), use a personal access token that belongs to a dedicated service-account user.

Deleting a token immediately revokes its access; all further operations using it will fail as unauthorized. The token name is permanently reserved after deletion to preserve audit log integrity.

## Team access tokens

{{< pulumi-cloud "teams" />}}

Team tokens are machine tokens scoped to the resources and permissions of a specific team. They are useful for automated processes (like CI/CD pipelines) that should only be able to access the infrastructure a particular team owns. This avoids the need to use a personal token from any individual team member.

### What team tokens can do

A team token's effective permissions are the union of all [roles and entity access assigned to that team](/docs/administration/concepts/rbac/teams/), evaluated at the time of each request. In organizations on the permissive [permission mode](/docs/administration/concepts/rbac/permission-modes/), a team token also gets the organization-wide [default permissions](#organization-wide-role-settings) on stacks, environments, and cloud accounts. In restricted organizations, it gets only what its team was given. If the team's role assignments change — for example, the team is granted access to a new set of stacks — the token's capabilities update automatically without any token recreation. This makes team tokens a good fit for long-lived automation where access needs may evolve over time.

As with organization tokens, team token activity is recorded in audit logs with the token's name, keeping actions traceable without exposing individual users.

### How team tokens are identified

Every team has a *service principal*: a machine identity that Pulumi Cloud creates for the team and that all of the team's tokens authenticate as.
This is a Pulumi Cloud identity, unrelated to a Microsoft Entra ID service principal.

The service principal is named `Service Principal for team <team-name>`, with the login `team-account:<team-id>`.
It appears as the actor wherever a team token acts, including:

* The `user` field of [audit log events](/docs/administration/reference/audit-log-formats/), alongside the token's name.
* The stack's update history.
* The `actor` claim of [OIDC tokens issued by Pulumi ESC](/docs/esc/guides/configuring-oidc/).

Team service principals don't appear in the organization's member list or on the **Service Principals** tab, and don't count toward its seats.

When a team token creates a stack, two grants are added:

* The team's service principal receives the stack's [creator grant](/docs/administration/concepts/rbac/#creator-grants).
* The team receives the Stack Admin permission set on the stack, so the team's members can manage it.

No other team gets access to the stack unless its own roles or the organization's default stack permission grant it.

{{% notes type="warning" %}}
Every team's service principal also shares the organization's creator grants.
That gives each team token Stack Admin on every stack created with an organization token, and on every stack created with any team token before team tokens had their own service principals.
The same applies to environments and cloud accounts created those ways.

This is by design because team tokens used to authenticate as the organization, so the organization holds the creator grants for everything they created.
Many pipelines rely on that access, and Pulumi Cloud kept it in place when team tokens moved to service principals so that existing automation would keep working.
Those older grants don't record which team's token created the stack, so the access extends to every team token in the organization, not only the team that created it.

To keep team tokens off a stack like this, transfer the stack's ownership to a break-glass user from the stack's **Settings** > **Access** page.
{{% /notes %}}

If the team is deleted, its service principal is deleted with it, along with the service principal's creator grants.
The stack update history the service principal recorded is reassigned to the organization.

### Who can manage team tokens

Organization admins and team admins can create and delete team tokens. Tokens are found under the team's page (**Teams** > select a team > **Access Tokens**) and are not owned by the admin who created them. Each token name must be unique across all organization and team tokens in the organization, including deleted tokens. Unlike organization tokens, team tokens can also be created by a machine token whose role grants enough permission.

Deleting a token immediately revokes its access. The token name is permanently reserved after deletion to preserve audit log integrity.

## Permissions for tokens without a role {#organization-wide-role-settings}

These settings decide the permissions of organization access tokens without a role. In organizations on the permissive [permission mode](/docs/administration/concepts/rbac/permission-modes/), team tokens get these permissions too, on top of their team's own access.

| Setting | What it controls |
|---------|------------------|
| **Stack permissions** | Permissions on every stack in the organization: None, Read, or Write. Write includes updates but not deleting stacks. |
| **Environment permissions** | Permissions on every environment: None, Read, Open, or Write. |
| **Account permissions** | Permissions on every cloud account: None, Read, Write, or Admin. |
| **Allow these tokens to create stacks and transfer stacks to this organization** | Creating stacks and transferring stacks in. |
| **Allow these tokens to create accounts** | Creating cloud accounts. |
| **Allow these tokens to create teams** | Creating teams. |
| **Allow stack admins to transfer stacks to another organization** | Transferring stacks out, for anyone who administers a stack. |
| **Allow stack admins to delete stacks** | Deleting stacks, for anyone who administers a stack. |

Only organization admins can change these settings: navigate to **Settings** > **Access management**, select the **Access Tokens** tab, and choose **Change what these tokens can do**.

To set a token's permissions more precisely, assign it a [role](/docs/administration/concepts/rbac/roles/) instead.

## Access token expiry policy

Organization administrators can enforce a maximum expiry on the access tokens used against their organization. When a policy is set, personal, organization, and team tokens must have an expiration date, and their total lifetime (the time from creation to expiration) must be within the policy's cap, for requests against the organization to succeed.

### Setting a policy

To set an access token expiry policy:

1. Navigate to **Settings** > **Access Management** and select the **Other** tab.

    ![The Other tab of the Access Management settings page, with the access token expiry policy section at the bottom.](/images/docs/pulumi-cloud/access-tokens/expiry-policy-other-tab.png)

1. Under **Access token expiry policy**, enter the maximum expiry in days (between 1 and 3650, or up to 10 years).
1. Optionally, select **Preview affected tokens**. The preview lists the organization and team tokens that would fail to authenticate under the proposed cap, by name and creator (the first five, plus a count of any others):

    ![The access token expiry policy section showing a preview that lists one machine token that would fail to authenticate under a 14-day policy.](/images/docs/pulumi-cloud/access-tokens/expiry-policy-preview.png)

1. Select **Save access token expiry policy**.

To remove the policy, set the value to 0 (or clear the field) and save. Policy changes are recorded in the organization's [audit logs](/docs/administration/concepts/audit-logs/). While a policy is active, the **Access Tokens** tab shows a banner with the current cap and an **Edit policy** shortcut to this setting.

### How compliance is evaluated

A token complies with the policy if it has an expiration date and its total lifetime (the time between its creation and its expiration) is within the policy maximum. Compliance is evaluated on every request, not just when the token is created:

* A token that never expires violates any policy.
* A token created with a lifetime longer than the cap never becomes compliant, even as its expiration approaches. For example, under a 30-day policy, a token created with a one-year expiry is rejected even when it has only 20 days left; it must be recreated with a compliant expiry.

### What the policy affects

* **Organization and team tokens** must be created with a compliant expiry once a policy is in place. The token creation dialog caps the expiry picker at the policy maximum, and the API rejects creation requests that exceed it or omit an expiry. Existing tokens that don't meet the policy stop authenticating against the organization and must be recreated with a compliant expiry.

  ![The New Access Token dialog with the expiration picker set to "14 Days (org policy max)" and helper text noting the 14-day policy maximum.](/images/docs/pulumi-cloud/access-tokens/new-token-dialog-capped.png)

* **Personal tokens** are user-scoped and span all of a user's organizations, so they can't be blocked at creation. Instead, requests made with a non-compliant personal token against an organization that enforces a policy are rejected, and the member must create a new token with a compliant expiry to regain access to that organization. When a member creates a personal token, the dialog warns them if the chosen expiry doesn't meet the policy of an organization they belong to, and the member's **Personal access tokens** page summarizes the strictest policies across their organizations.

  ![The new personal access token dialog warning that the chosen 30-day expiration exceeds an organization's 14-day token expiry policy.](/images/docs/pulumi-cloud/access-tokens/personal-token-dialog-policy-warning.png)

  ![The personal access tokens page showing a banner that one organization enforces a maximum access token expiry of 14 days.](/images/docs/pulumi-cloud/access-tokens/personal-tokens-policy-warning.png)

* **Web console sessions are unaffected**, as are short-lived tokens issued through [OIDC token exchange](/docs/administration/concepts/oidc-issuers/) and internally issued credentials such as [customer-managed runner](/docs/administration/concepts/customer-managed-runners/) pool tokens.

Requests rejected by the policy receive a `403 Forbidden` response whose message names the organization and its policy maximum, so it's clear why the request was refused and how to fix it: generate a new token whose expiry meets the policy. For example, a CLI operation using a non-compliant token fails with:

```
error: could not create stack: [403] The `acme-corp` organization enforces a max access token expiry of `14` days that your current token does not meet. Please generate a new token with a TTL meeting your org's threshold to perform this request.
```

## Legacy organization token types

Before roles could be assigned to organization tokens, each token was either standard or admin. Both kinds keep working: an admin token has the `Admin` role's permissions, except creating or deleting organization tokens, and a standard token is a token without a role, so it gets the [permissions for tokens without a role](#organization-wide-role-settings) and can't administer the organization.

Organizations on the restricted [permission mode](/docs/administration/concepts/rbac/permission-modes/) don't create tokens of either kind: every organization token gets a role, and admin access is the `Admin` role.

{{% notes type="warning" %}}
Admin organization tokens have elevated permissions; please use them with caution.
{{% /notes %}}

For new automation, assign a [role](/docs/administration/concepts/rbac/roles/), built-in or custom, that grants only the scopes your automation needs.

## OIDC issued tokens

The authorization policy that matches an exchange decides what an OIDC-issued organization token can do:

* A policy with a role issues a token with that role.
* A policy that authorizes admin access issues an admin token.
* A policy with neither issues a token without a role, which [can't administer the organization](#what-organization-tokens-can-do).

An exchange can also request the admin scope explicitly. Pulumi Cloud grants it only if the matching policy authorizes admin access. In organizations on the restricted [permission mode](/docs/administration/concepts/rbac/permission-modes/), every policy for organization tokens needs a role, and an exchange against a policy without one is refused.

For how OIDC token exchange works, see [OIDC issuers](/docs/administration/concepts/oidc-issuers/); to register and configure an issuer, see the [OIDC issuers guide](/docs/administration/guides/oidc-issuers/).

For example, to request the admin scope:

```json
{
  "provider": "github",
  "audience": "pulumi",
  "scope": "admin"
}
```
