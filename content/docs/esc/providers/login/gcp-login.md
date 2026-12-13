---
title_tag: gcp-login Pulumi ESC Provider
meta_desc: The gcp-login Pulumi ESC Provider enables you to log in to Google Cloud using OIDC or by providing static credentials.
title: gcp-login
h1: gcp-login
menu:
  esc:
    identifier: gcp-login
    parent: esc-providers-login
    weight: 5
aliases:
    - /docs/pulumi-cloud/esc/providers/gcp-login/
    - /docs/esc/providers/gcp-login/
    - /docs/esc/integrations/dynamic-login-credentials/gcp-login/
    - /docs/esc/concepts/providers/login/gcp-login/
---

The `gcp-login` provider enables you to log in to Google Cloud using OpenID Connect or by providing static credentials. The provider will return a set of credentials that can be used to access Google Cloud resources or fetch secrets using the `gcp-secrets` provider.

## Examples

### Using outputs with Pulumi IaC

The [Pulumi Google Cloud provider](/registry/packages/gcp/) reads its project from `pulumiConfig` and the OAuth access token from the environment:

```yaml
values:
  gcp:
    login:
      fn::open::gcp-login:
        project: 123456789
        oidc:
          workloadPoolId: pulumi-esc
          providerId: pulumi-esc
          serviceAccount: pulumi-esc@foo-bar-123456.iam.gserviceaccount.com
  pulumiConfig:
    gcp:project: my-project-12345
  environmentVariables:
    GOOGLE_PROJECT: my-project-12345
    GOOGLE_CLOUD_PROJECT: my-project-12345
    GOOGLE_OAUTH_ACCESS_TOKEN: ${gcp.login.accessToken}
```

In this example:

* `project` in `gcp-login` is the numeric project number.
  Everything else takes the project ID, such as `my-project-12345`, because some Google Cloud APIs, such as Artifact Registry, reject a project number.
* `pulumiConfig` configures the [Pulumi Google Cloud provider](/registry/packages/gcp/) in any stack that imports the environment.
* `GOOGLE_PROJECT` is read by Discovery scans and Terraform-based tools, and `GOOGLE_CLOUD_PROJECT` by Google Cloud's client libraries.
* `GOOGLE_OAUTH_ACCESS_TOKEN` passes the credentials to the Pulumi Google Cloud provider and Terraform-based tools.

### Using outputs with the gcloud CLI

The `gcloud` CLI reads the project ID (a string identifier, not the numeric project number) and the access token from its own `CLOUDSDK_*` environment variables, which differ from the ones the Pulumi provider uses:

```yaml
values:
  gcp:
    login:
      fn::open::gcp-login:
        project: 123456789
        oidc:
          workloadPoolId: pulumi-esc
          providerId: pulumi-esc
          serviceAccount: pulumi-esc@foo-bar-123456.iam.gserviceaccount.com
  environmentVariables:
    # CLOUDSDK_CORE_PROJECT takes the project ID string (e.g. "my-project-12345"), not the numeric project number
    # See: https://cloud.google.com/sdk/docs/properties#setting_properties_using_environment_variables
    CLOUDSDK_CORE_PROJECT: my-project-12345
    CLOUDSDK_AUTH_ACCESS_TOKEN: ${gcp.login.accessToken}
```

## Schema reference

{{< esc-schema-updated >}}

### Inputs

{{< esc-schema type="provider" name="gcp-login" section="inputs" >}}

{{< notes type="info" >}}
Workload identity pools are global, so leave out `oidc.region` or set it to `global`.
It doesn't set where resources are created.

`oidc.tokenLifetime` can be up to `12h`, but anything over `1h` requires a Google Cloud org policy.
See [Credential lifetime](/docs/esc/guides/configuring-oidc/gcp/#credential-lifetime).

If you encounter authentication errors with Google Cloud OIDC, see the [troubleshooting guide](/docs/esc/guides/configuring-oidc/gcp/#troubleshooting).
{{< /notes >}}

### Outputs

{{< esc-schema type="provider" name="gcp-login" section="outputs" >}}

## Configuring OIDC

To learn how to configure OpenID Connect (OIDC) between Pulumi Cloud and Google Cloud, see the [OpenID Connect integration](/docs/esc/guides/configuring-oidc/gcp/) documentation.
