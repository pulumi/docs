---
title_tag: "Secrets Providers | Pulumi Concepts"
meta_desc: How each Pulumi secrets provider encrypts stack secrets, who can decrypt them, and how to configure or change a stack's secrets provider.
title: Secrets providers
h1: Secrets providers
menu:
    iac:
        name: Secrets providers
        parent: iac-concepts-secrets
        weight: 1
---

A stack's _secrets provider_ encrypts and decrypts the [secrets](/docs/iac/concepts/secrets/) in its state and configuration.
Stacks in Pulumi Cloud use Pulumi Cloud as their secrets provider by default, and stacks in [DIY backends](/docs/iac/concepts/state-and-backends/) use `passphrase`.

## Choosing a secrets provider

For most teams, the Pulumi Cloud secrets provider is the simplest choice: there are no keys to manage, and access to secrets follows the stack's permissions in Pulumi Cloud.
To share secrets across stacks and control the keys that protect them, keep them in [Pulumi ESC](/docs/iac/concepts/secrets/#managing-secrets-with-pulumi-esc-environments), optionally with a [customer managed key](/docs/iac/concepts/secrets/#customer-managed-keys).

If you store state in a [DIY backend](/docs/iac/concepts/state-and-backends/), the Pulumi Cloud secrets provider isn't available.
Use `passphrase`, the default, or a key in AWS KMS, Azure Key Vault, Google Cloud KMS, or HashiCorp Vault, so that access to secrets follows your key management service's permissions instead of depending on a shared passphrase.

You can also keep Pulumi Cloud as your backend and use one of these other secrets providers, so that Pulumi Cloud never has access to your stack secrets.
See [Who can decrypt stack secrets](#who-can-decrypt-stack-secrets).

## Who can decrypt stack secrets

For secrets stored in a stack's configuration file and state, the secrets provider you choose determines where those secrets are encrypted and decrypted, and whether Pulumi Cloud can read them.

With the Pulumi Cloud secrets provider, Pulumi Cloud holds the stack's encryption key, and encryption and decryption happen in Pulumi Cloud: the CLI sends values to Pulumi Cloud to encrypt or decrypt them.
Any user, team, or token with the `stack:decrypt` permission on a stack can decrypt every secret in that stack.
The [Stack Read permission set](/docs/administration/concepts/rbac/permission-sets/#default-permission-sets) includes `stack:decrypt`, so anyone who can read a stack can read its secrets.
To let someone read a stack without reading its secrets, give them a [custom permission set](/docs/administration/concepts/rbac/permission-sets/) that leaves out [`stack:decrypt`](/docs/administration/reference/rbac-scopes/stacks/).

With any other secrets provider, the CLI encrypts and decrypts secrets on the machine where it runs.
Pulumi Cloud stores only ciphertext and, for the key management providers, a data key encrypted with your key, so Pulumi Cloud can't decrypt your secrets.
Reading a secret then takes both stack access in Pulumi Cloud, to get the ciphertext, and access to your key or passphrase, to decrypt it.

| Secrets provider | Where secrets are encrypted and decrypted | Can Pulumi Cloud decrypt them? | Who can decrypt them |
|---|---|---|---|
| Pulumi Cloud (default) | Pulumi Cloud | Yes | Anyone with `stack:decrypt` on the stack |
| `passphrase` | The CLI | No | Anyone with the passphrase and the ciphertext |
| `awskms`, `azurekeyvault`, `gcpkms`, `hashivault` | The CLI | No | Anyone with [decrypt access to the key](#key-permissions) and the ciphertext |

Whatever the secrets provider or backend, anyone who can decrypt a stack's secrets can read them in plain text.
They can print them with `pulumi config get`, `pulumi stack output --show-secrets`, or `pulumi stack export --show-secrets`, or write a program that exports them or sends them elsewhere (see [How secrets relate to outputs](/docs/iac/concepts/secrets/#how-secrets-relate-to-outputs)).
Encryption keeps secrets from being stored in plain text and hides them in command output; it doesn't limit what someone who can decrypt them does with them.
Grant decrypt access, whether `stack:decrypt` or access to your key or passphrase, only to people and systems that should read every secret in the stack.

This protection applies only to values [marked secret](/docs/iac/concepts/secrets/#secrets-in-state).
Everything else in the stack's configuration and state is stored as plain text, readable by Pulumi Cloud and by anyone with read access to the stack.

Secrets in [Pulumi ESC](/docs/esc/) environments don't use the stack's secrets provider: Pulumi Cloud decrypts them when an environment is opened.
To control the keys that protect them, see [customer managed keys](/docs/iac/concepts/secrets/#customer-managed-keys).

For more on how Pulumi Cloud protects data, see the [Pulumi Cloud security whitepaper](/whitepapers/pulumi-cloud-security/).

### Pulumi Cloud features with a client-side secrets provider

Because Pulumi Cloud can't decrypt secrets encrypted by another secrets provider, features that read secrets in Pulumi Cloud work differently for those stacks:

- The [`pulumi-stacks` ESC provider](/docs/esc/providers/iac/pulumi-stacks/) can't read the stack's outputs.
- [Pulumi Deployments](/docs/deployments/) runs the CLI on a runner, so the runner needs its own credentials for your key, or the stack's passphrase.
- [Pulumi Neo](/docs/ai/agents/) sees only the ciphertext of secret values.

## Available secrets providers

Pulumi supports the following secrets providers:

- `default`: the backend's default secrets provider, which is Pulumi Cloud for stacks in Pulumi Cloud and `passphrase` for stacks in DIY backends.
- `passphrase`: a key derived from a passphrase you supply. See [Passphrase](#passphrase).
- `awskms`: [AWS Key Management Service (KMS)](https://aws.amazon.com/kms/)
- `azurekeyvault`: [Azure Key Vault](https://azure.microsoft.com/en-us/services/key-vault/)
- `gcpkms`: [Google Cloud Key Management Service (KMS)](https://cloud.google.com/kms/)
- `hashivault`: [HashiCorp Vault Transit Secrets Engine](https://www.vaultproject.io/docs/secrets/transit)

Each provider has its own unique `<provider-settings>` and authentication mechanisms.

### Passphrase

The `passphrase` provider encrypts secrets with a key derived from a passphrase you choose, and it's the default for stacks in [DIY backends](/docs/iac/concepts/state-and-backends/).
Pulumi stores a salt for the key in the stack configuration file, as `encryptionsalt`.

The CLI prompts for the passphrase when it needs it, or reads it from the `PULUMI_CONFIG_PASSPHRASE` or `PULUMI_CONFIG_PASSPHRASE_FILE` environment variable, which you need to set wherever the CLI can't prompt, such as in CI.
Anyone with the passphrase and the stack's state or configuration can decrypt its secrets.
If you lose the passphrase, Pulumi can't decrypt them.

### Key permissions

The CLI encrypts secrets with a data key that it generates for the stack and stores, encrypted with your key, in the stack configuration file.
The identity running the CLI needs permission to encrypt with your key when Pulumi creates that data key, which happens on `pulumi stack init` and `pulumi stack change-secrets-provider`.
It needs permission to decrypt with your key on every operation that reads or writes secrets, including `pulumi preview`, `pulumi up`, and `pulumi config`.

| Secrets provider | To create the data key | On every operation |
|---|---|---|
| `awskms` | `kms:Encrypt` | `kms:Decrypt` |
| `azurekeyvault` | The `encrypt` key operation | The `decrypt` key operation |
| `gcpkms` | `cloudkms.cryptoKeyVersions.useToEncrypt` | `cloudkms.cryptoKeyVersions.useToDecrypt` |
| `hashivault` | `update` on `transit/encrypt/<key>` | `update` on `transit/decrypt/<key>` |

On Azure, the Key Vault Crypto User role grants both key operations.
On Google Cloud, the Cloud KMS CryptoKey Encrypter/Decrypter role (`roles/cloudkms.cryptoKeyEncrypterDecrypter`) grants both permissions.

### AWS Key Management Service (KMS)

The `awskms` provider uses an existing KMS key in your AWS account for encryption. This key can be specified using one of three approaches:

1. By ID: `awskms://1234abcd-12ab-34cd-56ef-1234567890ab?region=us-east-1`.
1. By alias: `awskms://alias/ExampleAlias?region=us-east-1`.
1. By ARN: `awskms:///arn:aws:kms:us-east-1:111122223333:key/1234abcd-12ab-34bc-56ef-1234567890ab?region=us-east-1`.

For example, this configures a stack to use an AWS KMS key with ID `1234abcd-12ab-34cd-56ef-1234567890ab`:

```bash
$ pulumi stack init my-stack \
    --secrets-provider="awskms://1234abcd-12ab-34cd-56ef-1234567890ab?region=us-east-1"
```

If you have previously configured the AWS CLI, the same credentials will be used to encrypt/decrypt secrets using the specified KMS key. For this reason, the credentials need the [key permissions](#key-permissions) listed above. If needed, your AWS CLI credentials can be overridden using the standard `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` environment variables. For more options, refer to the [AWS SDK for Go v2 configuration documentation](https://docs.aws.amazon.com/sdk-for-go/v2/developer-guide/configure-gosdk.html).

To use a named AWS profile, set the `AWS_PROFILE` environment variable, or add `profile=` followed by the profile name to the query string:

1. By ID: `awskms://1234abcd-12ab-34cd-56ef-1234567890ab?region=us-east-1&profile=dev`.
1. By alias: `awskms://alias/ExampleAlias?region=us-east-1&profile=qa`.
1. By ARN: `awskms:///arn:aws:kms:us-east-1:111122223333:key/1234abcd-12ab-34bc-56ef-1234567890ab?region=us-east-1&profile=prod`.

{{% notes type="info" %}}

As of Pulumi CLI v3.41.1, this secrets backend supports [encryption context](https://docs.aws.amazon.com/kms/latest/developerguide/concepts.html#encrypt_context) by setting `context_{key}={value}` in the query string.

Encryption context can be used in [IAM policy conditions](https://docs.aws.amazon.com/kms/latest/developerguide/policy-conditions.html#conditions-kms-encryption-context) and it appears in CloudTrail logs.

For example, take a look at `awskms://1234abcd-12ab-34cd-56ef-1234567890ab?region=us-east-1&profile=dev&context_project=myproject&context_environment=staging`.

The encryption context here is `{"project": "myproject", "environment": "staging"}`. Together with an appropriate IAM policy with conditions, one can grant some user permissions only to
encrypt/decrypt secrets for `staging` environment of the `myproject` project.
{{% /notes %}}

### Azure Key Vault

The `azurekeyvault` provider uses an Azure Key Vault key for encryption. This key is specified using an [Azure Key object identifier](https://docs.microsoft.com/en-us/azure/key-vault/keys/about-keys), which includes both your key vault's name and the key to use: `azurekeyvault://mykeyvaultname.vault.azure.net/keys/mykeyname`.

For example, this configures a stack to use an Azure Key Vault key named `payroll` in vault `acmecorpsec`:

```bash
$ pulumi stack init my-stack \
    --secrets-provider="azurekeyvault://acmecorpsec.vault.azure.net/keys/payroll"
```

This provider attempts [a series of authentication methods](https://pkg.go.dev/github.com/Azure/azure-sdk-for-go/sdk/azidentity#readme-defaultazurecredential).

### Google Cloud Key Management Service (KMS)

The `gcpkms` provider uses an existing Google Cloud KMS key for encryption. Specify the [key resource ID](https://cloud.google.com/kms/docs/object-hierarchy#key) for the key to use, which is a URL including your project, location, keyring, and key name: `gcpkms://projects/MYPROJECT/locations/MYLOCATION/keyRings/MYKEYRING/cryptoKeys/MYKEY`. The key's [purpose](https://cloud.google.com/kms/docs/algorithms#key_purposes) needs to be `ENCRYPT_DECRYPT`.

For example, this configures a stack to use a Google Cloud KMS key `payroll` in project `acmecorpsec`, location `us-west1`, and key ring named `prod`:

```bash
$ pulumi stack init my-stack \
    --secrets-provider="gcpkms://projects/acmecorpsec/locations/us-west1/keyRings/prod/cryptoKeys/payroll"
```

This provider uses your Google Cloud Application Default Credentials. If you've previously configured the `gcloud` CLI, the same credentials are used for authentication. For alternative configuration mechanisms, refer to [Authenticating as a service account](https://cloud.google.com/docs/authentication/production).

### HashiCorp Vault Transit Secrets Engine

The `hashivault` provider uses Vault's Transit Secrets Engine to encrypt and decrypt information. You only need to pass a key name for the provider setting: `hashivault://mykey`. The Vault server endpoint and authentication token to use are provided with the `VAULT_SERVER_URL` and `VAULT_SERVER_TOKEN`, respectively.

For example, this configures a stack to use a HashiCorp Vault transit key named `payroll`:

```bash
$ pulumi stack init my-stack \
    --secrets-provider="hashivault://payroll"
```

## Initializing a stack with a secrets provider

To use a secrets provider other than the default, pass `--secrets-provider` when you create the stack:

```
$ pulumi stack init <name> --secrets-provider="<provider>://<provider-settings>"
```

Pulumi then uses that secrets provider for all of the stack's secrets. The `<provider>` and `<provider-settings>` are specific to your chosen encryption provider. See [Available secrets providers](#available-secrets-providers) for the supported providers and their options.

Pulumi uses the Go Cloud Development Kit to implement pluggable secrets providers. In the event configuration or authentication options below do not work, the [Go CDK documentation](https://gocloud.dev/howto/secrets/) can be consulted for debugging information.

## Changing the secrets provider for a stack

To change the secrets provider for an existing stack use the [`pulumi stack change-secrets-provider`](/docs/iac/cli/commands/pulumi_stack_change-secrets-provider/) command.

```bash
$ pulumi stack change-secrets-provider "<secrets-provider>"
```

This changes the encrypted secrets in the provider configuration and the stack's state file to use the new secrets provider.
You can use any of the [available secrets providers](#available-secrets-providers), or `default`, which is the backend's default secrets provider: Pulumi Cloud for stacks in Pulumi Cloud, and `passphrase` for stacks in DIY backends.

After the provider has been changed, you should be able to run `pulumi preview` and see no proposed changes. Your configuration secrets
and state files are now encrypted using the new secrets provider.

The command re-encrypts only the stack configuration file and the stack's latest checkpoint.
Earlier checkpoints in the stack's update history stay encrypted with the previous secrets provider, and you can still retrieve them with `pulumi stack export --version`.
Earlier commits of `Pulumi.<stack>.yaml` in version control also keep ciphertext from the previous secrets provider.
If you're moving off the default secrets provider so that Pulumi Cloud can't read your secrets, rotate those secrets after you migrate, since the previous secrets provider can still decrypt both.
