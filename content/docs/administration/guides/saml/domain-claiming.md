---
title_tag: Claim Email Domains | SAML SSO
meta_desc: Claim your company's email domains in Pulumi Cloud to send people to your SAML single sign-on and require it for new accounts.
title: Email domains
h1: Claim email domains
menu:
  administration:
    name: Email domains
    parent: administration-guides-saml
    weight: 65
    identifier: pulumi-cloud-access-management-saml-domain-claiming
pulumi_cloud_feature: saml-sso
---

Claim your company's email domains to connect them to your organization's [SAML single sign-on (SSO)](/docs/administration/guides/saml/). After you prove that you control a domain, the [Pulumi Cloud sign-in page](https://app.pulumi.com/signin) points anyone who enters an email address on that domain to your identity provider, and Pulumi Cloud refuses new accounts on that domain that use a password or a social sign-in.

## How a claim works

A claim covers one email domain, such as `acme-corp.com`. You prove that your organization controls the domain by publishing a DNS TXT record that Pulumi Cloud gives you. Once the claim is verified and **Require SSO on this domain** is on, Pulumi Cloud does the following for email addresses on that domain:

- The sign-in page sends people to your single sign-on instead of asking for a password.
- Pulumi Cloud refuses new accounts on the domain that use a password or a social identity provider such as GitHub or GitLab. People new to Pulumi Cloud sign up by signing in through your single sign-on.
- Existing users can't change their account email to an address on the domain unless their email is already on that domain or they have connected your organization's SAML identity.

Accounts created through your single sign-on are [organization-managed](/docs/administration/concepts/org-managed-users/).

A claim matches the email domain exactly. A claim on `acme-corp.com` doesn't cover `eu.acme-corp.com`; claim each subdomain your people use as its own domain.

Accounts that already exist keep their sign-in methods. A claim doesn't remove a password or a social sign-in from an account created before the claim. Those users can [connect your SAML identity](/docs/administration/guides/saml/#connect-saml-sso-to-an-existing-account) to their account, and the sign-in page prompts them to.

## Prerequisites

- Your organization has [SAML SSO configured](/docs/administration/guides/saml/sso/). The **Email domains** section appears only after SAML is set up, because a claim has nowhere else to send people.
- You're an organization admin, or your role includes the [`saml:update`](/docs/administration/reference/rbac-scopes/org-settings/#saml) scope.
- You can add TXT records to the DNS zone for each domain you want to claim.

## Add a domain

1. In [Pulumi Cloud](https://app.pulumi.com), select your organization and navigate to **Settings** > **Access management**.
1. Select the **SAML & SCIM** tab.
1. In the **Email domains** section, enter the domain, such as `acme-corp.com`, without `@` or `https://`.
1. Select **Add domain**.

The domain appears in the list as **Pending verification**, along with the TXT record to publish.

## Publish the DNS TXT record

Add a TXT record to your domain's DNS with these settings:

| Setting | Value |
|---|---|
| Name (host) | `_pulumi-challenge.<your-domain>`, for example `_pulumi-challenge.acme-corp.com` |
| Type | `TXT` |
| Value | `pulumi-domain-verification=<token>`, copied from Pulumi Cloud |

Use the copy button next to the record in Pulumi Cloud to copy the exact value. Each claim has its own token.

Many DNS providers add your domain to the name for you. If yours does, enter only `_pulumi-challenge` as the name.

Leave the record in place after the claim is verified.

## Verify the domain

After you publish the record, select **Verify** next to the domain. Pulumi Cloud looks up the TXT record in public DNS. When it finds the expected value, the domain shows **Verified**.

If Pulumi Cloud can't find the record, it shows the record name and value it expected. Check the record and try again after DNS has had time to propagate. See [Troubleshooting](#troubleshooting).

## Require SSO on this domain

A verified domain has a **Require SSO on this domain** switch, which is on as soon as the domain is verified. The switch controls everything a claim does:

- **On**: the sign-in page sends people on the domain to your single sign-on, and Pulumi Cloud applies the sign-up and email-change rules in [How a claim works](#how-a-claim-works).
- **Off**: your claim stays verified but has no effect. If no other organization's verified claim on the domain has the switch on, people on it sign in and sign up as they would without a claim.

Turn the switch off to pause a claim without releasing it. Turning it back on doesn't need a new verification.

## What people see when they sign in

When someone enters an email address on a claimed domain at the sign-in page, Pulumi Cloud shows **Sign in with single sign-on** with a **Continue to** button for your organization. The button starts sign-in with your identity provider.

What else they can do depends on whether they already have a Pulumi account:

- **No existing account**: single sign-on is the only way forward. Signing in through your identity provider creates the account.
- **Existing account that hasn't connected your SAML identity**: the page also shows **Continue another way**. Select it and sign in with the method the account already uses. Selecting **Continue to** first can end in an "Email already in use" error. After a sign-in from the sign-in page, Pulumi Cloud opens account settings and offers to [connect your SAML identity](/docs/administration/guides/saml/#connect-saml-sso-to-an-existing-account). If the offer doesn't appear, for example after a `pulumi login`, connect from **Account settings** at any time.
- **Existing account that has connected your SAML identity**: **Continue to** signs them in. The page also shows **Continue another way**, as it does for every existing account.

Someone who tries to create a new account on a claimed domain with a password or a social identity provider sees a message that accounts on this email domain are created through single sign-on. The message for a refused password sign-up also names the organization to sign in through.

### More than one organization claims a domain

More than one Pulumi organization can claim and verify the same domain, for example when several teams at one company each run their own organization. Each organization publishes its own TXT record at `_pulumi-challenge.<your-domain>`; DNS allows several TXT records at the same name.

When more than one organization routes the same domain, the sign-in page shows **Choose your organization** with a button for each one.

The sign-up and email-change rules apply while any organization's verified claim on the domain has **Require SSO on this domain** on. Turning your switch off or releasing your claim lifts them only if no other organization's verified claim on the domain has the switch on.

## Release a claim

To release a claim, select the delete icon (**Remove this domain claim**) next to the domain, then select **Remove** in the confirmation dialog. Releasing a verified claim means:

- The sign-in page no longer sends people on the domain to your single sign-on.
- Unless another organization's verified claim on the domain has the switch on, people can create accounts on it with a password or a social sign-in.

Releasing a claim doesn't change existing accounts. Accounts that your single sign-on created stay organization-managed. You can remove the TXT record from DNS after you release the claim. To claim the domain again later, add it again and publish the new record that Pulumi Cloud shows.

If your organization stops using SAML SSO, its claims stop taking effect.

## Troubleshooting

### Verification can't find the TXT record

New and changed DNS records can take anywhere from a few minutes to several hours to reach every DNS resolver, depending on your provider and the record's time to live (TTL). If verification fails right after you publish the record, wait and select **Verify** again.

To check what public DNS returns for the record, run:

```bash
dig +short TXT _pulumi-challenge.acme-corp.com
```

Replace `acme-corp.com` with your domain. The output should include `"pulumi-domain-verification=<token>"` with the token Pulumi Cloud shows. If it doesn't, check the following:

- **The name has your domain twice.** If the record shows up at a name like `_pulumi-challenge.acme-corp.com.acme-corp.com`, your DNS provider appended the domain to the name you entered. Change the name to `_pulumi-challenge`.
- **The value is incomplete.** The value must include the `pulumi-domain-verification=` prefix and the full token.
- **The record is in the wrong zone.** If the domain's DNS is hosted somewhere other than where you added the record, add it where the domain's name servers point.

### DNS lookup failed

If Pulumi Cloud reports that the DNS lookup failed, it couldn't reach DNS to check the record. This is different from not finding the record. Try again in a few minutes.
