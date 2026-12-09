---
title: "Pulumi statement on post-quantum cryptography guidance"
date: 2026-12-08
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
        Attackers can record encrypted traffic today and decrypt it once quantum computers can break the key exchange. On December 2, the NSA issued guidance to move to post-quantum cryptography.

        Here's where Pulumi stands, product by product.
    linkedin: |
        On December 2, the NSA issued guidance urging the industry to speed up its adoption of post-quantum cryptography.

        The threat it addresses is "harvest now, decrypt later": an attacker records encrypted traffic today and waits for a quantum computer that can break the key exchange protecting it.

        We started rolling out post-quantum key exchange across Pulumi services in 2025. If you're on a recent Pulumi CLI or a modern browser, your connections to Pulumi already use it. Not every part of the stack is there yet, though, and some of the gaps sit in your own cloud configuration rather than ours.

        Craig Symonds walks through where Pulumi Cloud, IaC, ESC, and self-hosted Pulumi Cloud stand today, and how to find the gaps in your own infrastructure.
    bluesky: |
        Pulumi CLI versions newer than v3.202.0 already connect to Pulumi using post-quantum key exchange. Code signing and some cloud provider settings are a different story.

        We broke down where each part of Pulumi stands after the NSA's December 2 guidance.
---

On December 2, 2026, the NSA [issued guidance](https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4662430/nsa-advises-immediate-transition-to-post-quantum-cryptography-to-protect-nation/) to accelerate industry-wide adoption of post-quantum cryptography (PQC) in response to recent advances in AI and cryptographic capabilities. Here's how Pulumi supports PQC across our platform today, and how you can evaluate your broader security posture.

<!--more-->

- **The primary threat:** Attackers with a future quantum computer could record encrypted traffic today and later break the [key encapsulation mechanism](https://en.wikipedia.org/wiki/Key_encapsulation_mechanism) (KEM) used for key exchange, recovering the session key and decrypting that traffic ("[harvest now, decrypt later](https://en.wikipedia.org/wiki/Harvest_now,_decrypt_later)," or HNDL).
- **The NSA's guidance:** Prefer PQC algorithms for key exchange. Where that isn't yet possible, use the strongest classical keys available.

We encourage teams to follow this guidance to keep their services secure.

## Pulumi PQC support

We rolled out post-quantum KEM support for Pulumi services in 2025, and our systems are configured to support and prefer post-quantum cipher suites wherever they aren't already the default.

- **Connections in transit:** Anyone using a Pulumi CLI version newer than [v3.202.0](https://github.com/pulumi/pulumi/releases/tag/v3.202.0) (released October 10, 2025) or a modern browser connects to Pulumi over the internet using PQC. Our providers and services also prefer PQC for outbound connections to all supporting clouds and services.
- **Stored data and symmetric encryption:** [Stack secrets](/docs/iac/concepts/secrets/), [Pulumi ESC](/docs/esc/) secrets, S3 buckets, and database backups all use symmetric AES-256 encryption.[^1] Because symmetric cryptography — used both for data at rest and for encrypting traffic once a shared key is established — is significantly more resistant to known quantum algorithms, it isn't subject to the new NSA guidance.
- **Digital signatures:** Industry standards for code, image, and asset signing are still evolving, and we'll adopt PQC signing best practices as they become available. In the interim, we follow the NSA's guidance to use stronger classical keys: RSA keys greater than 3072 bits, or ECC P-384 and P-521 curves only.

## Product and platform breakdown

### Pulumi Cloud

- **Edge and outbound traffic:** Connections from engineers to Pulumi Cloud, as well as outbound connections from Pulumi Cloud to other services, use post-quantum key exchange today.
- **Internal AWS hardening:** We've updated our internal AWS services to use the strongest supported cipher suites, and we're running AI-assisted audits as part of an ongoing post-quantum readiness project to identify any remaining service-to-service gaps.
- **OIDC and SAML:** Our [OIDC](/docs/esc/guides/configuring-oidc/) token signatures use RSA-4096 (exceeding the NSA's 3072-bit minimum), and we've updated [SAML](/docs/administration/guides/saml/) to match.
- **TLS certificates:** Our `pulumi.com` TLS certificate currently uses RSA-2048 signatures and will update automatically when its signing Amazon certificate is upgraded. Remaining AWS dependencies will become compliant as AWS rolls out post-quantum support for them.

### Pulumi IaC

- **CLI and providers:** Upgrades to [Go 1.24](https://go.dev/doc/go1.24) across 2025 cover both the Pulumi CLI and our providers. Because cloud vendors may update their APIs to support newer cipher suites before the underlying SDKs expose them, we'll update [LTS providers](/docs/support/provider-support-policy/) on our regular cadence and ship proactive courtesy updates for other providers over the coming months.
- **Secrets and logs:** Stack secrets and encrypted, shareable logs use AES-256-GCM, which is unaffected by quantum key-exchange threats. Teams using [Azure Key Vault as a secrets provider](/docs/iac/concepts/secrets/#azure-key-vault) should verify whether their service tier relies on RSA keys.
- **Code signing:** CLI releases are signed with [Sigstore](https://www.sigstore.dev/), and Windows binaries are also signed with [Microsoft Azure Artifact Signing](https://learn.microsoft.com/en-us/azure/artifact-signing/overview). Both rely on classical signatures with short-lived keys and don't yet offer PQC options. (Sigstore has PQC support in development, and Microsoft's timeline falls under its 2029–2033 roadmap.)

### Pulumi ESC

- **Encryption:** Pulumi ESC uses AES-256-GCM for secrets and for the wrapping key stored in AWS KMS, neither of which is considered vulnerable to current or near-term quantum attacks.
- **External providers:** As with Pulumi IaC, teams may be exposed if they configure an [external provider](/docs/esc/providers/secrets/) backed by classical RSA, such as lower tiers of Azure Key Vault.

### Self-hosted Pulumi Cloud

- **Upgrade availability:** Organizations running versions of [self-hosted Pulumi Cloud](/docs/administration/self-hosting/) released before February 2025 don't have PQC cipher support and should [upgrade](/docs/administration/self-hosting/operations/upgrades/) promptly.
- **Reference architectures:** We've updated our self-hosted reference architectures with current [recommended cipher settings](/docs/administration/self-hosting/operations/security-hardening/#encryption-in-transit), and we're proactively reaching out to self-hosted teams that haven't yet upgraded.

### Pulumi Policies

We've published dedicated [Post-Quantum Cryptography Readiness policy packs](/docs/discovery-governance/guides/pre-built-policy-packs/) for [AWS](/docs/reference/pre-built-policy-packs/post-quantum/aws/), [Azure](/docs/reference/pre-built-policy-packs/post-quantum/azure/), [Google Cloud](/docs/reference/pre-built-policy-packs/post-quantum/google-cloud/), [Oracle Cloud](/docs/reference/pre-built-policy-packs/post-quantum/oci/), [Cloudflare](/docs/reference/pre-built-policy-packs/post-quantum/cloudflare/), and [Kubernetes](/docs/reference/pre-built-policy-packs/post-quantum/kubernetes/) to help you identify where your infrastructure isn't using the PQC settings your cloud provider already supports.

- **What they check:**
    - Load balancers, CDNs, API gateways, and managed services use post-quantum key exchange. (On AWS, this is [opt-in](https://aws.amazon.com/security/post-quantum-cryptography/) for most services.)
    - Certificates and keys meet the NSA's interim minimums: RSA-3072 or larger, or ECC P-384 or P-521.
- **Availability:** These policy packs are available now in the Essentials, Pro, and Enterprise editions of Pulumi Cloud, complete with documentation. We're also adding these rules to our NIST, CMMC, PCI DSS, and other compliance policy packs.

## Infrastructure posture reports

Organizations on the Pro and Enterprise editions receive a monthly [infrastructure posture report](/docs/discovery-governance/operations/posture-report/), and organizations on the Essentials edition receive a quarterly one. Both now include PQC exposure checks, so you can track and remediate gaps across your environments.

[^1]: Some third-party secrets providers rely on lower-grade classical encryption on specific tiers. Administrators should review their provider's tier and key configuration when integrating external secret stores.
