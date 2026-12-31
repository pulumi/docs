---
title_tag: SAML Single Sign-On (SSO) Guides
meta_desc:
  This page provides an overview of how to configure any SAML 2.0 identity provider
  with Pulumi Cloud.
title: SAML SSO
h1: Pulumi Cloud SAML SSO
menu:
  administration:
    parent: administration-guides
    weight: 1
    identifier: administration-guides-saml
aliases:
- /docs/reference/service/saml-overview/
- /docs/console/accounts/saml/
- /docs/guides/saml/
- /docs/pulumi-cloud/access-management/saml/
- /docs/administration/access-identity/saml/
pulumi_cloud_feature: saml-sso
---

[Pulumi Cloud](https://app.pulumi.com/signin) can be configured to work with any SAML 2.0 identity provider. SAML is one of the [identity providers](/docs/administration/concepts/identity-providers/) that can back a Pulumi organization's membership; these guides cover configuring it once you have selected it.

{{% notes type="info" %}}
Running self-hosted Pulumi Cloud? You'll first need to [configure your self-hosted infrastructure for SAML SSO](/docs/administration/self-hosting/saml-sso/) (API service keys and environment variables), then return here to complete IdP configuration.
{{% /notes %}}

## Single Sign-On (SSO)

If you're a member of a SAML-based Pulumi organization, you can sign in to [your account](/docs/administration/concepts/accounts/) via Single Sign-On. To learn about the important aspects of configuring SSO for your IdP, refer to the [SSO page](sso/).

{{% notes type="info" %}}
{{< sso-scim-limits-info >}}
{{% /notes %}}

Signing in through SSO without an existing Pulumi account creates one, and the organization manages that account: it can't join unrelated organizations, connect other identity providers, or create organizations of its own. An account that already existed and later connects a SAML identity keeps those abilities. See [Organization-managed users](/docs/administration/concepts/org-managed-users/).

## Claim your email domains

Claim your company's email domains so the sign-in page sends people on those domains to your SAML SSO, and so new accounts on them can't use a password or social sign-in. See [Claim email domains](/docs/administration/guides/saml/domain-claiming/).

## Connect SAML SSO to an existing account

If you already have a Pulumi account and need to access a SAML-based organization, connect that organization's SAML SSO identity to your existing account rather than signing in to the organization directly. Signing in directly can produce an "Email already in use" error when your email already belongs to an account, and that screen cannot resolve the conflict on its own.

To connect a SAML SSO identity to your existing account:

1. Sign in to [Pulumi Cloud](https://app.pulumi.com/signin) with your existing account.
1. Navigate to **Account Settings > Connect SAML SSO**.
1. Enter the name of the organization you want to access, then complete the single sign-on prompt with your identity provider.

After your identity provider confirms your identity, Pulumi adds the organization's SAML identity to your existing account and grants you access to the organization.

If the connection fails, confirm with your organization administrator that your identity provider assigns you to the Pulumi application for that organization and that the SAML `NameID` it sends is stable. An unstable `NameID` can create duplicate identities and repeat the conflict.

## Before you configure SAML

{{% notes type="info" %}}
{{< saml-conversion-prereq >}}
{{% /notes %}}

Switching an organization to SAML is reversible, but not cleanly. Selecting a different identity provider later discards the organization's SAML identities, its SAML member roster, and its SCIM access token. See [Removing a third-party identity provider](/docs/administration/concepts/identity-providers/#removing-a-third-party-identity-provider).

## Integration Guides

If you're looking to integrate Pulumi with your SAML 2.0 identity provider, refer to one of our example guides:

- [Microsoft Entra ID (formerly Azure Active Directory)](entra/)
- [Google Workspace (formerly G Suite)](gsuite/)
- [JumpCloud](jumpcloud/)
- [Okta](okta/)
- [Auth0](auth0/)
- [OneLogin](onelogin/)
