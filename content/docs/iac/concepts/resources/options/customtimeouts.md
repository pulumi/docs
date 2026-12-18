---
title_tag: "customTimeouts | Resource Options"
meta_desc: The customTimeouts resource option specifies the default retry/timeout behavior for resource provisioning.
title: "customTimeouts"
h1: "Resource option: customTimeouts"
menu:
  iac:
    identifier: customTimeouts
    parent: options-concepts
    weight: 30
aliases:
  - /docs/iac/concepts/options/customtimeouts/
  - /docs/intro/concepts/resources/options/customtimeouts/
  - /docs/concepts/options/customtimeouts/
---

The `customTimeouts` resource option provides a set of custom timeouts for `create`, `update`, `delete`, and `read` operations on a resource. These timeouts are specified using a duration string such as "5m" (5 minutes), "40s" (40 seconds), or "12h" (12 hours). Supported duration units are "ns", "us" (or "µs"), "ms", "s", "m", and "h" (nanoseconds, microseconds, milliseconds, seconds, minutes, and hours, respectively).

{{< resource-option-scope "customTimeouts" >}}

For the most part, Pulumi automatically waits for operations to complete and times out appropriately. In some circumstances, such as working around bugs in the infrastructure provider, custom timeouts may be necessary.

The `read` timeout applies to read operations, such as when Pulumi refreshes a resource or reads the state of an existing resource. It is available in the Node.js, Python, and Go SDKs as of Pulumi 3.246.0. Pulumi passes the value to the provider, and a provider must implement support for it before it takes effect.

This example specifies that the create operation should wait up to 30 minutes to complete before timing out:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript
let db = new Database("db", {/*...*/},
    { customTimeouts: { create: "30m" } });
```

{{% /choosable %}}
{{% choosable language python %}}

```python
db = Database('db',
    opts=ResourceOptions(custom_timeouts=CustomTimeouts(create='30m')))
```

{{% /choosable %}}
{{% choosable language go %}}

```go
db, err := NewDatabase(ctx, "db", &DatabaseArgs{ /*...*/ },
    pulumi.Timeouts(&pulumi.CustomTimeouts{Create: "30m"}))
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
var db = new Database("db", new DatabaseArgs(),
    new CustomResourceOptions {
        CustomTimeouts = new CustomTimeouts { Create = TimeSpan.FromMinutes(30) }
    });
```

{{% /choosable %}}
{{% choosable language java %}}

```java
var db = new Database("db",
    DatabaseArgs.Empty,
    CustomResourceOptions.builder()
        .customTimeouts(
            CustomTimeouts.builder()
                .create(Duration.ofMinutes(30))
                .build())
        .build());
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml
resources:
  db:
    type: Database
    options:
      customTimeouts:
        create: "30m"
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl
resource "aws_db_instance" "db" {
  # ...

  timeouts {
    create = "30m"
  }
}
```

In HCL, custom timeouts use the standard Terraform `timeouts` block rather than a `pulumi` option.

{{% /choosable %}}

{{< /chooser >}}

{{% notes type="warning" %}}
Not all Pulumi resources support `customTimeouts` as support is dependent upon the particular resource's implementation in a given provider. Most resources will print a warning when `customTimeouts` is not supported, e.g.:

```plain
provider:package:ResourceName (pulumi-project):
    warning: Resource does not support customTimeouts, ignoring: create=30m0s
```

{{% /notes %}}
