---
title_tag: Changelog | Self-Hosting Pulumi
meta_desc: Changes related to the self-hosted version of Pulumi Cloud.
title: Changelog
h1: Pulumi Cloud self-hosted changelog
menu:
  administration:
        name: Changelog
        parent: administration-self-hosting
        weight: 7
        identifier: administration-security-compliance-self-hosted-changelog
aliases:
  - /docs/pulumi-cloud/self-hosted/changelog/
  - /docs/administration/self-hosting/pulumi-cloud/changelog/
  - /docs/pulumi-cloud/admin/self-hosted/changelog/
pulumi_cloud_feature: self-hosting
---

{{< self-hosting-trial-note />}}

## 2027

### January

* SSRF (server-side request forgery) protection now covers every request to a GitHub Enterprise Server: installing the GitHub App, signing in, API calls, and downloading organization templates. See [SSRF protection](/docs/administration/self-hosting/components/api/#ssrf-protection).

{{< notes type="warning" >}}
Breaking Change: The API service now refuses every request to a GitHub Enterprise Server that resolves to a loopback, private, link-local, or other reserved address. Until now, only refreshing a member's token and fetching changed files for deployments were refused. If your GitHub Enterprise Server is on your private network, add `VCS` to `PULUMI_DISABLE_SSRF_PROTECTION` before you upgrade. Without it, the GitHub App installation, sign-in with GitHub Enterprise Server, and deployments from its repositories fail.
{{< /notes >}}

## 2026

### December

* Added [service principals](/docs/administration/concepts/rbac/service-principals/), [permission grants on individual stacks, environments, and cloud accounts](/docs/administration/concepts/rbac/entities/#entity-access), the restricted [permission mode](/docs/administration/concepts/rbac/permission-modes/), and [Run as](/docs/deployments/concepts/settings/pulumi-cloud-role/) for deployments.
* On the first start after upgrading, every organization moves from the `Member` role to a [default role](/docs/administration/concepts/rbac/default-roles/) with the same permissions. Members keep their assigned roles, team access, and tokens. See [Moving from the Member role](/docs/administration/concepts/rbac/default-roles/#moving-from-member).
* New organizations start in the restricted permission mode, on `Builder`, and can't switch to permissive. Their deployments run only as a service principal or team selected under [Run as](/docs/deployments/concepts/settings/pulumi-cloud-role/). Existing organizations stay permissive, and admins can [switch them to restricted](/docs/administration/concepts/rbac/permission-modes/#switching-the-permission-mode).
* SSRF (server-side request forgery) protection now also covers webhook delivery, and registering an OIDC issuer and fetching its signing keys. See [SSRF protection](/docs/administration/self-hosting/components/api/#ssrf-protection).

{{< notes type="warning" >}}
Breaking Change: If you manage members with the Pulumi Service provider, upgrade it to [version 1.7.0](https://github.com/pulumi/pulumi-pulumiservice/releases/tag/v1.7.0) or later before you upgrade Pulumi Cloud. In versions 1.2 to 1.5, an `OrganizationMember` with `role: member` fails once its organization has moved off the `Member` role. See [Pulumi Service provider](/docs/administration/concepts/rbac/default-roles/#pulumi-service-provider).
{{< /notes >}}

{{< notes type="warning" >}}
Breaking Change: Webhook delivery now refuses destinations that resolve to a loopback, private, link-local, or other reserved address, and so do registering an OIDC issuer and fetching its signing keys. If your webhooks deliver to services on your private network, add `WEBHOOKS` to `PULUMI_DISABLE_SSRF_PROTECTION`. If an OIDC issuer you trust is on your private network, add `OIDC_ISSUER`. For example, `PULUMI_DISABLE_SSRF_PROTECTION=WEBHOOKS,OIDC_ISSUER`.
{{< /notes >}}

### October

* Added the [Context API](/docs/discovery-governance/concepts/context-api/) to self-hosted installations with a configured [OpenSearch cluster](/docs/administration/self-hosting/components/search/#context-api). It is enabled unless your license key explicitly disables it.
* Resource search now reindexes once on the first start after upgrading. This removes duplicate search results for stacks that haven't been updated since an earlier change to how resources are indexed.
* Security: The API service no longer trusts eight compromised eMudhra intermediate certificates. The release updates the bundled CA certificates and builds with Go 1.27.3. Upgrade to stop trusting certificates issued under them. For background, see [Cloudflare's summary of the eMudhra compromise](https://blog.cloudflare.com/emudhra-certificate-compromise/).

### September

* Upgraded OpenSearch to 3.7.0 across the self-hosted installers, matching the version Pulumi Cloud runs

{{< notes type="warning" >}}
Breaking Change: Installers that deploy an OpenSearch cluster now deploy 3.7.0. Redeploying takes that cluster across the OpenSearch 2.x to 3.x major boundary, so plan for it rather than picking it up on your next update. If instead you point the service at an OpenSearch cluster you manage yourself, nothing changes on this release: the service stays compatible with 2.x, so you can update the service and keep that cluster where it is. For upgrade steps, see the README for your [installer](/docs/administration/self-hosting/deployment-options/).
{{< /notes >}}

* Added per-feature control of SSRF (server-side request forgery) protection with the `PULUMI_DISABLE_SSRF_PROTECTION` environment variable, support for outbound proxies set with `HTTPS_PROXY` and `HTTP_PROXY` on requests under SSRF protection, and SSRF protection for refreshing members' GitHub Enterprise Server tokens for [individual user authentication](/docs/integrations/version-control/github-app/#individual-user-authentication-for-github-enterprise-server), under the `VCS` scope. See [SSRF protection](/docs/administration/self-hosting/components/api/#ssrf-protection).

{{< notes type="warning" >}}
Breaking Change: `PULUMI_DISABLE_ESC_SSRF_PROTECTION=true` now switches off SSRF protection for Pulumi ESC only. It is deprecated; set `PULUMI_DISABLE_SSRF_PROTECTION=ESC` instead. If you relied on it to let Pulumi Neo reach a custom model provider on your private network, add `AGENTS_BYOK` to the list, for example `PULUMI_DISABLE_SSRF_PROTECTION=ESC,AGENTS_BYOK`.

If individual user authentication is enabled and your GitHub Enterprise Server resolves to a private or loopback address, refreshing a member's token now fails, so operations that run as that member stop working once the token expires. Add `VCS` to `PULUMI_DISABLE_SSRF_PROTECTION` to let the API service reach the server.
{{< /notes >}}

### August

* Tightened encryption checks for Pulumi ESC environments: ciphertext that was copied from another environment is now blocked when the environment is opened

{{< notes type="info" >}}
If an environment fails to open because of this check, set the `PULUMI_DISABLE_CRYPTO_ACCESS_ENFORCEMENT=true` environment variable, create a new revision of the affected environment from its plaintext values, and then remove the environment variable again.
{{< /notes >}}

### April

* Added SSRF (server-side request forgery) protection to Pulumi ESC providers to prevent requests to private, loopback, and link-local IP addresses

{{< notes type="warning" >}}
Breaking Change: ESC providers now block requests to private, loopback, and link-local IP addresses by default. If you run dependent services (for example, local secret stores or webhooks) on the same host or private network as your self-hosted Pulumi Cloud, you may need to disable SSRF protection by setting the `PULUMI_DISABLE_ESC_SSRF_PROTECTION=true` environment variable. As of September 2026, set `PULUMI_DISABLE_SSRF_PROTECTION=ESC` instead.
{{< /notes >}}

## 2025

### November

* [Bring your own keys (BYOK) with Pulumi ESC](https://www.pulumi.com/blog/bring-your-own-keys-with-pulumi-esc/) and improved crypto operation capabilities

{{< notes type="warning" >}}
Breaking Change: Ensure your permissions are up to date if you are using AWS KMS or Azure Key Vault [encryption services](/docs/administration/self-hosting/components/api/#encryption-services).
{{< /notes >}}

### March

* [Enhanced GitLab integration support](https://www.pulumi.com/blog/gitlab-better-than-ever/)
* Updated pulumi-self-hosted-installers with latest improvements
* Security: Run containers with read-only filesystems
* Added support for de-privileged user for migrations

### February

* [Added AWS IAM credentials rotator functionality for Pulumi ESC](https://www.pulumi.com/blog/esc-rotated-secrets-launch/)
* Security improvements for webhook delivery and validation
* Fixed environment reference handling in stack operations

### January

* Fixed ESC YAML editor validation and preview issues
* Improved OAuth token refresh handling

## 2024

### December

* [Added environment imports discovery with "Imported By" tab](https://www.pulumi.com/blog/esc-imports-discoverability/)
* [Added AWS Systems Manager Parameter Store support for Pulumi ESC](https://www.pulumi.com/blog/pulumi-esc-aws-parameter-store-support/)
* Added HTTPS enforcement for GitHub app in self-hosted environments

### November

* Added support for self-hosted Discovery scans
* Fixed policy evaluator for more reliable policy enforcement
* Upgraded pulumi-self-hosted-installers

### October

* [Released redesigned Stacks page with improved performance](https://www.pulumi.com/blog/new-stacks-page-launch/)
* [Added enhanced Resources page with advanced search and filtering](https://www.pulumi.com/blog/insights-resources-v2/)
* Fixed deployment settings migration errors
* Upgraded AWS packages for infrastructure security
* Fixed OIDC and SAML authentication issues

### September

* [General Availability of Pulumi ESC with webhooks, projects, and environment tags](https://www.pulumi.com/blog/pulumi-esc-ga/)
* Added required scopes for Okta integration

### August

* [Added centralized Policy Violations page](https://www.pulumi.com/blog/centralized-policy-violations/)
* Added Kubernetes-native option for Customer-Managed Agents
* Improved performance for Resource Search API queries
* Enhanced logging for OIDC authentication workflows
* Fixed database migration issues for new installations
* Security improvements for token validation and verification

### July

* [Support for Self-Hosted Resource Search and Pulumi Deployments](https://www.pulumi.com/blog/self-hosted-search-and-deploy/)
* [Support for short lived access tokens](https://www.pulumi.com/blog/short-lived-access-tokens/)

### June

* [scim] Add logs when filtering invalid members
* Relax transport validations on the http client used by the oidc client on self hosted
* Honor env proxy variables for oidc metadata requests
* OIDC Trust - Add support for org tokens with admin privileges

### May

* [saml] Add email identity for new SAML admin if none exists
* Decouple GitHub app installation for self hosted
* [scim] Add more flexibility to SCIM user search filter
* [saml] Add more flexibility to saml login process
* Re-enable sign in button after failed login when username changes
* Log SCIM search users response
* Fix [saml] handle corrupted saml identities for existing users
* Rename email change request email
* Stop navbar flickering after visiting the Resources page
* Hide GH App on integrations page for self-hosted
* Fix required marker in delete org dialog

### April

* [Enable OIDC Trust Relationships](/blog/oidc-trust-relationships/)
* Enable otel metrics
* Expose metrics endpoint
* Add url query param for graph view

### March

* Enable SCIM ADD patch ops for given and family names
* Validate SAML display name
* Allow all org admins to delete existing policy groups and remove policy groups
* Do not show billing edition card on self-hosted
* Add lightweight checking of username bounds on SAML user creation
* Hide stack deployments tab on self-hosted
* [Fix Changing stack via breadcrumb menu on app.pulumi.com doesn't show updated Configuration](https://github.com/pulumi/pulumi-cloud-requests/issues/200)
* Fix configuration bug when changing stacks

### February

* Upgrade password hashing complexity
* Log requested SCIM ops when we fail on validation
* Fix overflow title in the onboarding dashboard panel

### January

* Fix: Always allow users to delete existing policies
* Fix: use stack name on provider audit logs
* Fix dropping trailing zeros from numbers in config values
