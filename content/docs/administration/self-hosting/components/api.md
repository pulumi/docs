---
title_tag: Pulumi API | Self-Hosting Pulumi
meta_desc: Pulumi API is one of the components required for self-hosting Pulumi Cloud. Self-hosting is available as part of the Pulumi Enterprise edition.
title: Pulumi API
h1: Pulumi Cloud self-hosted API
menu:
  administration:
        name: Pulumi API
        parent: administration-security-compliance-self-hosted-components
        weight: 1
        identifier: administration-security-compliance-self-hosted-components-api
aliases:
  - /docs/guides/self-hosted/components/api/
  - /docs/pulumi-cloud/self-hosted/components/api/
  - /docs/pulumi-cloud/admin/self-hosted/components/api/
pulumi_cloud_feature: self-hosting
---

{{< self-hosting-trial-note >}}
To manage your state with a self-managed backend, such as a cloud storage bucket, see [State and Backends](/docs/iac/concepts/state-and-backends/).
{{< /self-hosting-trial-note >}}

The Pulumi API is one of the components required for self-hosting Pulumi Cloud in your organization's environment. It provides the necessary APIs for both the CLI and the [Console](/docs/administration/self-hosting/components/console/).

## Prerequisites

* Provide a server or virtual machine to install and run the Pulumi components (see Minimum System Requirements below).
* Provide a persistent volume for the service to store checkpoint objects.
* Provider a persistent volume for the MySQL data (optional if you are providing your own DB.)
* If you are providing your own DB instance, ensure that it is accessible within the same Docker network that the service and the UI containers will be running in.
    * The default DB endpoint is `pulumi-db:3306`. If you wish to change this, set `PULUMI_LOCAL_DATABASE_HOST` and `PULUMI_LOCAL_DATABASE_PORT` accordingly (see Script Variables.)
    * If you do not create this network prior to running `run-ee.sh`, it will create only a bridged network on your local host. Ensure that the DB can be accessed by the API service container.
* Provide an external load balancer with TLS termination.

## Minimum System Requirements

| Type    | Properties                 | Notes                                                                                                                                                                                                                                                                 |
|---------|----------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| Compute | 2 CPU cores w/ 8 GB memory |                                                                                                                                                                                                                                                                       |
| Storage | 20GB SSD                   | For MySQL data.<br><br>**Note**: By default, the installation uses a single data path via `PULUMI_DATA_PATH` to map both the SQL data volume and the object storage path. Specify a volume for the `db` container as required.                                        |
| Storage | 200GB SSD                  | For Object Storage.<br><br>**Note**: By default, the installation uses a single data path via `PULUMI_DATA_PATH` to map both the SQL data volume and the object storage path. A dedicated path can be set via env var `PULUMI_LOCAL_OBJECTS` for the `api` container. |

> **Note**: The storage recommendations for the Object Storage can be lesser than 200GB depending on your organization size and the expected usage.

## What's In The Container?

The API service is a Go-based application. This is a single binary application that has all of the dependencies it needs in order to run.

### Server

This container runs an HTTP server which provides the APIs needed by the Console and the CLI. By default, this container will serve using port `8080` over standard HTTP. If [TLS](#tls-environment-variables) is configured the server will instead serve over port `8443` using HTTPS.

#### Function Mode

It's possible to split apart the HTTP Server from the Background Jobs functionality to distribute responsibility across multiple instances. The function mode determines the mode in which the server runs based upon the env variable `PULUMI_API_CONTAINER_MODE`. If this value is not defined, or doesn't match a valid option, then it defaults to `FULL`.

| Variable Name | Description                            |
|---------------|----------------------------------------|
| FULL          | Pulumi API & Background Jobs (Default) |
| API           | Only Pulumi API                        |
| JOBS          | Only Background Jobs                   |

## Environment Variables for Core Infrastructure

The core infrastructure components to successfully run the API service are the database, object storage, and encryption services.
Depending on your requirements, you can configure additional (optional) identity services as well as enhanced security
between the API and the database. The API also supports [exporting OpenTelemetry metrics and traces](#opentelemetry) via the OpenTelemetry collector.

| Variable Name            | Description                                                                                                                                  |
|--------------------------|----------------------------------------------------------------------------------------------------------------------------------------------|
| PULUMI_LICENSE_KEY       | The license key value. A JWT string.<br><br>**Note**: Be sure to enclose the value in single-quotes.                                         |
| PULUMI_DATABASE_ENDPOINT | The database server endpoint in the format `host:port`. This should be a MySQL 8.0 server.                                                   |
| PULUMI_DATABASE_NAME     | The name of the database on the database server.                                                                                             |
| PULUMI_API_DOMAIN        | The internet or network-local domain using which the API service can be reached, e.g. `pulumiapi.acmecorp.com`. Default is `localhost:8080`. |
| PULUMI_CONSOLE_DOMAIN    | The internet or network-local domain using which the Console can be reached, e.g. `pulumiconsole.acmecorp.com`. Default is `localhost:3000`. |
| PULUMI_ENGINE_EVENTS_SCHEMA_V2 | Set this environment variable to `true` for fresh installs. **If you have an existing installation and the environment variable is currently not set or set to `false`, contact [Pulumi support](/support/new/) before setting it to `true`.** |
| PULUMI_ENGINE_EVENTS_LEGACY_WRITE | Set this environment variable to `false` for fresh installs. **If you have an existing installation and the environment variable is currently not set or set to `true` in your installation, contact [Pulumi support](/support/new/) before setting it to `false`.** |

## Object storage

The service saves the state of every stack, that uses it as the backend, to a persistent object storage. If your org uses policy
packs, then anytime a user publishes a policy pack, it gets uploaded to the same object storage service as well. Both the
state (checkpoint) and the policy pack must use different buckets on the same object storage service.

{{% notes type="warning" %}}
**S3-compatible storage providers**: The Pulumi API service stores objects using gzip compression. Your S3-compatible object storage provider and any intermediary (such as a reverse proxy or ingress controller) must correctly preserve the `Content-Encoding: gzip` header on responses. If this header is stripped or missing, clients will receive garbled content instead of valid data.
{{% /notes %}}

### Local storage

| Variable Name                         | Description                                                                                                                                                                                           |
|---------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| PULUMI_LOCAL_OBJECTS                  | Folder path for persisting state for stacks. Ensure that this path is highly available, and backed-up regularly. Only use this if you want the service to persist objects to a local path.            |
| PULUMI_POLICY_PACK_LOCAL_HTTP_OBJECTS | Folder path for persisting published policy packs. Ensure that this path is highly available, and backed-up regularly. Only use this if you want the service to persist policy packs to a local path. |

### AWS S3

{{% notes type="info" %}}
If you are using an S3-compatible object storage such as Minio, for example, you must also configure
the [AWS](#cloud-provider-authentication) credentials as applicable for your Minio configuration.
If your Minio configuration doesn't require a region, you should still specify the `AWS_REGION` with
any valid AWS region name. For example, `us-west-2`.
{{% /notes %}}

| Variable Name                                 | Description                                                                                                                                                                                                                                                                                             |
|-----------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT       | The storage endpoint for persisting stack state/checkpoint. The value takes the format: `s3://<bucket-name>`. The `s3://` scheme also supports query-params. See the GoCloud docs for an [example](https://gocloud.dev/howto/blob/#s3-compatible) of the query-params.                                  |
| PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT      | The storage endpoint for persisting published policy packs. The value takes the format: `s3://<bucket-name>`. Similar to `PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT`, this also supports query-params.                                                                                                    |
| PULUMI_ENGINE_EVENTS_BLOB_STORAGE_ENDPOINT    | The storage endpoint for persisting large engine events. We recommend configuring this value to improve performance and reduce the size of the MySQL database. The value takes the format: `s3://<bucket-name>`. Similar to `PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT`, this also supports query-params. |
| PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT | The storage endpoint for persisting authorization policies and large config values. We recommend configuring this value to enable OIDC trust or if your programs use configuration values exceeding 64kb. The value takes the format: `s3://<bucket-name>`. Similar to `PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT`, this also supports query-params.         |

### Azure Storage

| Variable Name                                 | Description                                                                                                                                                                                                             |
|-----------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT       | The storage endpoint for persisting stack state/checkpoint. The value takes the format: `azblob://<blob-container>`.                                                                                                    |
| PULUMI_POLICY_PACK_BLOB_STORAGE_ENDPOINT      | The storage endpoint for persisting published policy packs. The value takes the format: `azblob://<blob-container>`.                                                                                                    |
| PULUMI_ENGINE_EVENTS_BLOB_STORAGE_ENDPOINT    | The storage endpoint for persisting large engine events. We recommend configuring this value to improve performance and reduce the size of the MySQL database. The value takes the format: `azblob://<blob-container>`. |
| PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT | The storage endpoint for persisting authorization policies and large config values. We recommend configuring this value to enable OIDC trust or if your programs use configuration values exceeding 64kb. The value takes the format: `azblob://<bucket-name>`.            |
| AZURE_STORAGE_ACCOUNT                         | The name of the Azure storage account where the blob containers for checkpoint and policy pack have been created. See [Cloud Provider Authentication](#azure) for additional configuration options for Azure.           |
| AZURE_STORAGE_KEY                             | (Optional) The primary or secondary storage key for the storage account. You only need to specify this if you are _not_ using Azure MSI.                                                                                |

## Encryption services

The service supports using a master key available in a local-path or in a remote key management service.
You only need to configure one of the support services.

### Local keys

| Variable Name     | Description                                                                                                         |
|-------------------|---------------------------------------------------------------------------------------------------------------------|
| PULUMI_LOCAL_KEYS | Path to a file that contains a random 32-byte key. Ensure that this path is highly available, and backed-up regularly. |

### AWS KMS

#### Mandatory key actions

Define the following actions in the key's key policy in AWS KMS. Otherwise, the service will fail to start or will not
be able to run crypto operations:

* `kms:Encrypt`
* `kms:Decrypt`
* `kms:GenerateDataKey`
* `kms:GenerateDataKeyWithoutPlaintext`

| Variable Name  | Description                                       |
|----------------|---------------------------------------------------|
| PULUMI_KMS_KEY | ARN for the AWS KMS customer master key resource. |

### Azure KeyVault

{{% notes type="info" %}}
When you need to create a new version of a key, do not disable the previous version. All versions of the key must remain
active. The API service never has access to the private key material of the key you create in Azure KeyVault. It only
uses the public key for encryption. The API will request KeyVault to decrypt a cipher text.
{{% /notes %}}

#### Mandatory key operations or permissions

Configure the key in Azure KeyVault to support and allow the following operations. Otherwise, the service will fail to
start or will not be able to run crypto operations:

* `Encrypt`
* `Decrypt`
* `Sign`
* `Verify`

| Variable Name            | Description                                                                                                       |
|--------------------------|-------------------------------------------------------------------------------------------------------------------|
| PULUMI_AZURE_KV_URI      | Azure KeyVault URI. For example, `https://<vault-name>.vault.azure.net`.                                          |
| PULUMI_AZURE_KV_KEY_NAME | The name of the key in KeyVault. The key must be an RSA key type. We recommend a key size of 2048 for most cases. |

## Cloud Provider Authentication

These settings are required if you are running Pulumi Cloud on one of these clouds or using one of their services.

### AWS

For more information about authenticating with AWS services, see the AWS SDK [docs](https://docs.aws.amazon.com/sdk-for-php/v3/developer-guide/guide_credentials_environment.html).

| Variable Name         | Description                                                                                                                                                                                                                      |
|-----------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| AWS_REGION            | The region where the dependent AWS services used by Pulumi Cloud have been created. For example, the KMS key must exist in this region. Similarly, if you are using RDS, then there must be a writable cluster in this region. |
| AWS_ACCESS_KEY_ID     | The AWS access key ID.                                                                                                                                                                                                           |
| AWS_SECRET_ACCESS_KEY | The AWS secret key.                                                                                                                                                                                                              |
| AWS_PROFILE           | The AWS profile.                                                                                                                                                                                                                 |
| AWS_ROLE_ARN          | The AWS role ARN to assume using the base access keys.                                                                                                                                                                           |

### Azure

{{% notes type="info" %}}
Many of Azure's services support using Managed System Identity (MSI). As such, Pulumi Cloud can also be configured
to use MSI to connect to all dependent Azure services (such as Azure KeyVault and Azure Storage). However,
if you would like to use a self-managed Service Principal (aka AAD client credentials) instead, you must specify the
Azure Storage account key using the `AZURE_STORAGE_KEY` env var.
{{% /notes %}}

| Variable Name         | Description                                                                                                                                                                                                                                                                          |
|-----------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| AZURE_CLIENT_ID       | Client ID of the Azure Managed System Identity or the self-managed Service Principal (SP) that should be used for both Azure KeyVault and Storage. The MSI or the SP must have access to Key Management operations (`Get`, `Encrypt` and `Decrypt`) of the KeyVault you plan to use. |
| AZURE_CLIENT_SECRET   | (Optional) Client secret of the Azure SP.                                                                                                                                                                                                                                            |
| AZURE_TENANT_ID       | (Optional) Tenant ID of the Azure SP.                                                                                                                                                                                                                                                |
| AZURE_SUBSCRIPTION_ID | (Optional) Subscription ID of the Azure AP.                                                                                                                                                                                                                                          |
| AZURE_STORAGE_DOMAIN  | (Optional) The custom domain for your storage domain, if any. If this is not provided, the default Azure public domain "blob.core.windows.net" will be used.                                                                                                                         |

### GitLab OAuth

Only required if using GitLab as the backing identity provider for your organization.

| Variable Name         | Description                                                                                                                                      |
|-----------------------|--------------------------------------------------------------------------------------------------------------------------------------------------|
| GITLAB_OAUTH_ID       | GitLab OAuth app client ID. It is used for GitLab OAuth sign in. [Create a new GitLab OAuth app](https://gitlab.com/profile/applications).       |
| GITLAB_OAUTH_SECRET   | GitLab OAuth app client secret. See above to create a new GitLab OAuth app.                                                                      |
| GITLAB_OAUTH_ENDPOINT | The domain for your GitLab instance. It defaults to `https://gitlab.com`, which should be used unless you are running GitLab on a custom domain. |

## Sending Emails

| Variable Name | Description |
| ------------- | ----------- |
| SMTP_SERVER | Location of the SMTP server to use for sending notification emails. (must be in \<host>:\<port> format, e.g. `smtp.domain.com:465`) |
| SMTP_USERNAME | Name of the SMTP user Pulumi Cloud connects as. |
| SMTP_PASSWORD | Password of the SMTP user Pulumi Cloud connects as. |
| SMTP_GENERIC_SENDER | Sender information used as `FROM:` for outgoing emails. |

## Other Environment Variables {#other-env-vars}

| Variable Name                 | Description                                                                                                                                                                                                                                            |
|-------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| GITHUB_OAUTH_ENDPOINT         | Used for GitHub API calls.                                                                                                                                                                                                                             |
| PULUMI_DATABASE_USER_NAME     | Name of the database user Pulumi Cloud connects as. Leave default unless you are having trouble connecting to your database.                                                                                                                     |
| PULUMI_DATABASE_USER_PASSWORD | Password of the database user Pulumi Cloud connects as. Leave default unless you are having trouble connecting to your database.                                                                                                                 |
| PULUMI_CORS_ALLOWED_ORIGINS   | Comma-separated list of browser origins allowed to call the API cross-origin, each written as `<scheme>://<host>[:<port>]` with no path and no default port (`https://pulumiconsole.acmecorp.com`, not `https://pulumiconsole.acmecorp.com:443`). Two keywords are accepted: `*` allows every origin, and `localhost` allows any `http` or `https` origin on a loopback host regardless of port. Default is `*`, which will answer every cross-origin request. Set it to the origin of your Console (the `PULUMI_CONSOLE_DOMAIN` value with its scheme) to reject other sites' browser requests; add further entries only for other web apps you run that call the API from a browser. Requests that carry no `Origin` header, such as the `pulumi` CLI and server-to-server callers, are unaffected. Each rejected request is logged as `CORS origin mismatch` and counted by the `cors.origin_mismatch` metric. |
| PULUMI_CORS_ENFORCE           | When `false`, requests whose `Origin` is not in `PULUMI_CORS_ALLOWED_ORIGINS` are still logged and counted but are answered as if the list were `*`. Use it to audit a candidate allowlist without affecting users, then unset it (or set `true`, the default) to enforce. |
| PULUMI_TRUSTED_PROXY_IP_RANGES | Comma-separated CIDR ranges of the proxies and load balancers whose client IP headers are believed, or `none`. Defaults to the private, loopback, and carrier-grade NAT ranges, or to none when `PULUMI_PROXY_PROTOCOL_TRUSTED_RANGES` is set. Set the same value on the Console. See [Detecting client IPs](#detecting-client-ips). |
| PULUMI_REAL_IP_HEADER         | Name of a request header, set by a CDN or proxy, that carries the client IP, such as `CloudFront-Viewer-Address`. Believed only from a trusted proxy. Unset by default. Set the same value on the Console. See [Detecting client IPs](#detecting-client-ips). |
| PULUMI_PROXY_PROTOCOL_TRUSTED_RANGES | Comma-separated CIDR ranges of a TCP load balancer that sends a PROXY protocol header. Unset by default. Set the same value on the Console. See [PROXY protocol](#proxy-protocol). |
| PULUMI_DISABLE_EMAIL_LOGIN    | When `true` the API will disallow logins using the email/password identity. To hide the email login option from the Console refer to the [email identity configuration](/docs/administration/self-hosting/components/console#email-identity) for the Console.   |
| PULUMI_DISABLE_EMAIL_SIGNUP   | When `true` the API will disallow signups using the email/password identity. To hide the email signup option from the Console refer to the [email identity configuration](/docs/administration/self-hosting/components/console#email-identity) for the Console. |
| PULUMI_DISABLE_AGENT_ACCOUNT_CREATION | When `true`, the API refuses to create [agent accounts](/docs/administration/concepts/agent-accounts/) and returns 403. |
| PULUMI_DISABLE_SSRF_PROTECTION | Comma-separated list of features whose SSRF protection is switched off: `ESC`, `AGENTS_BYOK`, `AUDIT_LOG_EXPORT`, `DELIVERY`, `OIDC_ISSUER`, `VCS`, `WEBHOOKS`. Unset by default, which keeps the protection on for every feature. See [SSRF protection](#ssrf-protection). |
| PULUMI_DISABLE_ESC_SSRF_PROTECTION | Deprecated. When `true`, treated as `ESC` in `PULUMI_DISABLE_SSRF_PROTECTION`. Use `PULUMI_DISABLE_SSRF_PROTECTION=ESC` instead. |
| PULUMI_PASSKEY_CEREMONY_KEY   | Signs the state token that links a passkey registration or sign-in attempt's start and finish steps. Must be the standard-base64 encoding of exactly 32 random bytes (44 characters including padding); generate one with `openssl rand -base64 32`. The API service validates this at startup and fails to boot if the value is the wrong length or isn't valid base64. Leaving it unset disables the passkey routes entirely. Passkeys are also gated by a platform-level setting outside this variable's control, so if the routes still return 404 once this is set, contact Pulumi support to confirm passkeys are enabled for your deployment. Rotating the key invalidates any passkey ceremony in progress (each has a five-minute window to complete), but does not affect passkeys your users have already registered. |
| RECAPTCHA_SECRET_KEY          | Used for password reset requests by users. [Create a Cloudflare Turnstile Widget](https://www.cloudflare.com/application-services/products/turnstile/) to generate the `Secret Key`. See also [Console Component](/docs/administration/self-hosting/components/console#environment-variables-for-identities).                                                                                          |
| SAML_CERTIFICATE_PUBLIC_KEY   | Public key used by the IdP to sign SAML assertions. Learn how to [set SAML_CERTIFICATE_PUBLIC_KEY](/docs/administration/self-hosting/saml-sso/).                                                                                |
| SAML_CERTIFICATE_PRIVATE_KEY  | Private key used by Pulumi to validate the SAML assertions sent by the IdP. Learn how to [set SAML_CERTIFICATE_PRIVATE_KEY](/docs/administration/self-hosting/saml-sso/).                                                                                       |

## Detecting client IPs

Pulumi Cloud records the IP address of the client behind each request in audit logs, and uses it for per-IP sign-in rate limits and analytics. When the service sits behind a proxy or load balancer, the connection comes from that proxy, so the service takes the client's address from a header the proxy sets or from a PROXY protocol header sent by a TCP load balancer. Three settings control which of these it believes.

The [Console service](/docs/administration/self-hosting/components/console/) reads the same three variables. Sign-ins pass through the Console, which hands the client's address on to the API, so set the variables to the same values on both containers.

### Trusted proxy ranges

`PULUMI_TRUSTED_PROXY_IP_RANGES` lists the address ranges of the proxies and load balancers whose client IP headers the service believes. When a connection comes from outside these ranges, the service ignores its `X-Forwarded-For` and [real IP header](#real-ip-header) and records the address of the connection itself. The first time this happens, it logs a warning that names the header and the address.

From a trusted connection, the service reads the `X-Forwarded-For` header from right to left, skipping addresses in the trusted ranges. The first address outside them is the client. A client can add entries of its own to the left of the header, but it can't get past the entries your proxies append on the right, so the recorded address can't be forged this way. If every address in the header is trusted, as in a deployment that sits entirely on a private network, the service records the leftmost address. If the header is missing or an entry in it isn't a valid IP, the service records the address of the connection.

By default, the private ranges are trusted: `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, loopback (`127.0.0.0/8`), carrier-grade NAT (`100.64.0.0/10`), and the IPv6 equivalents `fc00::/7`, `fe80::/10`, and `::1/128`. When `PULUMI_PROXY_PROTOCOL_TRUSTED_RANGES` is set, the default is no ranges instead (see [PROXY protocol](#proxy-protocol)).

Set `PULUMI_TRUSTED_PROXY_IP_RANGES` if a proxy or load balancer in front of the service connects from a public or otherwise non-default address, or to stop hosts in some private ranges from choosing the address recorded for their requests. The value is a comma-separated list of CIDR ranges. Write a single host with a `/32` suffix (`192.168.1.1/32`); a bare address is rejected. Your list replaces the defaults rather than adding to them, so include the private ranges your other proxies connect from. The value `none` trusts no proxy.

```bash
PULUMI_TRUSTED_PROXY_IP_RANGES=203.0.113.0/24,10.0.0.0/8
```

The service fails to start if an entry isn't a valid CIDR range, or if the value holds only commas or spaces.

### Real IP header

Set `PULUMI_REAL_IP_HEADER` when a CDN or proxy puts the client's address in a header of its own, such as `CloudFront-Viewer-Address`, `CF-Connecting-IP`, or `X-Real-IP`. The header is believed only from a connection in the trusted proxy ranges, like `X-Forwarded-For`. When it is present and holds a valid IP, the service uses it and doesn't parse `X-Forwarded-For` at all; otherwise it falls back to `X-Forwarded-For`. If the header appears more than once, the last instance is used. A trailing port, such as the one CloudFront adds in `CloudFront-Viewer-Address`, is stripped.

```bash
PULUMI_REAL_IP_HEADER=CloudFront-Viewer-Address
```

If your CloudFront distribution accepts IPv6 clients, don't use `CloudFront-Viewer-Address`. It puts the port straight after the IPv6 address with nothing to mark where the address ends, so the service can record the wrong address. Use a [CloudFront Function](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/cloudfront-functions.html) to set a header of your own to `event.viewer.ip` on every request, and name that header here.

Set it only if every trusted proxy that requests pass through sets or replaces the header. A trusted proxy that passes a client's value through unchanged lets that client forge its recorded address.

The service fails to start if the value is `X-Forwarded-For` or `Forwarded`, which are handled separately.

### PROXY protocol

A TCP (layer 4) load balancer, such as an AWS Network Load Balancer, doesn't add HTTP headers. It can instead open each connection with a [PROXY protocol](https://www.haproxy.org/download/2.9/doc/proxy-protocol.txt) header that carries the client's address. To use it, enable PROXY protocol on the load balancer and set `PULUMI_PROXY_PROTOCOL_TRUSTED_RANGES` to the comma-separated CIDR ranges of the load balancer's own addresses.

```bash
PULUMI_PROXY_PROTOCOL_TRUSTED_RANGES=10.0.1.0/24
```

Every connection from those ranges must start with a PROXY protocol header, and the service treats the address in that header as the address of the connection. A connection from those ranges that sends a request without the header, such as an HTTP health check, is closed without a response, and the service logs a warning the first time it happens. A connection that closes without sending anything, such as a TCP health check, is closed quietly. Connections from other addresses are served as usual. List only the load balancer's addresses, and make sure its health checks either use TCP or send the PROXY protocol header.

When this variable is set, `PULUMI_TRUSTED_PROXY_IP_RANGES` defaults to no ranges, because clients behind a TCP load balancer connect from their own addresses, which are often private (for example, through a VPN or AWS PrivateLink), and trusting them would let them choose their recorded address. If an HTTP proxy in front of the load balancer sets `X-Forwarded-For` or a real IP header, set `PULUMI_TRUSTED_PROXY_IP_RANGES` to that proxy's addresses.

The service fails to start if an entry isn't a valid CIDR range, or if the value holds only commas or spaces.

## SSRF protection

To protect against server-side request forgery (SSRF), the API service refuses outbound requests to URLs that users supply when the destination resolves to a loopback, private, link-local, carrier-grade NAT (RFC 6598), or other reserved address. This includes the cloud metadata endpoint `169.254.169.254`. The address is checked when the connection is made, so a hostname that resolves to a public address when it's saved and to a private one later is still refused.

If a feature needs to reach a service on the same host or private network as your installation, such as a secret store that a Pulumi ESC provider reads from, switch the protection off for that feature only by listing it in `PULUMI_DISABLE_SSRF_PROTECTION`. Names are case-insensitive and unknown names are ignored with a warning in the API service logs.

| Scope         | Outbound requests it covers                                                                                                  |
|---------------|------------------------------------------------------------------------------------------------------------------------------|
| `ESC`         | Pulumi ESC providers and rotators that call a URL you configure: Vault, Infisical, Terraform state, GitHub login, and external providers and rotators. |
| `AGENTS_BYOK` | Pulumi Neo requests to a [custom model provider](/docs/ai/agents/model-providers/).                                             |
| `AUDIT_LOG_EXPORT` | [Audit log export to an S3-compatible service](/docs/administration/guides/audit-logs/aws-s3/#s3-compatible-service). |
| `DELIVERY`    | [HTTP gates](/docs/delivery/concepts/stages-and-gates/#http-gates) in Pulumi Delivery pipelines. |
| `OIDC_ISSUER` | Registering an OIDC issuer and fetching its signing keys. |
| `VCS`         | Refreshing a member's GitHub Enterprise Server token when [individual user authentication](/docs/integrations/version-control/github-app/#individual-user-authentication-for-github-enterprise-server) is enabled. |
| `WEBHOOKS`    | Webhook delivery. |

For example, to let ESC providers and Neo reach services on your private network:

```bash
PULUMI_DISABLE_SSRF_PROTECTION=ESC,AGENTS_BYOK
```

The API service logs a warning once for each scope that is switched off. `PULUMI_DISABLE_ESC_SSRF_PROTECTION=true` is still honored as `ESC`, but it's deprecated and no longer switches off the protection for any other feature.

### Outbound proxies

Requests covered by SSRF protection honor the standard `HTTPS_PROXY`, `HTTP_PROXY`, and `NO_PROXY` environment variables. The proxy itself may be on a private address. The API service checks the destination before handing the request to the proxy, so a blocked destination never reaches the proxy, and a request sent directly to the proxy's own address is refused. HTTP gates in Pulumi Delivery are the exception: they ignore these variables and connect directly to the address that passed the check, so the endpoint must be reachable without the proxy.

Two limitations apply when a proxy is configured:

* The API service must be able to resolve the destination's hostname itself. If only the proxy can resolve external names, protected requests fail. Switch off the protection for the affected feature if that applies to your network.
* The proxy resolves the hostname again after the API service has checked it. To guard against DNS rebinding behind a proxy, restrict private destinations with an egress policy on the proxy.

## TLS Environment Variables

### API Service

The service is configurable to serve the API using TLS. The following environment variables are _all_ required in order to enable TLS. The values of the environment variables may either be a filepath or the actual value of the entity. If these variables are set, the service will be served over HTTPS (i.e using TLS) using port `8443`. If the following variables are not set the service will default to serving over HTTP using port `8080`.

| Variable Name       | Description                                                                                               |
|---------------------|-----------------------------------------------------------------------------------------------------------|
| API_TLS_CERTIFICATE | The TLS certificate. The certificate must be supplied in X.509 format and must be PEM encoded.            |
| API_TLS_PRIVATE_KEY | The private key associated with the TLS certificate. The private key must be PEM encoded.                 |
| API_MIN_TLS_VERSION | The minimum version of TLS to use when serving the API (must be in \<major>.\<minor> format, e.g. `1.2`). |

> _Note: Self-signed certificates may be used to configure TLS in the event the need for a trusted entity is not necessary. A self-signed cert and private key may be generated using OpenSSL. The following command uses OpenSSL to generate a self-signed certificate. This example will output two files, the certificate (cert.pem) and the private key (key.pem) used to sign it._

>
```
openssl \
  req -x509 -newkey rsa:4096 -keyout key.pem -out cert.pem \
  -days { days_until_expiration } -nodes -subj "/CN={ common_name }"
```

### Database Connections

#### API Service

The service is configurable to enable connections to the backend SQL database over TLS. The following environment variables are _all_ required to connect to the database using TLS. If these variables are set the service will establish connections to the database using TLS, otherwise the service will default to connecting without TLS. The same ports will be used for communication to the database regardless of whether TLS is configured or not.

| Variable Name            | Description                                                                                                                                                                                                                         |
|--------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| DATABASE_CA_CERTIFICATE  | The CA certificate used to establish TLS connections with the database. This certificate must be PEM encoded. This must be set to the value of the certificate itself and _not_ a filepath to the location of the certificate file. |
| DATABASE_MIN_TLS_VERSION | The minimum TLS version to use for database connections (must be in \<major>.\<minor> format, e.g. `1.2`).                                                                                                                          |

#### Migrations

The database migrations container is configurable to enable connections to the database over TLS. To use TLS, the following environment variable must be set. The default is to not use TLS.

| Variable Name                 | Description                                                                                                                                                                                                                         |
|-------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| DATABASE_CA_CERTIFICATE       | The CA certificate used to establish TLS connections with the database. This certificate must be PEM encoded. This must be set to the value of the certificate itself and _not_ a filepath to the location of the certificate file. |
| MYSQL_ROOT_USERNAME           | The root username to log in to the MySQL database. Defaults to `root`.                                                                                                                                                              |
| MYSQL_ROOT_PASSWORD           | The root user password to log in to the MySQL database.                                                                                                                                                                             |
| MYSQL_ALLOW_EMPTY_PASSWORD    | Set to `true` to allow the container to be started with a blank password for the root user.                                                                                                                                         |
| PULUMI_DATABASE_ENDPOINT      | The database server endpoint in the format `host:port`. This should be a MySQL 8.0 server.                                                                                                                                          |
| PULUMI_DATABASE_PING_ENDPOINT | The database server endpoint to ping for availability before login.                                                                                                                                                                 |
| RUN_MIGRATIONS_EXTERNALLY     | Request for migrations to be run against an external database.                                                                                                                                                                      |

## Audit Logs

Audit Logs are persisted in MySQL by default. Alternative backends can be configured to support a higher volume of writes without scaling out MySQL.

### DynamoDB

To use [AWS DynamoDB](https://aws.amazon.com/dynamodb) to persist Audit Logs, specify the name of the table in the environment variable `PULUMI_AUDIT_LOGS_DYNAMO_TABLE`. The table provided must be configured with following attributes:

```
  hashKey: "org_id",
  rangeKey: "timestamp_id",
  globalSecondaryIndexes: [
      {
          hashKey: "org_user_id",
          projectionType: "ALL",
          name: "org_user",
          rangeKey: "timestamp_id",
      },
  ],
  attributes: [
      {
          name: "org_id",
          type: "S",
      },
      {
          name: "org_user_id",
          type: "S",
      },
      {
          name: "timestamp_id",
          type: "S",
      },
  ],
```

## OpenTelemetry

The API service is configured to export OpenTelemetry metrics and traces to the vendor of your choice via the OpenTelemetry collector. You will need to manage your own OpenTelemetry collector.

The following environment variables are needed to configure OpenTelemetry in the service:

| Variable name | Description |
| --- | --- |
| OTEL_EXPORTER_OTLP_ENDPOINT | (Required) Used to configure the OTLP exporter. The base URL to which all telemetry will be sent. If not set, the API service will use no-op metrics and traces. |
| OTEL_EXPORTER_OTLP_PROTOCOL | (Optional) Used to configure the OTLP exporter. Valid values are `http` or `grpc`. Defaults to `grpc`. |
| PULUMI_ENABLE_DEPRECATED_METRICS | (Optional) Whether to continue emitting API service metrics in a log-based format. Defaults to `true`. |
| METRICS_WEBHOOK_SECRET | Required to successfully authenticate to the `/metrics` endpoint. The Authorization header should be set as follows: `Authorization: webhook-token <METRICS_WEBHOOK_SECRET>`. |

OpenTelemetry is not yet available for the [console service](/docs/administration/self-hosting/components/console/).

### Metrics endpoint

The API service exposes a metrics endpoint (`https://api.pulumi.com/metrics`) that is secured by a bearer token. This token is configured using the environment variable `METRICS_WEBHOOK_SECRET`.

{{% notes type="info" %}}
The token type is `webhook-token`, not `Bearer`.
{{% /notes %}}

```sh
curl -s GET https://api.pulumi.com/metrics -H 'Authorization: webhook-token <METRICS_WEBHOOK_SECRET>
```

### Prometheus

The API service provides two options to get metrics into Prometheus:

1. From the OpenTelemetry collector via a [Prometheus remote write exporter](#prometheus-remote-write-exporter). This is a push-based exporter.
1. From a [Prometheus exporter](#prometheus-exporter) by scraping the `/metrics` endpoint. This is a pull-based exporter.

#### Prometheus remote write exporter

This option does not use the `/metrics` endpoint. Instead, it exports metrics from the collector to a [Prometheus remote write compatible backend](https://github.com/open-telemetry/opentelemetry-collector-contrib/blob/main/exporter/prometheusremotewriteexporter/README.md).

Example OpenTelemetry collector configuration for a service using AWS and the AWS Distro for OpenTelemetry Collector:

```yaml
extensions:
  sigv4auth:

receivers:
  otlp:
    protocols:
      grpc:
        endpoint: localhost:4317

processors:
  memory_limiter:

  batch:

exporters:
  logging:

  prometheusremotewrite:
    endpoint: https://aws-managed-prometheus-endpoint/v1/api/remote_write
    auth:
      authenticator: sigv4auth

service:
  telemetry:
    logs:

  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [logging]

    metrics:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [prometheusremotewrite]

  extensions: [sigv4auth]
```

#### Prometheus exporter

This option requires configuring the environment variable `METRICS_WEBHOOK_SECRET` to successfully authenticate to the [`/metrics` endpoint](#metrics-endpoint).

Example OpenTelemetry collector configuration:

```yaml
extensions:
  bearertokenauth:
    scheme: webhook-token
    token: ${env:METRICS_WEBHOOK_SECRET}

receivers:
  otlp:
    protocols:
      grpc:
        endpoint: localhost:4317

processors:
  memory_limiter:

  batch:

exporters:
  debug:

  prometheus:
    endpoint: api.pulumi.com:443
    auth:
      authenticator: bearertokenauth
    namespace: pulumi
    resource_to_telemetry_conversion:
      enabled: true

service:
  telemetry:
    logs:

  pipelines:
    traces:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [debug]

    metrics:
      receivers: [otlp]
      processors: [memory_limiter, batch]
      exporters: [prometheus]

  extensions: [bearertokenauth]
```

The bearer token also needs to be included in the Prometheus server configuration:

```yaml
scrape_configs:
  - job_name: pulumi
    scrape_interval: 15s
    authorization:
      type: webhook-token
      credentials: <METRICS_WEBHOOK_SECRET>
    scheme: https
    static_configs:
      - targets: ["api.pulumi.com"]
```

## Pulumi Delivery

[Pulumi Delivery](/docs/delivery/) needs a self-hosted release from November 18, 2026 or later.
To turn it on, set the following environment variable on the API service:

| Variable Name          | Description |
|------------------------|-------------|
| PULUMI_ENABLE_DELIVERY | Set to `true` to turn on Pulumi Delivery. Defaults to `false`. |

Delivery runs a pipeline's stack updates and jobs on the [customer-managed agents](/docs/administration/concepts/customer-managed-runners/) in your agent pool, so set up [Pulumi Deployments](#pulumi-deployments) first.
Before you start, [contact us](/contact/) to set up time with a Pulumi engineer, who can help you configure your agents so runs start promptly.

## Pulumi Deployments

To enable [Pulumi Deployments](/docs/deployments/concepts/), the following must be configured:

* `PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT` or `PULUMI_LOCAL_OBJECTS` [object storage](#object-storage)
* [Customer-managed runners](/docs/administration/concepts/customer-managed-runners/) - You also need to update the `pulumi-workflow-agent.yaml` [configuration file](/docs/administration/concepts/customer-managed-runners/#configuration-reference) by setting `service_url` to `<PULUMI_API_DOMAIN>`. Example:

    ```yaml
    token: pul-d2d2….
    version: v0.0.5
    service_url: https://pulumiapi.acmecorp.com
    ```

## Pulumi ESC

In order to enable [Pulumi ESC](/docs/esc), the following must be configured:

* `PULUMI_SERVICE_METADATA_BLOB_STORAGE_ENDPOINT` or `PULUMI_LOCAL_OBJECTS` [object storage](#object-storage)

* One of the [encryption services](#encryption-services)

## Pulumi IDP Registry

In order to enable the [Pulumi IDP Registry](/docs/idp/concepts/private-registry/), the following must be configured:

* Environment variables for where to store public and private artifacts in a remote object store (see below).
* [Cloud provider authentication](#cloud-provider-authentication) where the remote object store lives.

### AWS S3

| Variable Name                                 | Description                                                                                                                                                                                                                                                                                             |
|-----------------------------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| PULUMI_REGISTRY_PUBLIC_BLOB_STORAGE_ENDPOINT | The storage endpoint for persisting public registry artifacts. The value takes the format: `s3://<bucket-name>`. Similar to `PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT`, this also supports query-params.         |
| PULUMI_REGISTRY_PRIVATE_BLOB_STORAGE_ENDPOINT | The storage endpoint for persisting private registry artifacts. The value takes the format: `s3://<bucket-name>`. Similar to `PULUMI_CHECKPOINT_BLOB_STORAGE_ENDPOINT`, this also supports query-params.         |

### Azure Storage

| Variable Name                                 | Description                                                                                                                                                                                                             |
|-----------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| PULUMI_REGISTRY_PUBLIC_BLOB_STORAGE_ENDPOINT  | The storage endpoint for persisting public registry artifacts. The value takes the format: `azblob://<blob-container>`.                                                                                                    |
| PULUMI_REGISTRY_PRIVATE_BLOB_STORAGE_ENDPOINT  | The storage endpoint for persisting private registry artifacts. The value takes the format: `azblob://<blob-container>`.                                                                                                    |

## Terraform state backend

To let Terraform and OpenTofu use your self-hosted Pulumi Cloud as a [state backend](/docs/integrations/terraform/state-backend/), set the following environment variable on the API service:

| Variable Name     | Description |
|-------------------|-------------|
| PULUMI_TFE_DOMAIN | The domain that serves the Terraform-compatible API, for example `tf.pulumiapi.acmecorp.com`. When unset, the Terraform-compatible API is disabled and its routes aren't registered. |

Point the DNS record for this domain at the same host that serves `PULUMI_API_DOMAIN`. `PULUMI_TFE_DOMAIN` must be a different hostname from `PULUMI_API_DOMAIN`: the API service answers every request to the Terraform domain with the Terraform-compatible API only, so if the two are the same, Pulumi API requests to that hostname return `404 Not Found`.

In the Terraform or OpenTofu configuration, the `terraform login` or `tofu login` command, and the `TF_TOKEN_*` variable name, use the `PULUMI_TFE_DOMAIN` value wherever the [state backend guide](/docs/integrations/terraform/state-backend/) uses `tf.pulumi.com`.

## Operations guide

For production deployment best practices including compute sizing, high-availability configuration, monitoring, backup and recovery, and security hardening, see the [Self-hosted operations guide](/docs/administration/self-hosting/operations/).
