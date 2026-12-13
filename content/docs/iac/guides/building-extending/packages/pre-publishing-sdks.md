---
title_tag: "Pre-publishing Pulumi package SDKs"
meta_desc: Generate a Pulumi package SDK ahead of time and publish it to a package registry, so consumers install it like any other dependency.
title: Pre-publishing SDKs
h1: Pre-publishing package SDKs
menu:
  iac:
    name: Pre-publishing SDKs
    parent: iac-guides-packages
    weight: 25
---

Most Pulumi programs use a package through its SDK, such as a provider SDK installed from npm or PyPI.
For a package without a published SDK, such as your own component or provider, a Terraform provider used through [Any Terraform Provider](/docs/iac/concepts/providers/any-terraform-provider/), or a [Terraform module](/docs/integrations/terraform/modules/), [`pulumi package add`](/docs/iac/cli/commands/pulumi_package_add/) generates a [local SDK](/docs/iac/guides/building-extending/packages/local-sdks/) in your project by default.
You can also pre-publish these SDKs: generate each SDK ahead of time and publish it to a package registry, so consumers install it with their package manager, for example `npm install @my-org/dns`.

{{% notes type="info" %}}
Pulumi YAML and Pulumi HCL programs don't use language SDKs, so there's nothing to pre-publish for them.
They use a package directly: `pulumi package add` records it in the `packages` section of `Pulumi.yaml`, as described in [How local SDK versions are tracked](/docs/iac/guides/building-extending/packages/local-sdks/#how-local-sdk-versions-are-tracked).
{{% /notes %}}

This guide applies to every kind of package:

- A [source-based plugin package](/docs/iac/guides/building-extending/packages/source-based-plugin/), such as a component package distributed from a Git repository.
- An [executable plugin package](/docs/iac/guides/building-extending/packages/executable-plugin/), such as a provider distributed as a plugin executable.
- A Terraform or OpenTofu provider used through Any Terraform Provider.
- A Terraform module used through the Any HCL Module package.

Pre-publishing a package's SDKs takes three steps, each covered below:

1. [Generate the SDK](#generate-the-sdk) for each language your consumers use, with `pulumi package gen-sdk`. If the default package names aren't yours to publish under, [set package names](#set-package-names) in the package's schema first.
1. [Build and publish](#build-and-publish) each SDK with that language's usual tools.
1. Consumers [install the SDK](#consume-a-pre-published-sdk) with their package manager, and the Pulumi CLI downloads the package's plugin the first time they run `pulumi preview` or `pulumi up`.

## Why pre-publish

A local SDK lives in your project, so you either commit it to version control or regenerate it every time the repository is cloned, including on every CI run.
Pre-publishing avoids both: the SDK is generated once per release, and projects install it like any other dependency.

This requires a release pipeline that builds and publishes the SDK, and, for an internal package, a private package feed.
You only need to publish the languages your consumers use.
To compare distributing a component as a Pulumi package with distributing it as a native language package, see [Packaging components](/docs/iac/guides/building-extending/components/packaging-components/).

## Generate the SDK

`pulumi package gen-sdk` takes the same package source as `pulumi package add`.
Without `--language`, it generates an SDK for every supported language.
To generate only the languages your consumers use, run it once per language with `--language`, as the examples below do.
Each SDK is written to its own directory under `sdk/`.

### Source-based plugin package

The default package names come from the repository's owner, for example `@my-org/<package-name>` on npm.
To use other names, or to publish a Go SDK, [set package names](#set-package-names) first.

Generate from the package's Git repository at a release tag:

{{< chooser language "typescript,python,go,csharp,java" >}}

{{% choosable language typescript %}}

```bash
pulumi package gen-sdk github.com/my-org/my-components@v1.2.0 --language nodejs --out sdk
```

{{% /choosable %}}

{{% choosable language python %}}

```bash
pulumi package gen-sdk github.com/my-org/my-components@v1.2.0 --language python --out sdk
```

{{% /choosable %}}

{{% choosable language go %}}

```bash
pulumi package gen-sdk github.com/my-org/my-components@v1.2.0 --language go --out sdk
```

{{% /choosable %}}

{{% choosable language csharp %}}

```bash
pulumi package gen-sdk github.com/my-org/my-components@v1.2.0 --language dotnet --out sdk
```

{{% /choosable %}}

{{% choosable language java %}}

```bash
pulumi package gen-sdk github.com/my-org/my-components@v1.2.0 --language java --out sdk
```

{{% /choosable %}}

{{< /chooser >}}

The SDK records the download location `git://github.com/my-org/my-components`.
Its version is the one the component reports, if it reports one: the `version` in `package.json` for a TypeScript component, or the `version` passed to `component_provider_host` for a Python component.
Otherwise it comes from the tag.
Make sure it matches the tag, or set it with `gen-sdk --version 1.2.0`.

{{% notes type="warning" %}}
A Python component that doesn't pass `version` to `component_provider_host` reports version `0.0.0`, so its SDK records `0.0.0` even when you generate from a tag.
Consumers' CLIs treat `0.0.0` for a `git://` package as the latest commit on the default branch, so their programs run whatever is on that branch.
Pass `version` to `component_provider_host`, or generate with `gen-sdk --version`.
{{% /notes %}}

{{% notes type="warning" %}}
Use the Git URL even when you have the repository checked out locally.
From a local path such as `.`, the SDK records no download location, so consumers can't download the package.
Generating from a `schema.json` that `pulumi package get-schema` wrote from the Git URL, as in [Set package names](#set-package-names), is fine: the schema keeps the `git://` location.
{{% /notes %}}

If the package lives in a subdirectory of the repository, include the path: `github.com/my-org/my-components/path/to/package@v1.2.0`.
Tag the repository with `v`-prefixed semantic versions; a commit hash also works, but produces a version such as `0.0.0-x1a2b3c4d5e6f`.

### Executable plugin package

Before you generate, make sure you set:

- `pluginDownloadURL` to where you host the provider's release archives, for example `github://api.github.com/my-org`. See [`pluginDownloadURL`](/docs/iac/guides/building-extending/packages/executable-plugin/#plugindownloadurl) for the supported forms.
- The release version, either as `version` in the schema or with `gen-sdk --version`, and `respectSchemaVersion: true` in the `language` section for each language you publish. Without `respectSchemaVersion`, the TypeScript SDK gets a `${VERSION}` placeholder and the Python SDK gets version `0.0.0`, so consumers' CLIs ask for a plugin version that doesn't exist.

To publish under your own names, set them in the same `language` section, using the keys in [Set package names](#set-package-names).

Then generate from your provider's schema:

{{< chooser language "typescript,python,go,csharp,java" >}}

{{% choosable language typescript %}}

```bash
pulumi package gen-sdk ./bin/pulumi-resource-my-provider --language nodejs --out sdk
```

{{% /choosable %}}

{{% choosable language python %}}

```bash
pulumi package gen-sdk ./bin/pulumi-resource-my-provider --language python --out sdk
```

{{% /choosable %}}

{{% choosable language go %}}

```bash
pulumi package gen-sdk ./bin/pulumi-resource-my-provider --language go --out sdk
```

{{% /choosable %}}

{{% choosable language csharp %}}

```bash
pulumi package gen-sdk ./bin/pulumi-resource-my-provider --language dotnet --out sdk
```

{{% /choosable %}}

{{% choosable language java %}}

```bash
pulumi package gen-sdk ./bin/pulumi-resource-my-provider --language java --out sdk
```

{{% /choosable %}}

{{< /chooser >}}

### Any Terraform Provider

Its default names are Pulumi's own, such as `@pulumi/dns` and a Go module path in Pulumi's repository, so you can't publish an SDK generated straight from the provider.
The package source is the Terraform provider's registry address and version, passed after `--`.
Write the schema to a file:

```bash
pulumi package get-schema terraform-provider -- hashicorp/dns 3.4.3 > schema.json
```

Then [set package names](#set-package-names) in `schema.json` and generate each SDK from the file.
The SDK records the parameterization, so it loads exactly this provider and version.

### Terraform module

Its default names are Pulumi's own, such as `@pulumi/label-null`, so you can't publish an SDK generated straight from the module.
The package source is the module source and version, passed after `--`.
Write the schema to a file:

```bash
pulumi package get-schema hcl -- module cloudposse/label/null 0.25.0 > schema.json
```

Then [set package names](#set-package-names) in `schema.json` and generate each SDK from the file.
The SDK records the parameterization, so it loads exactly this module and version.

### Set package names

You can't publish under a generated SDK's default names in these cases:

- Any Terraform Provider and Terraform module SDKs default to Pulumi's own package names, such as `@pulumi/dns`.
- A Go SDK's default module path rarely matches the repository you publish it from; for a Terraform module, it's a placeholder under `example.com`.

For an executable plugin package, set the names in the schema your provider returns.
For any other package, first write the schema to a file, using the package source shown for its type above:

```bash
pulumi package get-schema terraform-provider -- hashicorp/dns 3.4.3 > schema.json
```

Then add the key for each language you publish to the `language` section of the schema, and generate from the file:

{{< chooser language "typescript,python,go,csharp,java" >}}

{{% choosable language typescript %}}

```json
{
  "language": {
    "nodejs": {
      "packageName": "@my-org/dns"
    }
  }
}
```

`packageName` sets the npm package name.

```bash
pulumi package gen-sdk ./schema.json --language nodejs --out sdk
```

{{% /choosable %}}

{{% choosable language python %}}

```json
{
  "language": {
    "python": {
      "packageName": "my_org_dns"
    }
  }
}
```

`packageName` sets the distribution and import name.

```bash
pulumi package gen-sdk ./schema.json --language python --out sdk
```

{{% /choosable %}}

{{% choosable language go %}}

```json
{
  "language": {
    "go": {
      "importBasePath": "github.com/my-org/pulumi-dns/sdk/go/v3/dns"
    }
  }
}
```

`importBasePath` sets the import path. Unless you set `modulePath`, the Go module path is this path without its last element.

```bash
pulumi package gen-sdk ./schema.json --language go --out sdk
```

{{% /choosable %}}

{{% choosable language csharp %}}

```json
{
  "language": {
    "csharp": {
      "rootNamespace": "MyOrg"
    }
  }
}
```

`rootNamespace` sets the namespace and the NuGet package ID prefix, for example `MyOrg.Dns`.

```bash
pulumi package gen-sdk ./schema.json --language dotnet --out sdk
```

{{% /choosable %}}

{{% choosable language java %}}

```json
{
  "language": {
    "java": {
      "basePackage": "com.myorg"
    }
  }
}
```

`basePackage` sets the Maven group ID and the Java package.

```bash
pulumi package gen-sdk ./schema.json --language java --out sdk
```

{{% /choosable %}}

{{< /chooser >}}

For Go, a major version of 2 or higher must be the last element of the module path, as in `github.com/my-org/pulumi-dns/sdk/go/v3`.
Java takes its version from the `PACKAGE_VERSION` environment variable at build time.
See the [schema reference](/docs/iac/guides/building-extending/packages/schema/) for the other language settings.

## Build and publish

Build the SDK and publish it with that language's usual tools.
Run these steps in CI on every release tag, so the published SDKs always match the plugin version they point to.

{{< chooser language "typescript,python,go,csharp,java" >}}

{{% choosable language typescript %}}

The generated SDK is TypeScript source.
Compile it, then publish the compiled `bin/` directory:

```bash
cd sdk/nodejs
npm install
npm run build
cp package.json bin/
npm publish bin/
```

Run `npm pack --dry-run` in `bin/` to check what will be published.
For a private registry such as GitHub Packages or AWS CodeArtifact, configure the registry URL and credentials in `.npmrc` first.

{{% /choosable %}}

{{% choosable language python %}}

Build a wheel and upload it:

```bash
cd sdk/python
python -m build
twine upload dist/*
```

For a private index, pass `--repository-url` to `twine upload`.

{{% /choosable %}}

{{% choosable language go %}}

A Go SDK is published by committing it to the Git repository at its module path and pushing a tag.
Before you commit, check the generated module:

1. Make sure `go.mod` declares the module path from your `importBasePath` (the path without its last element). `gen-sdk` writes `go.mod` only for Any Terraform Provider and Terraform module SDKs. For a source-based or executable plugin package, create it:

    ```bash
    cd sdk/go
    go mod init github.com/my-org/pulumi-dns/sdk/go/v3
    ```

1. Update the Pulumi SDK dependency and tidy the module:

    ```bash
    go get github.com/pulumi/pulumi/sdk/v3@latest
    go mod tidy
    go build ./...
    ```

Commit the SDK and tag the release.
Because the module lives in a subdirectory, its tag is prefixed with that directory:

```bash
git tag sdk/go/v3.4.3
git push origin sdk/go/v3.4.3
```

{{% /choosable %}}

{{% choosable language csharp %}}

Build the SDK, then pack it without rebuilding and push it to your feed:

```bash
cd sdk/dotnet
dotnet build -c Release
dotnet pack -c Release --no-build -o out
dotnet nuget push out/*.nupkg --source <feed-url> --api-key <key>
```

{{% /choosable %}}

{{% choosable language java %}}

By default, the generated Gradle build publishes to Maven Central through Sonatype's staging repository, which most other Maven repositories don't have.
To publish to a private repository, such as GitHub Packages, AWS CodeArtifact, or an internal feed, set `buildFiles` to `gradle` in the `java` section of the schema before you generate:

```json
{
  "language": {
    "java": {
      "basePackage": "com.myorg",
      "buildFiles": "gradle"
    }
  }
}
```

That build publishes to the repository in `PUBLISH_REPO_URL`:

```bash
cd sdk/java
export PACKAGE_VERSION=3.4.3
export PUBLISH_REPO_URL=https://maven.pkg.github.com/my-org/pulumi-dns
export PUBLISH_REPO_USERNAME=<username> PUBLISH_REPO_PASSWORD=<token>
gradle publish
```

For GitHub Packages, the password is a token with the `write:packages` scope.
To sign the artifacts, also set `SIGNING_KEY` and `SIGNING_PASSWORD`.

To publish to Maven Central, keep the default build, and set your Sonatype credentials and signing key:

```bash
cd sdk/java
export PACKAGE_VERSION=3.4.3
export PUBLISH_REPO_USERNAME=<username> PUBLISH_REPO_PASSWORD=<password>
export SIGNING_KEY=<armored-gpg-key> SIGNING_PASSWORD=<passphrase>
gradle publishToSonatype closeAndReleaseSonatypeStagingRepository
```

In both cases, `PACKAGE_VERSION` sets the artifact version and the plugin version the SDK asks for, so set it to your package's release version.

{{% /choosable %}}

{{< /chooser >}}

If your package is on GitHub, the [`pulumi/pulumi-package-publisher`](https://github.com/pulumi/pulumi-package-publisher) action publishes the npm, PyPI, NuGet, and Maven SDKs in one step.
You still push the Go module tag yourself.

## Consume a pre-published SDK

Consumers install the SDK with their package manager:

{{< chooser language "typescript,python,go,csharp,java" >}}

{{% choosable language typescript %}}

```bash
npm install @my-org/dns
```

{{% /choosable %}}

{{% choosable language python %}}

```bash
pip install my_org_dns
```

{{% /choosable %}}

{{% choosable language go %}}

```bash
go get github.com/my-org/pulumi-dns/sdk/go/v3
```

{{% /choosable %}}

{{% choosable language csharp %}}

```bash
dotnet add package MyOrg.Dns
```

{{% /choosable %}}

{{% choosable language java %}}

Add the dependency to `build.gradle`:

```groovy
implementation "com.myorg:dns:3.4.3"
```

For a private repository, also add it to `repositories` in `build.gradle`, with credentials if it needs them.

{{% /choosable %}}

{{< /chooser >}}

The first `pulumi preview` or `pulumi up` downloads the plugin the SDK names.
There's no `pulumi package add` step and no `packages` entry in `Pulumi.yaml`.

A source-based plugin package runs from source, so consumers still need the runtime for the language it's written in, such as Node.js for a TypeScript component.

## How a published SDK finds its plugin

Every generated SDK carries a small piece of metadata that names the plugin it needs: the plugin's name and version, where to download it from, and, for a [parameterized package](/docs/iac/concepts/providers/#installing-a-parameterized-provider-via-pulumi-package-add), the parameters that tell the plugin what to load.
Parameterized packages include Any Terraform Provider, Terraform modules, Azure Native SDKs for a specific API version, and Kubernetes SDKs for custom resource definitions.
In every language, the generated code passes this to the Pulumi engine when the program registers resources.

When a consumer runs `pulumi preview` or `pulumi up`, the Pulumi CLI reads that metadata and downloads the plugin if it isn't already installed.
Consumers don't need to install plugins themselves and don't list the package in `Pulumi.yaml`.

| Package type | Plugin downloaded at run time | Download location recorded in the SDK |
|---|---|---|
| Source-based plugin package | The package's source, which the CLI then runs | `git://<host>/<org>/<repo>[/<path>]` |
| Executable plugin package | The provider executable | `pluginDownloadURL` in the schema, for example `github://api.github.com/<org>` |
| Any Terraform Provider | `terraform-provider`, which loads the Terraform provider | Pulumi's default plugin host |
| Terraform module | `hcl`, which loads the module | Pulumi's default plugin host |

Two settings in this metadata decide whether consumers get the right plugin:

- **The download location.** Without it, the CLI can't find a source-based package or a third-party provider's executable.
- **The version.** If it's missing, consumers' CLIs ask for version `0.0.0`. For an executable plugin package, the download fails. For a source-based plugin package, the download succeeds but takes the latest commit on the default branch, so consumers run whatever is there instead of the release they installed.

[Generate the SDK](#generate-the-sdk) covers setting both for each package type.

## Private plugin sources

When the plugin comes from a private Git repository or private release assets, every machine that downloads it needs credentials: the machine that runs `pulumi package get-schema` and `gen-sdk`, and every consumer's machine and CI job that runs `pulumi preview` or `pulumi up`.
The Pulumi CLI reads them from environment variables.
Credentials for your package registries (npm, PyPI, and so on) are separate; configure them as you would for any private package.

Source-based plugin packages download from `git://` locations, and executable plugin packages from `github://`, `gitlab://`, or `https://` locations.

| Download location | Host | Credentials |
|---|---|---|
| `git://` | GitHub | `GITHUB_TOKEN` |
| `git://` | GitLab | `GITLAB_TOKEN` |
| `git://` | Azure DevOps | `AZURE_DEV_OPS_TOKEN` |
| `git://` | Bitbucket | `BITBUCKET_TOKEN` |
| `git://` | Any | `GENERIC_VCS_TOKEN`, or `GIT_USERNAME` and `GIT_PASSWORD` |
| `github://` | GitHub | `GITHUB_TOKEN` |
| `gitlab://` | GitLab | `GITLAB_TOKEN` |
| `https://` | Any | Only credentials embedded in the URL |

For `git://`, SSH keys also work when your Git configuration rewrites HTTPS URLs to SSH with `url.<base>.insteadOf`.

For `https://`, the CLI sends credentials included in the URL, such as `https://<user>:<token>@plugins.example.com/`.
The URL is recorded in every published SDK, though, so anyone who installs the SDK can read the credentials.
Use a read-only token that you can revoke, or host the archives where consumers can reach them without credentials, such as on an internal network.

The token only needs read access to the repository.
In GitHub Actions, the workflow's `GITHUB_TOKEN` can read only the repository the workflow runs in, so use a token that can read the plugin's repository.

Without credentials, a source-based package download fails with `401: "Repository not found."`, which doesn't mention credentials.
A provider download from a private GitHub release fails with a 404 and a suggestion to set `GITHUB_TOKEN`.

## Next steps

- [Publishing to the Pulumi Registry](/docs/iac/guides/building-extending/packages/publishing-packages/) to list your package on the public Pulumi Registry.
- [Publishing components from GitHub Actions](/docs/idp/guides/publishing-from-github-actions/) to publish to your organization's Pulumi IDP Private Registry.
- [Local SDKs](/docs/iac/guides/building-extending/packages/local-sdks/) to generate SDKs on the consumer's machine instead.
