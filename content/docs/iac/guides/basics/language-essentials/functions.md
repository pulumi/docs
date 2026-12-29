---
title_tag: "Functions | Language Essentials"
meta_desc: Learn how functions let you reuse and parameterize resource declarations in Pulumi programs, and when to reach for one.
title: Functions
h1: Functions
menu:
    iac:
        name: Functions
        parent: iac-guides-language-essentials
        weight: 40
aliases:
    - /docs/iac/guides/language-essentials/functions/
---

A function packages a piece of logic so you can call it with different inputs
instead of repeating the logic each time. This is the same job a Terraform
module does at a coarser grain: you parameterize a group of resources once,
then reuse it. In a general-purpose language, a function is the smallest unit
of that reuse, and it works the same whether it computes a plain value or
creates cloud resources.

## Where you have seen this before

A Terraform module is a coarser version of the same idea: you declare inputs
once, and every place that calls the module gets its own copy of the
resources inside it with those inputs applied.

```hcl
module "logging_bucket" {
  source = "./modules/logging-bucket"
  name   = "app-logs"
}

module "audit_logging_bucket" {
  source = "./modules/logging-bucket"
  name   = "audit-logs"
}
```

A function is the same reuse mechanism at a smaller grain: no separate
directory or source block, just a callable name in the same file.

## The syntax

A function takes parameters, does something with them, and optionally returns
a value.

{{< chooser language "typescript,python,go,csharp,java" >}}

{{% choosable language typescript %}}

```typescript
function taggedName(prefix: string, environment: string): string {
  return `${prefix}-${environment}`;
}

const name = taggedName("app", "production");
```

{{% /choosable %}}
{{% choosable language python %}}

```python
def tagged_name(prefix: str, environment: str) -> str:
    return f"{prefix}-{environment}"

name = tagged_name("app", "production")
```

{{% /choosable %}}
{{% choosable language go %}}

```go
func taggedName(prefix, environment string) string {
	return fmt.Sprintf("%s-%s", prefix, environment)
}

name := taggedName("app", "production")
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
string TaggedName(string prefix, string environment) => $"{prefix}-{environment}";

var name = TaggedName("app", "production");
```

{{% /choosable %}}
{{% choosable language java %}}

```java
static String taggedName(String prefix, String environment) {
    return prefix + "-" + environment;
}

var name = taggedName("app", "production");
```

{{% /choosable %}}

{{< /chooser >}}

{{% in-language "yaml,hcl" %}}
YAML and HCL don't let you define your own functions. Each has a fixed set of built-in functions instead, such as `fn::join` and `fn::toJSON` in YAML. In HCL, a module is the closest thing to reuse, as shown in [Where you have seen this before](#where-you-have-seen-this-before), but it reuses a group of resources, not a single computed value.
{{% /in-language %}}

## In a Pulumi program

The same pattern applies when a function's job is to create resources rather
than compute a string. A function that creates a bucket with a standard set of
properties lets every call site stay short, and it keeps the tagging or
naming convention in one place:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
import * as aws from "@pulumi/aws";

function createLoggingBucket(name: string): aws.s3.Bucket {
  const bucket = new aws.s3.Bucket(name);
  new aws.s3.BucketLifecycleConfiguration(`${name}-lifecycle`, {
    bucket: bucket.id,
    rules: [{ id: "expire-logs", status: "Enabled", expiration: { days: 90 } }],
  });
  return bucket;
}

const appLogs = createLoggingBucket("app-logs");
const auditLogs = createLoggingBucket("audit-logs");
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import pulumi_aws as aws

def create_logging_bucket(name: str) -> aws.s3.Bucket:
    bucket = aws.s3.Bucket(name)
    aws.s3.BucketLifecycleConfiguration(
        f"{name}-lifecycle",
        bucket=bucket.id,
        rules=[aws.s3.BucketLifecycleConfigurationRuleArgs(
            id="expire-logs",
            status="Enabled",
            expiration=aws.s3.BucketLifecycleConfigurationRuleExpirationArgs(days=90),
        )],
    )
    return bucket

app_logs = create_logging_bucket("app-logs")
audit_logs = create_logging_bucket("audit-logs")
```

{{% /choosable %}}
{{% choosable language go %}}

```go
func createLoggingBucket(ctx *pulumi.Context, name string) (*s3.Bucket, error) {
	bucket, err := s3.NewBucket(ctx, name, nil)
	if err != nil {
		return nil, err
	}
	_, err = s3.NewBucketLifecycleConfiguration(ctx, name+"-lifecycle", &s3.BucketLifecycleConfigurationArgs{
		Bucket: bucket.ID(),
		Rules: s3.BucketLifecycleConfigurationRuleArray{
			&s3.BucketLifecycleConfigurationRuleArgs{
				Id:     pulumi.String("expire-logs"),
				Status: pulumi.String("Enabled"),
				Expiration: &s3.BucketLifecycleConfigurationRuleExpirationArgs{
					Days: pulumi.Int(90),
				},
			},
		},
	})
	if err != nil {
		return nil, err
	}
	return bucket, nil
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
using Pulumi.Aws.S3;
using Pulumi.Aws.S3.Inputs;

Bucket CreateLoggingBucket(string name)
{
    var bucket = new Bucket(name);
    new BucketLifecycleConfiguration($"{name}-lifecycle", new BucketLifecycleConfigurationArgs
    {
        Bucket = bucket.Id,
        Rules = new[]
        {
            new BucketLifecycleConfigurationRuleArgs
            {
                Id = "expire-logs",
                Status = "Enabled",
                Expiration = new BucketLifecycleConfigurationRuleExpirationArgs { Days = 90 },
            },
        },
    });
    return bucket;
}

var appLogs = CreateLoggingBucket("app-logs");
var auditLogs = CreateLoggingBucket("audit-logs");
```

{{% /choosable %}}
{{% choosable language java %}}

```java
import com.pulumi.aws.s3.Bucket;
import com.pulumi.aws.s3.BucketLifecycleConfiguration;
import com.pulumi.aws.s3.BucketLifecycleConfigurationArgs;
import com.pulumi.aws.s3.inputs.BucketLifecycleConfigurationRuleArgs;
import com.pulumi.aws.s3.inputs.BucketLifecycleConfigurationRuleExpirationArgs;

static Bucket createLoggingBucket(String name) {
    var bucket = new Bucket(name);
    new BucketLifecycleConfiguration(name + "-lifecycle", BucketLifecycleConfigurationArgs.builder()
        .bucket(bucket.id())
        .rules(BucketLifecycleConfigurationRuleArgs.builder()
            .id("expire-logs")
            .status("Enabled")
            .expiration(BucketLifecycleConfigurationRuleExpirationArgs.builder().days(90).build())
            .build())
        .build());
    return bucket;
}

var appLogs = createLoggingBucket("app-logs");
var auditLogs = createLoggingBucket("audit-logs");
```

{{% /choosable %}}
{{% choosable language yaml %}}

Pulumi YAML has to declare each bucket as its own resource; there's no way to
factor the shared properties into something callable from within the file:

```yaml
resources:
  appLogs:
    type: aws:s3:Bucket
  appLogsLifecycle:
    type: aws:s3:BucketLifecycleConfiguration
    properties:
      bucket: ${appLogs.id}
      rules:
        - id: expire-logs
          status: Enabled
          expiration:
            days: 90
  auditLogs:
    type: aws:s3:Bucket
  auditLogsLifecycle:
    type: aws:s3:BucketLifecycleConfiguration
    properties:
      bucket: ${auditLogs.id}
      rules:
        - id: expire-logs
          status: Enabled
          expiration:
            days: 90
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
module "logging_bucket" {
  source = "./modules/logging-bucket"
  name   = "app-logs"
}

module "audit_logging_bucket" {
  source = "./modules/logging-bucket"
  name   = "audit-logs"
}
```

{{% /choosable %}}

{{< /chooser >}}

## What to watch out for

Calling the same function twice creates two separate resources, so the name
you pass in has to be unique each time, the same requirement covered in
[loops](/docs/iac/guides/basics/language-essentials/loops/). A function is the right
tool as long as the group of resources it creates doesn't need its own
identity in Pulumi's state: no combined outputs, no shared configuration,
nothing another part of the program needs to reference as a unit. Once it
does, that's the signal to move to a class-based
[component](/docs/iac/guides/basics/language-essentials/classes/)
instead.

## Frequently asked questions

### When should I use a function instead of a component?

Reach for a plain function when you just want to group or parameterize a handful of resource declarations, and reach for a [component](/docs/iac/concepts/components/) once that group needs its own identity, combined outputs, or the ability to be referenced elsewhere in the program as a single unit. A function is the lighter-weight option; a component is the one that behaves like a resource itself.

### Are Pulumi functions the same as Terraform modules?

Not quite. The closest analogue to a Terraform module is a Pulumi component resource, which gets its own name, state entry, and combined outputs. A plain function in your programming language is a lighter-weight grouping mechanism with no state identity of its own; it just runs code and returns values.

### Can I pass a resource output into a function?

Yes. Accept it as an ordinary function parameter and pass it straight through to whatever resource properties need it. You don't need to unwrap an [output](/docs/iac/concepts/inputs-outputs/) before handing it to a function; Pulumi resolves it later, once its value is known.

## Next steps

Continue to
[classes and components](/docs/iac/guides/basics/language-essentials/classes/)
to see how grouping resources into a class gives them a shared identity.
