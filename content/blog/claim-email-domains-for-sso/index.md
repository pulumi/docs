---
title: "Claim your email domains for SSO in Pulumi Cloud"
date: 2026-12-31
draft: false
meta_desc: "Claim your company's email domains in Pulumi Cloud to send employees to your SAML SSO from the sign-in page and require it for new accounts."
feature_image: feature.png
authors:
    - devon-grove
tags:
    - pulumi-cloud
    - security
    - features
category: product
schema_type: auto
resource_links:
    - type: documentation
      url: /docs/administration/guides/saml/domain-claiming/

social:
    twitter:
    linkedin:
    bluesky:
---

If your organization uses [SAML single sign-on (SSO)](/docs/administration/guides/saml/), you can now claim your company's email domains in Pulumi Cloud. After you claim a domain, the Pulumi Cloud sign-in page points people who enter an address on it to your identity provider, and Pulumi Cloud refuses new accounts on that domain that use a password or a social sign-in.

<!--more-->

## What your people see

Without a claim, the sign-in page treats `jane@acme-corp.com` like any other address. Jane can create a password account or sign up with GitHub, and your identity provider never sees either account. To reach your organization through single sign-on, she has to know your organization's name.

With a verified claim, the sign-in page recognizes your domain. When Jane enters her work email, she sees **Sign in with single sign-on** and a button that takes her to your organization's identity provider.

## Pulumi Cloud refuses password and social sign-ups on your domain

Pulumi Cloud refuses password and social sign-ups with an address on a claimed domain. It also refuses to move an existing account's email onto the domain unless the account has connected your SAML identity. People new to Pulumi Cloud sign up through your identity provider instead, and those accounts are [organization-managed](/docs/administration/concepts/org-managed-users/).

People who already have a Pulumi account keep it. The sign-in page lets them sign in the way they always have, and Pulumi Cloud then prompts them to connect your SAML identity.

## Claim a domain

You need SAML SSO configured for your organization and access to your domain's DNS.

1. In Pulumi Cloud, navigate to **Settings** > **Access management** > **SAML & SCIM**.
1. Under **Email domains**, add the domain.
1. Publish the TXT record that Pulumi Cloud shows at `_pulumi-challenge.<your-domain>`.
1. Select **Verify**.

The claim takes effect as soon as it's verified. Each verified claim has a **Require SSO on this domain** switch, so you can pause a claim without releasing it.

For the full walkthrough, including what users see and how to troubleshoot DNS, read [Claim email domains](/docs/administration/guides/saml/domain-claiming/).
