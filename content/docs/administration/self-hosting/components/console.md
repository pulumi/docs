---
title_tag: Pulumi Cloud console | Self-Hosting Pulumi
title: Pulumi console
h1: Pulumi Cloud self-hosted console
meta_desc: Pulumi console is one of the components required for self-hosting Pulumi. Self-hosting is available as part of the Pulumi Enterprise edition.
menu:
  administration:
        name: Pulumi console
        parent: administration-security-compliance-self-hosted-components
        weight: 2
        identifier: administration-security-compliance-self-hosted-components-console
aliases:
  - /docs/guides/self-hosted/components/console/
  - /docs/pulumi-cloud/self-hosted/components/console/
  - /docs/pulumi-cloud/admin/self-hosted/components/console/
pulumi_cloud_feature: self-hosting
---

{{< self-hosting-trial-note >}}
To manage your state with a self-managed backend, such as a cloud storage bucket, see [State and backends](/docs/iac/concepts/state-and-backends/).
{{< /self-hosting-trial-note >}}

Pulumi Cloud allows users to view the stacks they have created and see any past activities recorded for those stacks. It also allows you to manage RBAC for your users.

In order for the CLI to persist the state of a particular stack, a user must login to the CLI. In order to login to the CLI, you should have created an account using the Console first.

## Dependencies

The Console service depends on the API service. It relies on the API service for authentication callbacks. Depending on the type of authentication mechanism you choose for your users, the services in the Console container may need to communicate with the API container.

## Prerequisites

* Provide a server or virtual machine to install and run the Pulumi components (see [Minimum system requirements](#minimum-system-requirements)).

You can run this container on the same host as your API container or on a different host. If you run this container on a different host from the API, set the appropriate [environment variables](#primary-environment-variables) so that the Console can reach the API service.

## Minimum system requirements

| Type | Properties | Notes |
| ---- | ---------- | ----- |
| Compute | 1 CPU core w/ 1 GB memory | |

## What's in the container?

{{% notes type="info" %}}
The Console container image is published on Docker Hub as [`pulumi/console`](https://hub.docker.com/r/pulumi/console/). [Contact us](/contact/) if you would like to evaluate self-hosted Pulumi Cloud.
{{% /notes %}}

The Console container runs a web server using a Node 18-based image.

### Server

The container runs a single web server which handles delivering UI static assets to your web browser, as well as handling authentication callbacks. The console will be served using port `3000` over HTTP by default. If [TLS](#tls-environment-variables) is configured the console will instead be served using port `3443` over HTTPS.

## Primary environment variables

The following are the core environment variables that are required at a minimum.

{{% notes type="tip" %}}
The quickstart solutions set reasonable default values for these variables, so you can get started without worrying about configuration.
{{% /notes %}}

| Variable Name | Description |
| ------------- | ----------- |
| PULUMI_API | The endpoint URL where the cloud APIs can be reached. This should match the value of PULUMI_API_DOMAIN. Default is `http://localhost:8080`. |
| PULUMI_API_INTERNAL_ENDPOINT | The endpoint URL local to the container using which the Console app can reach the API container using a container-to-container network. |
| PULUMI_CONSOLE_DOMAIN | `PULUMI_CONSOLE_DOMAIN` is used to redirect the user after they have **signed-in** using a social identity or SAML SSO e.g., "pulumi.example.com"  |
| PULUMI_HOMEPAGE_DOMAIN | `PULUMI_HOMEPAGE_DOMAIN` is used to redirect the user after they have **signed-out** e.g., "pulumi.example.com" |

The subsections that follow cover variables for specific sign-in methods and for TLS. Set the ones that apply to your deployment.

### Environment variables for identities

| Variable Name | Description |
| ------------- | ----------- |
| RECAPTCHA_SITE_KEY | Used for password reset requests by users. [Create a Cloudflare Turnstile Widget](https://www.cloudflare.com/application-services/products/turnstile/) to generate the `Site Key`. See also [API component](/docs/administration/self-hosting/components/api/#other-env-vars). |
| SAML_SSO_ENABLED | Default is `false`. Set to `true` to enable the SAML SSO sign-in/sign-up option. Before enabling, make sure you have completed the steps in the [Enabling SAML SSO](/docs/administration/self-hosting/saml-sso/) guide. |

### GitHub OAuth

| Variable Name | Description |
| ------------- | ----------- |
| GITHUB_OAUTH_ID | GitHub OAuth app client ID. Used for GitHub OAuth signins. [Create a new GitHub OAuth app](https://github.com/settings/applications/new). |
| GITHUB_OAUTH_SECRET | GitHub OAuth app client secret. See above. |
| GITHUB_OAUTH_ENDPOINT | |

### GitLab OAuth

| Variable Name | Description |
| ------------- | ----------- |
| GITLAB_OAUTH_ID | GitLab OAuth app client ID. Used for GitLab OAuth signins. [Create a new GitLab OAuth app](https://gitlab.com/profile/applications). |
| GITLAB_OAUTH_SECRET | GitLab OAuth app client secret. See above. |
| GITLAB_OAUTH_ENDPOINT | The domain for your GitLab instance. It defaults to `https://gitlab.com`, which should be used unless you are running GitLab on a custom domain. |

### Bitbucket OAuth

| Variable Name | Description |
| ------------- | ----------- |
| BITBUCKET_OAUTH_ID| Atlassian Bitbucket OAuth consumer client ID. Used for Bitbucket OAuth signins. |
| BITBUCKET_OAUTH_SECRET | |

### Email and password {#email-identity}

| Variable Name | Description |
| ------------- | ----------- |
| PULUMI_HIDE_EMAIL_LOGIN | When `true`, hides the email identity as a login option but does not disable the API handler. To disable the API handler for email logins, set the API container environment variable `PULUMI_DISABLE_EMAIL_LOGIN`. Refer to the API container [environment variables](/docs/administration/self-hosting/components/api/#other-env-vars) for more information. |
| PULUMI_HIDE_EMAIL_SIGNUP | When `true`, hides the email identity as a sign-up option but does not disable the API handler. To disable the API handler for email sign-ups, set the API container environment variable `PULUMI_DISABLE_EMAIL_SIGNUP`. Refer to the API container [environment variables](/docs/administration/self-hosting/components/api/#other-env-vars) for more information. |

### TLS environment variables

The following environment variables must be configured to enable TLS. The values of the environment variables may either be a filepath or the actual value of the entity. If these variables are set, the console will be served over HTTPS (i.e. using TLS) using port `3443`. If the following variables are not set the console will default to serving over HTTP using port `3000`.

| Variable Name       | Description                                                                                                       |
|---------------------|-------------------------------------------------------------------------------------------------------------------|
| CONSOLE_TLS_CERTIFICATE | The TLS certificate. The certificate must be supplied in X.509 format and must be PEM encoded.                |
| CONSOLE_TLS_PRIVATE_KEY | The private key associated with the TLS certificate. The private key must be PEM encoded.                     |
| CONSOLE_MIN_TLS_VERSION | The minimum version of TLS to allow (must be in \<major>.\<minor> format, e.g. `1.2`). This variable is optional, if not set a minimum version will not be enforced.|

#### Trusting the API service certificate

When the API service uses a self-signed or internal CA certificate, the Console's Node backend must trust that CA to verify TLS connections to the API. Set the built-in Node.js environment variable `NODE_EXTRA_CA_CERTS` on the Console container:

| Variable Name       | Description                                                                                                       |
|---------------------|-------------------------------------------------------------------------------------------------------------------|
| NODE_EXTRA_CA_CERTS | Path to a PEM file containing one or more CA certificates to trust, in addition to the system default CAs. Set this to the path of the CA certificate that signed the API service's TLS certificate (e.g., `/etc/pulumi/certs/api-ca.pem`). |

For example, in a Docker Compose deployment:

```yaml
console:
  environment:
    NODE_EXTRA_CA_CERTS: "/etc/pulumi/certs/api-ca.pem"
  volumes:
    - ./certs/api-ca.pem:/etc/pulumi/certs/api-ca.pem:ro
```

## Optional environment variables

The following are optional environment variables not required in all usage scenarios.

| Variable Name       | Description                                                                                                       |
|---------------------|-------------------------------------------------------------------------------------------------------------------|
| AG_GRID_LICENSE_KEY | The AG Grid license key value. If needed, this will be provided by a Pulumi representative.                       |
| PULUMI_TRUSTED_PROXY_IP_RANGES | Comma-separated CIDR ranges of the proxies and load balancers whose client IP headers are believed, or `none`. Set the same value as on the API service. See [Detecting client IPs](/docs/administration/self-hosting/components/api/#detecting-client-ips). |
| PULUMI_REAL_IP_HEADER | Name of a request header, set by a CDN or proxy, that carries the client IP, such as `CloudFront-Viewer-Address`. Set the same value as on the API service. See [Detecting client IPs](/docs/administration/self-hosting/components/api/#detecting-client-ips). |
| PULUMI_PROXY_PROTOCOL_TRUSTED_RANGES | Comma-separated CIDR ranges of a TCP load balancer that sends a PROXY protocol header. Set the same value as on the API service. See [PROXY protocol](/docs/administration/self-hosting/components/api/#proxy-protocol). |

### Client IP addresses

Sign-ins pass through the Console, which hands each client's IP address on to the API service for audit logs and sign-in rate limits. Behind a proxy or load balancer, the Console works out that address the same way the API does, from the three variables above. Give the Console the same values as the API, or sign-in events record your proxy's address instead of the client's. See [Detecting client IPs](/docs/administration/self-hosting/components/api/#detecting-client-ips) for how the variables work.
