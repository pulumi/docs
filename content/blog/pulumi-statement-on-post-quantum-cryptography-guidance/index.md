---
title: "Pulumi statement on post-quantum cryptography guidance"
date: 2026-12-10
draft: false
meta_desc: "How Pulumi supports post-quantum cryptography across Pulumi Cloud, IaC, ESC, and self-hosted Pulumi Cloud, following the NSA's December 2026 guidance."
feature_image: feature.png
authors:
    - craig-symonds
tags:
    - security
    - compliance
    - pulumi-cloud
# Required: exactly one category (a scalar) from the closed set in
# data/blog_categories.yaml. Use "general" for posts that don't clearly fit a
# specific kind. Validated by `make lint`.
category: product
schema_type: auto

# Social media copy — auto-posted to X, LinkedIn, and Bluesky when merged to master.
# Character limits: X ~280, Bluesky 300, LinkedIn 3000. Leave blank to skip a platform.
social:
    twitter: |
        The NSA's December 2 advisory says to move to post-quantum cryptography now. Connections to Pulumi Cloud have used post-quantum key exchange since 2025.

        The bigger exposure is usually in your own cloud accounts. Here's how to find it.
    linkedin: |
        On December 2, the NSA advised the owners, operators, and vendors of national security systems to move to post-quantum cryptography immediately. The advisory is written for national security systems, but it's sound direction for any organization.

        The concern is "harvest now, decrypt later": an attacker records encrypted traffic today and decrypts it once a quantum computer can break the key exchange that protected it.

        Connections to Pulumi Cloud have used post-quantum key exchange since 2025, and most customers need to do little. Signatures are a different story, and so are the many load balancers, CDNs, and API gateways that support post-quantum key exchange but don't have it turned on.

        Craig Symonds lays out what Pulumi has done, what's still waiting on industry standards, and what to check in your own setup.
    bluesky: |
        Connections to Pulumi Cloud have used post-quantum key exchange since 2025. Many load balancers, CDNs, and API gateways support it too, but don't have it turned on.

        After the NSA's December 2 advisory, we wrote up what's covered, what's waiting on standards, and what to check.
---

On December 2, 2026, the NSA advised owners, operators, and vendors of national security systems to [immediately accelerate their move to post-quantum cryptography](https://media.defense.gov/2026/Dec/01/2004039413/-1/-1/0/CSA_Immediate_Actions_Push_Toward_PQC.PDF) (PQC), in response to recent advances in AI and cryptographic capabilities. The guidance relates to a type of attack known as "[harvest now, decrypt later](https://en.wikipedia.org/wiki/Harvest_now,_decrypt_later)", in which an attacker records encrypted traffic to decrypt it at some point in the future, when a quantum computer is able to break the key exchange that originally protected it.

<!--more-->

In the notice, the NSA advises:

- Using post-quantum key exchange wherever possible
- Where that isn't possible, using RSA keys of 3072 bits or larger, or the P-384 and P-521 elliptic curves
- Continuing to use AES-256 for symmetric encryption

Connections to Pulumi Cloud have used post-quantum key exchange since 2025, and the secrets and data you store with Pulumi are encrypted with AES-256. Read on to learn more about how we've implemented PQC across the Pulumi platform, along with what we're doing to help customers evaluate their broader security posture.

## Connections to Pulumi Cloud are already post-quantum

We enabled post-quantum key exchange across Pulumi services in 2025, and have configured our systems to prefer it where it's available.

If you use a modern browser, or a Pulumi CLI newer than [v3.202.0](https://github.com/pulumi/pulumi/releases/tag/v3.202.0) (released October 10, 2025), your connection to Pulumi Cloud already uses post-quantum key exchange.

Pulumi Cloud, the Pulumi CLI, and our providers also prefer post-quantum key exchange when connecting to cloud and service providers that support it.

## Data stored in Pulumi Cloud is protected by AES-256

[Stack secrets](/docs/iac/concepts/secrets/), [Pulumi ESC](/docs/esc/) secrets, and Pulumi Cloud's own S3 object storage and database backups all use symmetric AES-256 encryption. The key that wraps ESC secrets, stored in AWS KMS, uses AES-256 as well. Since AES-256 is already considered quantum-resistant, none of this needs to change in response to the NSA's guidance.

If you're using an [external secrets provider](/docs/esc/providers/secrets/) with Pulumi IaC or ESC, such as Azure Key Vault, your protection depends on the key you configured there. If it's an RSA key, make sure the key is at least 3072 bits.

## Post-quantum signatures are waiting on industry standards

Signatures aren't at risk in the same way, because a forged signature is only useful while the key it claims to come from is trusted. Once that key is rotated or expires, it's no longer trusted, so forging signatures with it gets an attacker nothing.

Post-quantum signature algorithms are standardized, but the rules for using them in TLS certificates aren't final yet, and the cloud identity systems and signing services we rely on don't accept them yet either. Until they do, we follow the NSA's interim direction and use stronger classical keys:

- [OIDC](/docs/esc/guides/configuring-oidc/) tokens issued by Pulumi are signed with RSA-4096.
- Our [SAML](/docs/administration/guides/saml/) signing key has been updated to RSA-4096 as well.
- Pulumi CLI releases are signed with [Sigstore](https://www.sigstore.dev/), and Windows binaries are also signed with [Microsoft Azure Artifact Signing](https://learn.microsoft.com/en-us/azure/artifact-signing/overview). Both use classical signatures with short-lived keys. Neither offers a post-quantum option yet, and we'll adopt one when it's available.

Our `pulumi.com` TLS certificate is issued by Amazon Web Services and carries AWS's RSA-2048 signature, which is below the NSA's 3072-bit minimum. It will update automatically when AWS upgrades its signing certificate.

Our internal AWS services use the strongest cipher suites available, and we're auditing service-to-service connections for gaps. Remaining AWS dependencies will switch to post-quantum key exchange as AWS adds support.

## What you need to do

Most Pulumi customers need to do very little:

- Upgrade the Pulumi CLI if you're on v3.202.0 or older, including in CI images and build agents.
- Review the key type and size of any external secrets provider you're using with Pulumi IaC or Pulumi ESC, and ensure any RSA keys are at least 3072 bits.
- If you run [self-hosted Pulumi Cloud](/docs/administration/self-hosting/), [upgrade](/docs/administration/self-hosting/operations/upgrades/) to a version released after February 2025. Earlier versions don't support post-quantum key exchange.

We've updated our self-hosted reference architectures with the current recommended cipher settings, and we're contacting self-hosted customers who haven't yet upgraded.

## Checking your infrastructure with post-quantum policy packs

For most organizations, the larger exposure is in their own cloud accounts. Many load balancers, CDNs, API gateways, and managed services support post-quantum key exchange but don't have it turned on. On AWS it's [opt-in](https://aws.amazon.com/security/post-quantum-cryptography/) for most services.

We published the Post-Quantum Cryptography Readiness policy packs to find those gaps. They cover [AWS](/docs/reference/pre-built-policy-packs/post-quantum/aws/), [Azure](/docs/reference/pre-built-policy-packs/post-quantum/azure/), [Google Cloud](/docs/reference/pre-built-policy-packs/post-quantum/google-cloud/), [Oracle Cloud](/docs/reference/pre-built-policy-packs/post-quantum/oci/), [Cloudflare](/docs/reference/pre-built-policy-packs/post-quantum/cloudflare/), and [Kubernetes](/docs/reference/pre-built-policy-packs/post-quantum/kubernetes/), and they check two things:

- Load balancers, CDNs, API gateways, and managed services use post-quantum key exchange.
- Certificates and keys meet the NSA's interim minimums of RSA-3072 or larger, or the P-384 and P-521 elliptic curves.

The packs are available now in the Essentials, Pro, and Enterprise editions of Pulumi Cloud, with [setup documentation](/docs/discovery-governance/guides/pre-built-policy-packs/). We're adding the same rules to our NIST, CMMC, PCI DSS, and other compliance packs. We also run the packs against Pulumi Cloud's own infrastructure.

[Infrastructure posture reports](/docs/discovery-governance/operations/posture-report/) now include post-quantum exposure checks. Organizations on the Pro and Enterprise editions receive them monthly, and organizations on the Essentials edition receive them quarterly.

## What's next

Cloud providers may add post-quantum cipher suites to their APIs before the underlying SDKs support them, so our providers need updates to use them. We'll update [LTS providers](/docs/support/provider-support-policy/) on our regular cadence and ship updates for other providers over the coming months.

We'll adopt post-quantum signatures and certificates as the standards are finalized and as our cloud and signing providers support them.

We'll update this statement as that work ships.
