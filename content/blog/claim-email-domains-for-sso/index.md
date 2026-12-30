---
title: "Claim your email domains for SSO in Pulumi Cloud"
date: 2026-12-29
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

If your organization uses SAML single sign-on (SSO), you can now claim your company's email domains in Pulumi Cloud. After you claim a domain, people who enter an address on it at the Pulumi Cloud sign-in page go to your identity provider, and Pulumi Cloud creates new accounts on that domain only through it.

<!--more-->

## What your people see

Without a claim, the sign-in page treats `jane@acme-corp.com` like any other address. Jane can create a password account or sign up with her personal GitHub account, and your identity provider never sees either one. To reach your organization through single sign-on, she has to know your organization's name.

With a verified claim, the sign-in page recognizes your domain. When Jane enters her work email, she sees **Sign in with single sign-on** and a button that takes her to your organization's identity provider.

## New accounts come through your identity provider

Pulumi Cloud refuses password and social sign-ups with an address on a claimed domain. It also refuses to change an existing account's email to an address on the domain unless that account has connected your SAML identity. Every new account on the domain comes through your identity provider and is [organization-managed](/docs/administration/concepts/org-managed-users/), so you control who has access from your directory.

People who already have a Pulumi account keep it. The sign-in page lets them sign in the way they always have, and Pulumi Cloud then prompts them to connect your SAML identity.

## Claim a domain

You need SAML SSO configured for your organization and access to your domain's DNS.

1. In Pulumi Cloud, go to **Settings** > **Access Management** > **SAML & SCIM**.
1. Under **Email domains**, add the domain.
1. Publish the TXT record that Pulumi Cloud shows at `_pulumi-challenge.<your-domain>`.
1. Select **Verify**.

The claim takes effect as soon as it's verified. Each verified claim has a **Require SSO on this domain** switch, so you can pause a claim without releasing it.

For the full walkthrough, including what users see and how to troubleshoot DNS, read [Claim email domains](/docs/administration/guides/saml/domain-claiming/).
