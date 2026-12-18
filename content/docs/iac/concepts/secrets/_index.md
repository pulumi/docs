---
title_tag: "Secrets Handling | Pulumi Concepts"
meta_desc: This page provides an overview of how Pulumi manages sensitive configuration data using secrets.
title: Secrets handling
h1: Secrets handling
menu:
    iac:
        name: Secrets handling
        parent: iac-concepts
        weight: 80
        identifier: iac-concepts-secrets
aliases:
- /docs/intro/concepts/secrets/
- /docs/concepts/secrets/
- /secrets/
---

A Pulumi stack can hold secrets in two places:

- **State**: the record of every resource's inputs and outputs, and the stack's outputs. Pulumi stores state in Pulumi Cloud or in a [DIY backend](/docs/iac/concepts/state-and-backends/).
- **Stack configuration**: the stack's `Pulumi.<stack-name>.yaml` file, when you set secrets with `pulumi config set --secret`. Secrets you keep in [Pulumi ESC](#managing-secrets-with-pulumi-esc-environments) instead don't appear in this file.

Most values in state and configuration are plain text, such as resource names, computed URLs, and resource IDs. Pulumi encrypts the values that are marked secret, such as database passwords and API tokens, before it saves them to either place, so they're never stored in plain text.

{{% notes %}}
Cloud credentials that providers read from your environment, such as environment variables or a credentials file, stay on the machine running the CLI and aren't stored in state.
Provider configuration you set in stack configuration or pass to a provider resource is different: Pulumi saves it in state as the provider's inputs, so that operations like `pulumi destroy` can run without your program.
If that configuration includes credentials, they're stored in state, and they're encrypted only if they're marked secret.
A credential is marked secret if the provider declares it secret, or if you set it with `pulumi config set --secret` or pass it to a provider resource as a secret.
{{% /notes %}}

{{< pulumi-cloud >}}
The secrets on this page live inside a single stack's encrypted state. If the same
database password or API token needs to reach multiple stacks, projects, or teams,
[Pulumi ESC](/docs/esc/) centralizes it in one environment with access control and an
audit trail, instead of copying it into each stack's config. See
[managing secrets with Pulumi ESC environments](#managing-secrets-with-pulumi-esc-environments)
below for how the two work together.
{{< /pulumi-cloud >}}

## How Pulumi encrypts secrets

Pulumi encrypts a secret value at the point it would otherwise be saved:

- **Configuration**: `pulumi config set --secret` encrypts the value before writing it to `Pulumi.<stack-name>.yaml`.
- **State**: while an operation such as `pulumi up` runs, Pulumi tracks which values are secret (see [Secrets in state](#secrets-in-state)), and encrypts them each time it saves the stack's state. The CLI decrypts secret values in memory for the program and providers that use them.

The stack's [secrets provider](/docs/iac/concepts/secrets/secrets-providers/) does the encryption and decryption.
By default, that's Pulumi Cloud: it holds a separate encryption key for each stack, and the CLI sends values to Pulumi Cloud to encrypt or decrypt them.

If you store state in a [DIY backend](/docs/iac/concepts/state-and-backends/), the Pulumi Cloud secrets provider isn't available.
DIY stacks use the [`passphrase`](/docs/iac/concepts/secrets/secrets-providers/#passphrase) secrets provider by default, which encrypts secrets with a key derived from a passphrase you supply.
You can also use a key in AWS KMS, Azure Key Vault, Google Cloud KMS, or HashiCorp Vault, with any backend.

## Secrets in state {#secrets-in-state}

State records the inputs and outputs of every resource in the stack, along with the stack's outputs.
Pulumi doesn't inspect values to decide whether they're sensitive: it encrypts the values that are marked secret.

### What Pulumi marks secret automatically

Pulumi marks these values secret without any action from you:

- **Resource outputs that the provider marks secret**, as providers do for many generated passwords, keys, and tokens. Each resource's documentation in the [Pulumi Registry](/registry/) shows which of its properties are secret.
- **Values computed from a secret**, such as a connection string built from a secret password. See [How secrets relate to outputs](#how-secrets-relate-to-outputs).
- **Configuration values your program reads with a secret getter**, such as `requireSecret`. See [Reading secrets in your program](#using-configuration-and-secrets-in-code).

For example, suppose a service needs a signing key stored in AWS Systems Manager Parameter Store.
Generate the key in your program, and it never appears in your configuration.
The `random.RandomPassword` resource marks its `result` output as secret, so Pulumi encrypts it in state, and the parameter's `value`, which comes from it, is encrypted too:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
import * as aws from "@pulumi/aws";
import * as random from "@pulumi/random";

// The provider marks `result` secret, so Pulumi encrypts it in state.
const signingKey = new random.RandomPassword("signing-key", {
    length: 32,
    special: false,
});

const param = new aws.ssm.Parameter("signing-key", {
    type: "SecureString",
    value: signingKey.result, // secret, because it comes from a secret
});
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import pulumi_aws as aws
import pulumi_random as random

# The provider marks `result` secret, so Pulumi encrypts it in state.
signing_key = random.RandomPassword("signing-key",
    length=32,
    special=False)

param = aws.ssm.Parameter("signing-key",
    type="SecureString",
    value=signing_key.result)  # secret, because it comes from a secret
```

{{% /choosable %}}
{{% choosable language go %}}

```go
package main

import (
    "github.com/pulumi/pulumi-aws/sdk/v7/go/aws/ssm"
    "github.com/pulumi/pulumi-random/sdk/v4/go/random"
    "github.com/pulumi/pulumi/sdk/v3/go/pulumi"
)

func main() {
    pulumi.Run(func(ctx *pulumi.Context) error {
        // The provider marks Result secret, so Pulumi encrypts it in state.
        signingKey, err := random.NewRandomPassword(ctx, "signing-key", &random.RandomPasswordArgs{
            Length:  pulumi.Int(32),
            Special: pulumi.Bool(false),
        })
        if err != nil {
            return err
        }

        _, err = ssm.NewParameter(ctx, "signing-key", &ssm.ParameterArgs{
            Type:  pulumi.String("SecureString"),
            Value: signingKey.Result, // secret, because it comes from a secret
        })
        return err
    })
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
using Pulumi;
using Aws = Pulumi.Aws;
using Random = Pulumi.Random;

return await Deployment.RunAsync(() =>
{
    // The provider marks Result secret, so Pulumi encrypts it in state.
    var signingKey = new Random.RandomPassword("signing-key", new()
    {
        Length = 32,
        Special = false,
    });

    var param = new Aws.Ssm.Parameter("signing-key", new()
    {
        Type = "SecureString",
        Value = signingKey.Result, // secret, because it comes from a secret
    });
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java
package myproject;

import com.pulumi.Context;
import com.pulumi.Pulumi;
import com.pulumi.aws.ssm.Parameter;
import com.pulumi.aws.ssm.ParameterArgs;
import com.pulumi.random.RandomPassword;
import com.pulumi.random.RandomPasswordArgs;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        // The provider marks result secret, so Pulumi encrypts it in state.
        var signingKey = new RandomPassword("signing-key", RandomPasswordArgs.builder()
            .length(32)
            .special(false)
            .build());

        var param = new Parameter("signing-key", ParameterArgs.builder()
            .type("SecureString")
            .value(signingKey.result()) // secret, because it comes from a secret
            .build());
    }
}
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
resources:
  # The provider marks `result` secret, so Pulumi encrypts it in state.
  signingKey:
    type: random:RandomPassword
    properties:
      length: 32
      special: false
  signingKeyParam:
    type: aws:ssm:Parameter
    properties:
      type: SecureString
      value: ${signingKey.result} # secret, because it comes from a secret
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
# The provider marks `result` secret, so Pulumi encrypts it in state.
resource "random_password" "signing_key" {
  length  = 32
  special = false
}

resource "aws_ssm_parameter" "signing_key" {
  name  = "signing-key"
  type  = "SecureString"
  value = random_password.signing_key.result # secret, because it comes from a secret
}
```

{{% /choosable %}}

{{< /chooser >}}

### How secrets relate to outputs

Secrets have the same type, `Output<T>`, as unencrypted resource outputs. The difference is that they are marked internally as needing encryption before persisting in the state file. When you combine an existing output that is marked as a secret using `apply` or `Output.all`, the resulting output is also marked as a secret.

An `apply`’s callback is given the plain-text value of the underlying secret. Although Pulumi ensures that the value returned from an `apply` on a secret is also marked as secret, Pulumi cannot guarantee that the `apply` callback itself will not expose the secret value — for instance, by explicitly printing the value to the console or saving it to a file.

An output can be marked secret in any of these ways:

- By reading a secret from configuration using {{< pulumi-config-getsecret >}} or {{< pulumi-config-requiresecret >}}.
- By creating a new secret value with {{< pulumi-secret-new >}}, such as when generating a new random password.
- By marking a resource as having secret properties using [`additionalSecretOutputs`](/docs/iac/concepts/inputs-outputs/).
- By computing a secret value by using [`apply`](/docs/iac/concepts/inputs-outputs/apply/) or {{< pulumi-all >}} with another secret value.

As soon as an output is marked secret, the Pulumi engine encrypts it everywhere it gets stored.

{{% notes type="warning" %}}
Be careful that you do not pass this plain-text value to code that might expose it. Note that when using `apply` or `Output.all`, secrets are decrypted into plain text for use within the callback handler. Your program must treat this value sensitively and pass the plain-text value only to code that you trust.
{{% /notes %}}

### Marking values secret yourself {#creating-secrets-programmatically}

When Pulumi can't tell that a value is sensitive, mark it secret yourself.

#### Explicitly marking resource outputs as secrets

When a provider doesn't mark a sensitive resource output as secret, use the [`additionalSecretOutputs`](/docs/iac/concepts/resources/options/additionalsecretoutputs/) resource option to name it.
Pulumi then encrypts that output in state, along with every value computed from it.

#### Creating secret values

To mark any other value secret, such as one your program computes or fetches, wrap it as a secret:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

Call [`pulumi.secret(value)`](/docs/reference/pkg/nodejs/pulumi/pulumi/functions/secret.html).

{{% /choosable %}}
{{% choosable language python %}}

Call [`Output.secret(value)`](/docs/reference/pkg/python/pulumi/#pulumi.Output.secret).

{{% /choosable %}}
{{% choosable language go %}}

Call `pulumi.ToSecret(value)`.

{{% /choosable %}}
{{% choosable language csharp %}}

Call `Output.CreateSecret(value)`.

{{% /choosable %}}
{{% choosable language java %}}

Call `Output.of(value).asSecret()`.

{{% /choosable %}}
{{% choosable language yaml %}}

Use the `fn::secret` function.

{{% /choosable %}}
{{% choosable language hcl %}}

Call `sensitive(value)`. An `output` block marked `sensitive = true` likewise becomes a secret stack output, and `issensitive(value)` reports whether a value is already marked.

{{% /choosable %}}

{{< /chooser >}}

### Secret stack outputs

A stack output whose value is secret is encrypted in state like any other secret.
[`pulumi stack output`](/docs/iac/cli/commands/pulumi_stack_output/) shows it as `[secret]`:

```bash
$ pulumi stack output
Current stack outputs (2):
    OUTPUT      VALUE
    bucketName  my-bucket
    dbPassword  [secret]
```

Pass `--show-secrets` to see the plain-text value:

```bash
$ pulumi stack output dbPassword --show-secrets
S3cr3t
```

A program that reads the output through a [stack reference](/docs/iac/concepts/stacks/#stackreferences) receives it as a secret.

### The resource ID cannot be made secret

A resource's [physical ID](/docs/iac/concepts/resources/names/#physicalid) — the `id` output property assigned by the provider — is always stored in plain text in the state file and cannot be encrypted. Adding `id` to [`additionalSecretOutputs`](/docs/iac/concepts/resources/options/additionalsecretoutputs/) has no effect other than a warning, because `id` is a special property rather than a regular output.

{{% notes type="warning" %}}
This matters when a resource places a sensitive, generated value in its ID. For example, the `result` of `random.RandomString` is also exposed as the resource's `id`, so the generated string ends up unencrypted in state even if you mark `result` as secret.

To keep a generated secret out of plain-text state, use a resource that exposes the sensitive value only as a normal output. For instance, `random.RandomPassword` returns the generated value in its `result` output, which its provider marks secret, and its `id` isn't the secret, so the value is encrypted everywhere it's stored:

```typescript
const password = new random.RandomPassword("password", {
    length: 16,
});
```

{{% /notes %}}

### Write-only fields

Some providers bridged from Terraform have _write-only fields_: properties, often passwords, that Pulumi sends to the cloud provider but that the cloud provider never returns.
Pulumi stores the value you set as a secret resource input, but because it can't read the value back, it can't detect changes made outside Pulumi.
See [Write-only fields](/docs/iac/concepts/secrets/write-only-fields/).

## Secrets in stack configuration {#secrets}

Unless you keep a stack's secrets in [Pulumi ESC](#managing-secrets-with-pulumi-esc-environments), you store them in the stack's configuration file, `Pulumi.<stack-name>.yaml`, as ciphertext.

### What Pulumi does automatically

- **Refuses to store secret-looking values in plain text.** When a key's name contains a word such as `password`, `secret`, or `token` and its value looks random, `pulumi config set` stops and asks you to rerun it with `--secret` to encrypt the value, or with `--plaintext` to store it as plain text. The check is a heuristic, so use `--secret` for every sensitive value rather than relying on it.
- **Hides secret values in output.** `pulumi config` lists secret values as `[secret]`, and while your program runs, the CLI replaces any secret configuration value that appears in its output with `[secret]`.

### Setting secrets

Pass `--secret` to `pulumi config set` to encrypt a value.
The safest way to supply the value is to leave it off the command line, so it isn't saved in your shell history or changed by your shell.
Pulumi then prompts for it without echoing what you type:

```bash
$ pulumi config set --secret dbPassword
value:
```

You can also pipe the value in, which works for multi-line values such as private keys.
Pulumi strips trailing newlines unless you also pass `--raw`:

```bash
$ pulumi config set --secret tlsKey < tls.key
```

If you pass the value as an argument, wrap it in single quotes, so that your shell passes characters such as `$` and `!` through unchanged:

```bash
$ pulumi config set --secret dbPassword 'S3cr3t$!'
```

Single quotes work this way in bash, zsh, and PowerShell. In bash and zsh they don't work for a value that itself contains a single quote (in PowerShell, double it: `''`); use the prompt or a pipe instead.

`pulumi config` lists the value without revealing it:

```bash
$ pulumi config
KEY                        VALUE
aws:region                 us-west-1
dbPassword                 [secret]
```

### Reading secrets in your program {#using-configuration-and-secrets-in-code}

To access configuration or secret values for your package, project, or component, use the `pulumi.Config` type. This type offers a collection of getters for retrieving configuration values of various types by their key.

For example, assume the following configuration values have been set:

```bash
$ pulumi config set name BroomeLLC               # set a plain-text value
$ pulumi config set --secret dbPassword 'S3cr37'  # set an encrypted secret value
```

To begin, allocate an instance of the `pulumi.Config` object as shown in the code below. Its constructor takes an optional namespace for all configuration keys being read back. Similar rules to the CLI usage apply here, in that if you omit the namespace argument, the current project is used. This is the common case for project configuration but is not what you want for packages and components which need their own isolated configuration.

The remainder of the code example demonstrates how to access these configuration values in your Pulumi program:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
import * as pulumi from "@pulumi/pulumi";

const config = new pulumi.Config();

const name = config.require("name");
const dbPassword = config.requireSecret("dbPassword");
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import pulumi

config = pulumi.Config()

print(config.require('name'))
print(config.require_secret('dbPassword'))
```

{{% /choosable %}}
{{% choosable language go %}}

```go
package main

import (
    "github.com/pulumi/pulumi/sdk/v3/go/pulumi"
    "github.com/pulumi/pulumi/sdk/v3/go/pulumi/config"
)
func main() {
    pulumi.Run(func(ctx *pulumi.Context) error {
        c := config.New(ctx, "")

        name := c.Require("name")
        dbPassword := c.RequireSecret("dbPassword")
        ctx.Export("name", pulumi.String(name))
        ctx.Export("dbPassword", dbPassword)
        return nil
    })
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
using System.Threading.Tasks;
using Pulumi;

class MyStack : Stack
{
    public MyStack()
    {
        var config = new Config();

        var name = config.Require("name");
        var dbPassword = config.RequireSecret("dbPassword");
    }
}
```

{{% /choosable %}}
{{% choosable language java %}}

```java
package myproject;

import com.pulumi.Context;
import com.pulumi.Exports;
import com.pulumi.Pulumi;

public class App {
    public static void main(String[] args) {
        Pulumi.run(App::stack);
    }

    public static void stack(Context ctx) {
        var config = ctx.config();

        var name = config.require("name");
        var dbPassword = config.requireSecret("dbPassword");
    }
}
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
config:
  name:
    type: string
  dbPassword:
    type: string
    secret: true
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
variable "name" {
  type = string
}

variable "dbPassword" {
  type      = string
  sensitive = true
}
```

`var.name` is the plain string `BroomeLLC`. `var.dbPassword` carries its secret marking wherever it flows, so any resource property or stack output it reaches is encrypted in state.

{{% /choosable %}}

{{< /chooser >}}

In this example, we have read back the `name` and `dbPassword` configuration variables programmatically. The `name` is the string `BroomeLLC`, while the `dbPassword` is a secret output value that is encrypted.

Each getter has a secret variant, and most SDKs also have typed variants of both, such as `requireSecretNumber` and `getSecretObject`.
For the full list in your language, see the `Config` reference for [Node.js](/docs/reference/pkg/nodejs/pulumi/pulumi/classes/Config.html), [Python](/docs/reference/pkg/python/pulumi/#pulumi.Config), [Go](https://pkg.go.dev/github.com/pulumi/pulumi/sdk/v3/go/pulumi/config), [.NET](/docs/reference/pkg/dotnet/pulumi/pulumi.config.html), or [Java](/docs/reference/pkg/java/com/pulumi/Config.html).

The getter you use decides whether Pulumi treats the value as a secret, whatever is stored in configuration:

- **A secret getter on a plain-text value** works. Pulumi marks the value secret from then on, so it's encrypted wherever it reaches state.
- **A non-secret getter on a secret value** returns the plain text, without a warning. The CLI still hides the value in your program's output, but Pulumi doesn't mark it secret, so if it reaches state, as a resource input or a stack output, it's stored unencrypted. `pulumi stack output` then shows it without `--show-secrets`.

For example, this program reads the secret `dbPassword` with a non-secret getter and prints it:

{{< chooser language "typescript,python,go,csharp,java" >}}

{{% choosable language typescript %}}

```typescript
import * as pulumi from "@pulumi/pulumi";
const config = new pulumi.Config();
console.log(`Password: ${config.require("dbPassword")}`);
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import pulumi
config = pulumi.Config()
print('Password: {}'.format(config.require('dbPassword')))
```

{{% /choosable %}}
{{% choosable language go %}}

```go
c := config.New(ctx, "")
fmt.Println("Password: "+c.Require("dbPassword"))
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
var config = new Pulumi.Config();
Console.WriteLine($"Password: {config.Require("dbPassword")}");
```

{{% /choosable %}}
{{% choosable language java %}}

```java
var config = ctx.config();
ctx.log().info(String.format("Password: %s", config.require("dbPassword")));
```

{{% /choosable %}}

{{< /chooser >}}

Running this program yields the following result:

```bash
$ pulumi up
Password: [secret]
```

The printed value is hidden, but if the program passed `dbPassword` to a resource or exported it, Pulumi would store it unencrypted.
Read secrets with the secret getters.

### Explicitly set config namespace

Notice the keys used above have no namespaces, both in the CLI gestures and in the `pulumi.Config` constructor. This means they have taken our project name as the default namespace. We could have specified this explicitly, as in `pulumi config set broome-proj:name BroomeLLC` and `new pulumi.Config("broome-proj")`.

### Create secrets within structured config

Secrets within structured config are also supported. Consider a list of endpoints, each having a `url` and `token` property. The `token` value could be stored as a secret:

```bash
$ pulumi config set --path 'endpoints[0].url' https://example.com
$ pulumi config set --path --secret 'endpoints[0].token' accesstokenvalue
```

The above configuration would look like the following in your `Pulumi.<stack-name>.yaml` file:

```yaml
config:
  project-name:endpoints:
    - url: https://example.com
      token:
        secure: AAABALsgfFnV0KbGLybu5f+oTqUFmPl2l7oer5EACw15g7rE6GMYQqGgMoZ07QgT
```

### Committing configuration to source control { search.keywords="checking version control"}

When you run `pulumi config set --secret` to generate a new Pulumi secret, the Pulumi CLI uses the stack's unique encryption key to encrypt the raw value and store the resulting ciphertext in the stack configuration file (`Pulumi.dev.yaml`, for example). If you opened this file in a text editor, you'd see that the contents would look something like this:

```yaml
config:
  myproject:somePlainTextItem: somePlainText
  myproject:someSecretItem:
    secure: AAABAIIlW0ewSuZ1FJxw/+Rpw6BNqTUvGJ30O8WkpL2hB4aPyS7UU68=
```

Decrypting this ciphertext requires the encryption key that was used to create it. For stacks managed with Pulumi Cloud, Pulumi Cloud decrypts these values automatically, but only for users with the [`stack:decrypt`](/docs/iac/concepts/secrets/secrets-providers/#who-can-decrypt-stack-secrets) permission on the stack, which the [Stack Read permission set](/docs/administration/concepts/rbac/permission-sets/#stack-permission-sets) includes. For DIY backends, the keys must be supplied by the user, either by providing the stack's current passphrase (when using the [`passphrase`](/docs/iac/concepts/secrets/secrets-providers/#passphrase) provider) or by authenticating with the stack's [secrets provider](/docs/iac/concepts/secrets/secrets-providers/#available-secrets-providers).

This makes it safe, and good practice, to check these files into source control (including the `encryptionSalt`s used with the passphrase provider or `encryptedKey` when one of the other secrets providers), as doing so allows you to version your code and configuration in tandem. If you'd prefer not to check in these files, however, you can rebuild them from the most recently deployed configuration with [`pulumi config refresh`](/docs/iac/cli/commands/pulumi_config_refresh/).

## Managing secrets with Pulumi ESC environments

{{< pulumi-cloud />}}

Secrets in stack configuration have to be set separately in each stack that needs them.
[Pulumi ESC](/docs/esc/) stores secrets centrally, in _environments_, and each stack imports the environments it needs:

- An environment can hold secrets directly, or fetch them when it's opened from systems such as AWS Secrets Manager, Azure Key Vault, and HashiCorp Vault, using [ESC providers](/docs/esc/providers/). Providers can also issue short-lived cloud credentials through OIDC, instead of storing long-lived ones.
- Environments can import other environments, so you can [compose them](/docs/esc/guides/environment-composition-patterns/), such as a shared database environment that each application's environment imports.
- Each environment has its own access controls, separate from the stacks that use it, and every operation on it is recorded in your organization's [audit log](/docs/esc/administration/audit-logs/).

Values an environment sets under `pulumiConfig` become the stack's configuration when the program runs, and they're never written to the stack's configuration file.
Read secret values with the secret getters, as described in [Reading secrets in your program](#using-configuration-and-secrets-in-code).
To move a stack's configuration and secrets into ESC, see [Adopt ESC for config and secrets](/docs/esc/guides/pulumi-iac/adopt-esc-for-config-and-secrets/).

### Customer managed keys

Pulumi Cloud encrypts each environment's secrets with a data key for that environment.
With a [customer managed key](/docs/administration/concepts/customer-managed-keys/), Pulumi Cloud encrypts those data keys with a key in your AWS KMS account, which it uses through an IAM role you control.
Pulumi Cloud still decrypts an environment's secrets when the environment is opened, but only while it can use your key: if you remove the role's permission to use the key or disable the key, Pulumi Cloud can no longer decrypt them.
See [How customer managed keys protect your data](/docs/administration/concepts/customer-managed-keys/#how-customer-managed-keys-protect-your-data).

Customer managed keys protect ESC secrets and [other secrets Pulumi Cloud stores](/docs/administration/concepts/customer-managed-keys/#what-customer-managed-keys-protect) for your organization, but not stack secrets.
To keep Pulumi Cloud from decrypting a stack's secrets, use a [client-side secrets provider](/docs/iac/concepts/secrets/secrets-providers/#who-can-decrypt-stack-secrets).

## Secrets providers {#configuring-secrets-encryption}

Every stack has a _secrets provider_ that encrypts and decrypts its secrets.
Stacks in Pulumi Cloud use Pulumi Cloud by default, and stacks in DIY backends use `passphrase`.
You can instead use a key you manage in AWS KMS, Azure Key Vault, Google Cloud KMS, or HashiCorp Vault, so that Pulumi Cloud never has access to your stack secrets.
See [Secrets providers](/docs/iac/concepts/secrets/secrets-providers/) for who can decrypt secrets with each provider, how to configure one, and how to change a stack's secrets provider.
