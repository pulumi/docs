---
title_tag: Project File Reference
meta_desc: Documentation of the settings that are valid for the Pulumi project file.
title: Project file reference
h1: Pulumi project file reference
menu:
    iac:
        name: Project file reference
        parent: iac-concepts-projects
        weight: 1

aliases:
- /docs/reference/pulumi-yaml/
- /docs/reference/project-file/
- /docs/concepts/projects/project-file/
---

Every Pulumi program has a project file, `Pulumi.yaml`, which specifies metadata about your project, such as the project name and language runtime. The project file must begin with a capital `P` and have an extension of either `.yml` or `.yaml`. For more information about Pulumi projects, see the following [Pulumi projects overview](/docs/iac/concepts/projects/).

{{< notes >}}
For Pulumi programs specifically written in Pulumi YAML, the project file not only serves as a configuration and metadata repository but also contains the program's infrastructure definition itself. For instance, `resources`, `variables`, and `outputs` are [top-level properties that define your infrastructure](/docs/iac/languages-sdks/yaml/yaml-language-reference/). To learn more, see [Pulumi YAML](/docs/iac/languages-sdks/yaml/).
{{< /notes >}}

## Attributes

| Name | Required | Description | Options |
| - | - | - | - |
| `name` | required | Name of the project containing alphanumeric characters, hyphens, underscores, and periods. | None |
| `runtime` | required | Installed language runtime of the project: `nodejs`, `python`, `go`, `dotnet`, `java`, `yaml`, `hcl`, or `bun`. | [runtime options](#runtime-options) |
| `description` | optional | A brief description of the project. | None |
| `author` | optional | The author of the project. | None |
| `website` | optional | A URL for the project's website or repository. | None |
| `license` | optional | The license governing this project's usage (e.g. `Apache-2.0`, `MIT`). | None |
| `config` | optional | Project level config (Added in v3.44). | [config options](#config-options) |
| `packages` | optional | Additional packages to be used in the program (Added in v3.157.0). | [packages](#packages-options) |
| `main` | optional | Path to the Pulumi program, relative to the location of `Pulumi.yaml`. The default is the directory containing `Pulumi.yaml`. | None |
| `stackConfigDir` | optional | Config directory location relative to the location of `Pulumi.yaml`. | None |
| `backend` | optional | [Backend](/docs/iac/concepts/state-and-backends/) of the project. | [backend options](#backend-options) |
| `options` | optional | Additional project options. | [options options](#options-options) |
| `template` | optional | Config to be used when creating new stacks in the project. | [template options](#template-options) |
| `plugins` | optional | Override for the plugin selection. Intended for use in developing Pulumi plugins. | [plugins options](#plugins-options) |
| `requiredPulumiVersion` | optional | The version range of the Pulumi CLI this project requires. | [requiredPulumiVersion options](#requiredpulumiversion-options) |

### About `main`

For all languages, `main` can point to a directory to have Pulumi load the program from that directory instead of the directory containing `Pulumi.yaml`.

Some languages also support using `main` to point to a specific file to change what the runtime considers the program entrypoint.

- For Node.js projects, `main` can point to a `.ts` or `.js` file and behaves similarly to setting the `main` attribute in `package.json`. When the `main` property is set in `Pulumi.yaml`, it may be omitted from `package.json` (and vice-versa). When it exists in both `Pulumi.yaml` and `package.json`, the value in `Pulumi.yaml` takes precedence.

- For Python projects, `main` can point to a module file (e.g., `example.py`) and the file will be passed to `python`.

- For .NET projects, `main` can point to a .NET project file (e.g., `example.csproj`) and the file will be passed to `dotnet run`.

- For YAML projects, `main` can point to another YAML file (it must be named `Main.yaml` but it can be in a sub-folder of the project folder) containing the `variables`, `resources`, and `output` properties. The `config` property can exist in either the `Pulumi.yaml` or the referenced file.

For all other languages, the actual filename is ignored, and the system behaves as though `main` referred to the file's containing directory.

### `runtime` options

The runtime attribute has an additional property called `options` where you can further specify runtime configuration.

| Name | Use case | Description |
| - | - | - |
| `typescript` | Only applies to the `nodejs` runtime | Boolean indicating whether to use `ts-node` or not. |
| `tsconfig` | Only applies to the `nodejs` runtime | Path to a custom `tsconfig.json` file. |
| `nodeargs` | Only applies to the `nodejs` runtime | Arguments to pass to `node`. |
| `packagemanager` | Only applies to the `nodejs` runtime | Package manager to use for installing dependencies, `npm`, `pnpm`, `yarn`, or `bun`. When unset, the package manager is auto-detected from lockfiles in the project directory, falling back to `npm` if none are found. |
| `buildTarget` | Only applies to the `go` runtime | Path to save the compiled go binary to. |
| `binary` | applies to the `go`, `dotnet`, and `java` runtimes | Path to a pre-built executable. |
| `toolchain` | Only applies to the `python` runtime | Toolchain to use for managing virtual environments, `pip`, `poetry`, or `uv`. When unset, the toolchain is auto-detected from lockfiles in the project directory (e.g. `uv.lock` or `poetry.lock`), falling back to `pip` if none are found. |
| `virtualenv` | Only applies to the `python` runtime with the `pip` or `uv` toolchain. | Virtual environment path. |
| `typechecker` | Only applies to the `python` runtime | Type checker library to use. |
| `compiler` | Only applies to the `yaml` runtime | Executable and arguments issued to standard out. |

#### About `nodeargs`

Arguments specified here are passed to `node` when running the Pulumi program. For example, `nodeargs: "--trace-warnings"` will result in `node` being invoked as `node --trace-warnings`.

#### About `buildTarget`

- For Go
  - If specified, Go sources in `$CWD` will be compiled with `go build` to the specified path before being run.
  - If unspecified, Go sources in `$CWD` will be compiled with `go build` to a temporary executable that is deleted after running.
  - Cannot be specified with the `binary` runtime option.

#### About `binary`

- For Go, cannot be specified with the `buildTarget` runtime option.
- For .NET, if not specified, a .NET project in `$CWD` will be invoked with `dotnet run`.
- For Java, see [Pre-built JAR files](/docs/iac/languages-sdks/java/#pre-built-jar-files) to build the JAR.

#### About `virtualenv`

New Python projects created with `pulumi new` have this option set by default. If not specified, Pulumi invokes the `python3` command it finds on `$PATH` (falling back to `python`) to run the Python program. To use a virtual environment without the `virtualenv` option, run `pulumi` commands (such as `pulumi up`) from an activated virtual environment shell. Or, if using a tool like [Pipenv](https://github.com/pypa/pipenv), prefix `pulumi` commands with `pipenv run pulumi ...`.

#### About `typechecker`

This option can be set to `mypy`, `pyright`, `pyrefly`, or `ty`. (For additional type checkers, file an issue at [https://github.com/pulumi/pulumi/issues](https://github.com/pulumi/pulumi/issues).) If set, Pulumi invokes the given type checker to check the Python code before running the Pulumi program.

### `packages` options

`packages` is a map of package names to either `package add` arguments or structured package declarations. It specifies the packages that the program uses. The command `pulumi install` installs these packages and generates the corresponding SDKs for them.

#### How packages get here

You rarely write this section by hand. When you run [`pulumi package add`](/docs/iac/cli/commands/pulumi_package_add/), Pulumi generates a [local SDK](/docs/iac/guides/building-extending/packages/local-sdks/) for the package in your program's language and records the package here. That covers packages that don't publish an SDK to a language package manager, such as:

- [Terraform and OpenTofu providers](/docs/iac/concepts/providers/any-terraform-provider/) consumed through the Any Terraform Provider
- [Terraform modules](/docs/integrations/terraform/modules/)
- [Components shared from a Git repository or a local directory](/docs/iac/guides/building-extending/packages/source-based-plugin/#distribution)

Packages that do publish an SDK, such as `@pulumi/aws` on npm or `pulumi-aws` on PyPI, are installed with your language's package manager and don't appear here. For more on the difference, see [Consuming packages](/docs/iac/concepts/packages/#consuming-packages).

Commit `Pulumi.yaml` to source control. When a teammate or CI job checks out the project, [`pulumi install`](/docs/iac/cli/commands/pulumi_install/) reads this section and regenerates each local SDK, so everyone builds against the same package versions. To upgrade a package, re-run `pulumi package add` with the new version. See [Updating local SDKs](/docs/iac/guides/building-extending/packages/local-sdks/#updating-local-sdks).

#### String shorthand

Each package value can be a plain string in the same format as the argument to `pulumi package add`, for example `"aws@6.0.0"`. The string is split on `@` into a source and optional version. `pulumi package add` writes this form whenever a package needs no parameters (unless every existing entry already uses the structured form), as with a component added from a Git repository or a local directory:

```yaml
packages:
  # Added with: pulumi package add https://github.com/my-org/static-page@v1.0.0
  static-page: https://github.com/my-org/static-page@v1.0.0
  # Added with: pulumi package add ./components/networking
  networking: ./components/networking
```

#### Structured declarations

A package value can also be an object with the following properties:

| Property | Type | Required | Expression | Description |
| - | - | - | - | - |
| `source` | string | Yes | No | The source of the package. Can be a path to a local plugin, a URL to a Git repository, or a Pulumi plugin name. |
| `version` | string | No | No | The version of the package. |
| `parameters` | List<string> | No | No | A list of parameters for the `source` package. |
| `checksums` | Map<string, string> | No | No | A map of `os-arch` keys (e.g., `linux-x64`) to checksums used to validate downloaded plugins. |
| `pluginDownloadURL` | string | No | No | The server to download the plugin from, if a custom download location is needed. |

`pulumi package add` writes the structured form when a package takes parameters. For example, this is how a Terraform provider looks after `pulumi package add terraform-provider hashicorp/random 3.7.1`:

```yaml
packages:
  random:
    source: terraform-provider
    version: 1.4.0  # Version of Pulumi's terraform-provider package
    parameters:
      - hashicorp/random
      - 3.7.1  # Version of the hashicorp/random Terraform provider
```

The entry has two versions because two things are versioned independently. See [Specifying a version](/docs/iac/concepts/providers/any-terraform-provider/#specifying-a-version).

A Terraform module added with `pulumi package add hcl module terraform-aws-modules/s3-bucket/aws 4.1.2` is recorded the same way, with the module address and version as parameters:

```yaml
packages:
  s3-bucket:
    source: hcl
    version: 0.13.0
    parameters:
      - module
      - terraform-aws-modules/s3-bucket/aws
      - 4.1.2
```

### `config` options

{{% notes %}}
This is the project-level `config` schema parsed by the Pulumi engine. It applies to programs in every language — TypeScript, JavaScript, Python, Go, .NET, Java, and YAML — including the `config` block of a Pulumi YAML program. See the [Pulumi YAML reference](/docs/iac/languages-sdks/yaml/yaml-language-reference/#config) for a YAML-flavored example.
{{% /notes %}}

`config` is a map of config property keys to either values or structured declarations.

Non-object values can be set directly. Anything more complex must be defined using the structured schema declaration or the nested value declaration, both shown below.

#### Values

| Name | Required | Description |
| - | - | - |
| `value` | required | The value of this configuration property. |

#### Schemas

Schemas are only valid for project property keys. For setting the value of a provider configuration either use a direct value, or the nested value declaration shown above.

| Name | Required | Description |
| - | - | - |
| `type` | optional | The type of this config property, either `string`, `boolean`, `integer`, `array`, or `object`. When omitted, the CLI doesn't check the value's type. A property with neither `type` nor `default` must be set in every stack. |
| `description` | optional | A description for this config property. |
| `secret` | optional | True if this config property should be a secure secret value. When `type` is also set, each stack must provide an encrypted value: a plaintext value fails validation, and so does falling back to `default`. |
| `default` | optional | The default value for this config property, must match the given type. |
| `items` | required if `type` is `array` | A nested structured declaration of the type of the items in the array. |

### `backend` options

| Name | Required | Description |
| - | - | - |
| `url` | optional | URL is optional field to explicitly set backend url. |

### `options` options

| Name | Required | Description |
| - | - | - |
| `refresh` | optional | Set to `always` to refresh the state before performing a Pulumi operation. |

### `template` options

| Name | Required | Description |
| - | - | - |
| `displayName` | optional | A user-friendly name for the template. This should follow `Title Case` format and be succinct. This field is only supported by Pulumi CLI >= 3.95. |
| `description` | optional | Description of the template. |
| `quickstart` | optional | Text to display after the template is instantiated — for example, after `pulumi new` generates a new project. Use this field to surface follow-up instructions specific to the template, such as required environment variables, dependency installation steps, or links to getting-started guides. |
| `important` | optional | Boolean indicating whether the template is important and should be listed by default. |
| `config` | optional | Config to request when using this template with `pulumi new`. |
| `metadata` | optional | A map of user-defined tags to attach to the template. The Pulumi Cloud [New Project Wizard](/docs/idp/concepts/new-project-wizard/) recognizes a `cloud` key for filtering templates by target cloud — see [Organization templates](/docs/idp/concepts/organization-templates/#new-project-wizard-cloud-filter) for accepted values. This field is only supported by Pulumi CLI >= 3.95. |

#### `config`

| Name | Required | Description |
| - | - | - |
| `description` | optional | Description of the config. |
| `default` | optional | Default value of the config. |
| `secret` | optional | Boolean indicating if the configuration is labeled as a secret. |

### `plugins` options

Use this option to link to local plugin binaries. This option is intended for use in developing Pulumi plugins.

| Name | Required | Description |
| - | - | - |
| `providers` | optional | List of provider plugins. |
| `analyzers` | optional | List of policy plugins. |
| `languages` | optional | List of language plugins. |

#### Options for `providers`, `analyzers`, and `languages`

| Name | Required | Description |
| - | - | - |
| `name` | required | Name of the plugin. |
| `path` | required | Path to the plugin folder. |
| `version` | optional | Version of the plugin, if not set, will match any version the engine requests. |

### `requiredPulumiVersion` option

This option specifies the version range of the Pulumi CLI that this project requires. The format follows the syntax of [semantic version ranges](https://pkg.go.dev/github.com/blang/semver#ParseRange). This option is useful when your program requires a newer feature and you want to ensure the program isn't run with a CLI that is too old.

Examples:
- `">=3.0.0"` - requires Pulumi CLI version 3.0.0 or later
- `"!3.1.2"` - any version except 3.1.2
- `">=3.5.0 !3.7.7"` - version 3.5.0 or later, but not exactly 3.7.7 (ranges are AND-ed together by concatenating with spaces)
- `"<3.4.0 || >3.8.0"` - version less than 3.4.0 or greater than 3.8.0 (ranges can be OR-ed with the `||` operator)

### Deprecated attributes

| Name | Required | Description |
| - | - | - |
| `config` (as a string) | optional | Config directory relative to the location of `Pulumi.yaml`. Superseded by [`stackConfigDir`](#attributes). |

This deprecated form is the string value of `config`, not the project-level config map documented in [`config` options](#config-options). A string `config` names a directory; use `stackConfigDir` instead. A map `config` declares project configuration and is not deprecated.

## Example project files

### Example project file with only required attributes

```yaml
name: minimal-project
runtime: nodejs
```

### Example project file with all possible attributes

```yaml
name: full-project
runtime:
  name: yaml
  options:
    compiler: cue export
description: An example project with all attributes
author: Your Name
website: https://example.com
license: Apache-2.0
packages:
  static-page: https://github.com/my-org/static-page@v1.0.0
  random:
    source: terraform-provider
    version: 1.4.0
    parameters:
      - hashicorp/random
      - 3.7.1
    pluginDownloadURL: https://plugins.example.com/
main: example-project/
stackConfigDir: config/
backend:
  url: https://pulumi.example.com
options:
  refresh: always
template:
  displayName: Example Template
  description: An example template
  quickstart: Run npm install to install dependencies, then pulumi up to deploy.
  important: false
  config:
    aws:region:
      description: The AWS region to deploy into
      default: us-east-1
      secret: true
  metadata:
    cloud: aws
plugins:
  providers:
    - name: aws
      path: ../../bin
  languages:
    - name: yaml
      path: ../../../pulumi-yaml/bin
      version: 1.2.3
requiredPulumiVersion: ">=3.0.0"
```
