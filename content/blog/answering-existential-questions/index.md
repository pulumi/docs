---
title: "Answering existential questions with `exists`"
date: 2026-12-11
feature_image: feature.png
meta_desc: "Use the new `exists` API with the `Stash` resource to adopt infrastructure that may already exist, without giving up Pulumi's desired state model."
authors:
    - tom-harding
tags:
    - features
    - infrastructure-as-code
    - releases
    - migration
category: product
social:
    twitter: |
        Reference a resource if it already exists, and create it if it doesn't. It's a super-common scenario, so we built the new exists API to make it easier.

        Pair it with Stash, and your program remembers the answer from one deployment to the next. Here's how they fit together.
    linkedin: |
        We've added a new exists API to Pulumi IaC: check whether a resource already exists without failing the deployment.

        Pair it with the Stash resource to remember the answer from the first run, and your program can reference infrastructure that's already there, create it when it isn't, and keep managing what it created on every run after that. It's a scenario that comes up all the time, and we wanted to make it a lot easier to handle.
    bluesky: |
        Reference a resource if it already exists, and create it if it doesn't. It's a super-common scenario, so we built the new exists API to make it easier.

        Pair it with Stash, and your program remembers the answer from one deployment to the next. Here's how they fit together.
---

Within the world of a Pulumi program, the only state that matters is the _eventual, desired_ state: what's expected to be live once `pulumi up` exits successfully. This framing allows Pulumi programs to remain simple and comprehensible, even while expressing complex infrastructure orchestration.

This simplicity isn't always practical, however: if some infrastructure is managed outside of the Pulumi program, then getting a deployment right requires the program to understand how to treat external resources. In this article, we'll look at how we can make these programs expressible using a new feature: `exists`.

<!--more-->

## The problem

Pulumi understands resources as being either "managed" or "unmanaged". A managed resource is one that Pulumi "owns": its entire lifecycle is driven through Pulumi, so it can be modified and destroyed at will according to user needs. Managed resources are created by users with the regular Pulumi API:

{{< chooser language "typescript,python,go,csharp" >}}

{{% choosable language typescript %}}

```typescript
const bucket = new aws.s3.Bucket("my-bucket");
```

{{% /choosable %}}

{{% choosable language python %}}

```python
bucket = aws.s3.Bucket("my-bucket")
```

{{% /choosable %}}

{{% choosable language go %}}

```go
bucket, err := s3.NewBucket(ctx, "my-bucket", nil)
```

{{% /choosable %}}

{{% choosable language csharp %}}

```csharp
var bucket = new Aws.S3.Bucket("my-bucket");
```

{{% /choosable %}}

{{< /chooser >}}

When Pulumi runs this program for the first time, it will create the bucket and track it in state as a managed resource.

An unmanaged resource, by contrast, is one that Pulumi neither modifies nor destroys; it exists in Pulumi state only as a pointer, and its lifecycle is managed externally. Unmanaged resources are referenced with the `.get()` API:

{{< chooser language "typescript,python,go,csharp" >}}

{{% choosable language typescript %}}

```typescript
const bucket = aws.s3.Bucket.get("my-bucket", "my-bucket");
```

{{% /choosable %}}

{{% choosable language python %}}

```python
bucket = aws.s3.Bucket.get("my-bucket", "my-bucket")
```

{{% /choosable %}}

{{% choosable language go %}}

```go
bucket, err := s3.GetBucket(ctx, "my-bucket", pulumi.ID("my-bucket"), nil)
```

{{% /choosable %}}

{{% choosable language csharp %}}

```csharp
var bucket = Aws.S3.Bucket.Get("my-bucket", "my-bucket");
```

{{% /choosable %}}

{{< /chooser >}}

This means programs can talk about resources even if they're not directly managed by Pulumi. Unmanaged resources are treated as black boxes, and Pulumi will never modify them directly. Existence is checked, too: a `.get()` for something that doesn't exist will fail the deployment. Note that Pulumi supports conversions between managed and unmanaged resources by changing a `new` resource construction to a `.get()` call and vice versa.

These two APIs work perfectly well in isolation, but there is a friction when we want one program to handle the transition from one to the other. A very common case that arises—while migrating infrastructure to Pulumi, for example—is wanting to say, "`.get()` the bucket **if it already exists**, and otherwise create a managed one". Immediately, there's a conflict with Pulumi's model: this statement is not only about the _eventual_ state, but also about the _current_ state. How do we solve this?

## The `exists` API

We recently shipped the `.exists()` API in order to help address this problem. This API lets us check whether a resource exists, but unlike `.get()`, will not fail the deployment if it doesn't:

{{< chooser language "typescript,python,go,csharp" >}}

{{% choosable language typescript %}}

```typescript
const check = aws.s3.Bucket.exists("my-bucket");

const bucket = check.apply(exists => exists
  ? aws.s3.Bucket.get("my-bucket", "my-bucket")
  : new aws.s3.Bucket("my-bucket", { bucket: "my-bucket" }));
```

{{% /choosable %}}

{{% choosable language python %}}

```python
check = aws.s3.Bucket.exists("my-bucket")

bucket = check.apply(lambda exists:
    aws.s3.Bucket.get("my-bucket", "my-bucket") if exists
    else aws.s3.Bucket("my-bucket", bucket="my-bucket"))
```

{{% /choosable %}}

{{% choosable language go %}}

```go
check := s3.BucketExists(ctx, pulumi.String("my-bucket"), nil)

bucket := check.ApplyT(func(exists bool) (*s3.Bucket, error) {
    if exists {
        return s3.GetBucket(ctx, "my-bucket", pulumi.ID("my-bucket"), nil)
    }
    return s3.NewBucket(ctx, "my-bucket", &s3.BucketArgs{
        Bucket: pulumi.String("my-bucket"),
    })
})
```

{{% /choosable %}}

{{% choosable language csharp %}}

```csharp
var check = Deployment.ExistsResource("aws:s3/bucket:Bucket", "my-bucket");

var bucket = check.Apply(exists => exists
    ? Aws.S3.Bucket.Get("my-bucket", "my-bucket")
    : new Aws.S3.Bucket("my-bucket", new() { BucketName = "my-bucket" }));
```

{{% /choosable %}}

{{< /chooser >}}

The `.exists()` method attempts to find the requested resource by its ID, and reports its existence as an [`Output<bool>`](/docs/iac/concepts/inputs-outputs/). This is exactly what we need: we can dynamically decide how to refer to the bucket, and migrations become smooth once again.

If you're paying very close attention, you may have spotted a problem. Let's say the bucket didn't exist, and so I call `new aws.s3.Bucket()`, creating a Pulumi-managed resource. What happens on the second run? With the code above, this bucket would now exist, we'd convert our Pulumi-managed resource into an externally-managed resource, and we'd lose control of it in our Pulumi lifecycle!

Luckily, we have the perfect tool for this occasion: `Stash`.

## The `Stash` API

[The `Stash` resource](/docs/iac/concepts/stash/) allows us to save values for future deployments. Once a stash value is set, it won't be replaced by future deployments unless replaced via the CLI or a custom [`replacementTrigger`](/docs/iac/concepts/resources/options/replacementtrigger/). With this addition, we can update our previous example:

{{< chooser language "typescript,python,go,csharp" >}}

{{% choosable language typescript %}}

```typescript
const check = aws.s3.Bucket.exists("my-bucket");
const state = new pulumi.Stash("bucket-state", { input: check });

const bucket = state.output.apply(before => before
  ? aws.s3.Bucket.get("my-bucket", "my-bucket")
  : new aws.s3.Bucket("my-bucket", { bucket: "my-bucket" }));
```

{{% /choosable %}}

{{% choosable language python %}}

```python
check = aws.s3.Bucket.exists("my-bucket")
state = pulumi.Stash("bucket-state", input=check)

bucket = state.output.apply(lambda before:
    aws.s3.Bucket.get("my-bucket", "my-bucket") if before
    else aws.s3.Bucket("my-bucket", bucket="my-bucket"))
```

{{% /choosable %}}

{{% choosable language go %}}

```go
check := s3.BucketExists(ctx, pulumi.String("my-bucket"), nil)
state, err := pulumi.NewStash(ctx, "bucket-state", &pulumi.StashArgs{Input: check})
if err != nil {
    return err
}

bucket := state.Output.ApplyT(func(before any) (*s3.Bucket, error) {
    if existed, _ := before.(bool); existed {
        return s3.GetBucket(ctx, "my-bucket", pulumi.ID("my-bucket"), nil)
    }
    return s3.NewBucket(ctx, "my-bucket", &s3.BucketArgs{
        Bucket: pulumi.String("my-bucket"),
    })
})
```

{{% /choosable %}}

{{% choosable language csharp %}}

```csharp
var check = Deployment.ExistsResource("aws:s3/bucket:Bucket", "my-bucket");
var state = new Stash("bucket-state", new StashArgs { Input = check.Apply(x => (object)x) });

var bucket = state.Output.Apply(before => (bool)before
    ? Aws.S3.Bucket.Get("my-bucket", "my-bucket")
    : new Aws.S3.Bucket("my-bucket", new() { BucketName = "my-bucket" }));
```

{{% /choosable %}}

{{< /chooser >}}

If the resource existed the first time, then it's an unmanaged resource and we should keep it that way. If not, it's a managed Pulumi resource. With this, we have everything we need to migrate infrastructure seamlessly into a Pulumi deployment.

## Wrapping up

With `.exists()` and `Stash`, we can handle these more complex use cases without giving up the familiar desired state abstraction of Pulumi. Hopefully, this post has given you some inspiration for other creative uses of these tools. Look out for more changes coming soon, and feel free to reach out with any questions via [GitHub](https://github.com/pulumi/pulumi), [X](https://x.com/pulumicorp), or our [Community Slack](https://slack.pulumi.com/).
