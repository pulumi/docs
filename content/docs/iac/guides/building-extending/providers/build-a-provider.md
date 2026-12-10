---
title_tag: "Build a Provider"
meta_desc: "Learn the process for building a Pulumi Provider that can be packaged and published in the Pulumi Registry."
title: Build a Provider
h1: Build a Provider
menu:
    iac:
        name: Build a Provider
        parent: iac-guides-providers
        weight: 30
aliases:
- /docs/iac/using-pulumi/extending-pulumi/build-a-provider/
- /docs/iac/extending-pulumi/build-a-provider/
- /docs/iac/build-with-pulumi/build-a-provider/
- /docs/iac/guides/building-extending/providers/implementers/go/
---

{{% notes type="info" %}}
This guide uses the [Pulumi Go Provider SDK](/docs/iac/guides/building-extending/packages/pulumi-go-provider-sdk/) (Layer 3 in the [provider architecture](/docs/iac/guides/building-extending/providers/provider-architecture/)). If you prefer to implement providers directly using gRPC bindings for full control, or need to use a language other than Go, see [Direct provider implementation](/docs/iac/guides/building-extending/providers/implementers/).
{{% /notes %}}

## When to use a provider

A Pulumi Provider allows you to define new resource types, enabling integration with virtually any service or tool. Pulumi providers are ideal when you need to manage resources that are not yet supported by existing Pulumi providers or when you require custom behavior for managing external systems or APIs. Providers are a powerful extension point, but before building a full provider consider if your use case can be covered by [building a component](/docs/iac/guides/building-extending/components/build-a-component/) or authoring a [dynamic provider](/docs/iac/guides/building-extending/providers/dynamic-providers/).

## What’s needed to implement a provider?

### The provider interface

The Pulumi [Provider](https://pkg.go.dev/github.com/pulumi/pulumi-go-provider#Provider) interface implements the following core methods which form the foundation of Pulumi's resource lifecycle management:

- **Create** – provisions a new resource
- **Read** – fetches the resource
- **Update** – updates an existing resource
- **Delete** – removes a resource
- **Diff** – computes the differences between the current resource and desired updates to the resource
- **Check** – validates the input parameters
- **Configure** – initializes provider-wide settings (e.g. credentials)

### How a provider runs

Pulumi providers are [gRPC](https://grpc.io/) servers that respond to commands from the Pulumi engine. When a Pulumi program runs (e.g. `pulumi up`), the engine connects to the provider process and sends instructions to create, update, or delete resources via calls to the provider interface implementation.

### Configuration, secrets, outputs, and state

Beyond the core functions involved with managing resources, a Pulumi provider also needs to handle configuration, pass secrets, return output values, and store the state of resources. The Pulumi provider interface has built-in facilities for each of these concerns:

- **Configuration and Secrets**: Set via [Pulumi ESC](/docs/esc/) [environments](/docs/esc/concepts/environments/) and/or `pulumi config`. Encrypted secrets and configuration values are passed to the provider at runtime. See [Provider configuration](/docs/iac/guides/building-extending/providers/provider-configuration/) for a detailed guide on declaring config keys, secrets, and environment variable defaults.
- **Outputs**: Providers return outputs from resources, which can be referenced by other resources.
- **State**: Pulumi maintains resource state to track dependencies and detect changes.

### Handling errors and failures

Providers should report meaningful error messages. It’s important to handle transient failures and make operations [idempotent](https://en.wikipedia.org/wiki/Idempotence) to avoid inconsistent states.

### The provider schema

A provider's [package schema](/docs/iac/guides/building-extending/packages/schema/) defines the resources, their input and output properties, descriptions, and configuration options. This schema enables Pulumi to generate SDKs for multiple languages and ensures consistency across them, as well as providing documentation.

{{% notes type="info" %}}

The [Pulumi Go Provider SDK](/docs/iac/guides/building-extending/packages/pulumi-go-provider-sdk/) generates most of the schema automatically, so you don't need to hand-author a `schema.json` file. See [Multi-language support](#multi-language-support) for how to inspect the generated schema.

{{% /notes %}}

## Language support and the Pulumi Go Provider SDK

Pulumi providers can be written in any language that supports gRPC, and used in any Pulumi program regardless of that program's language. The provider [architecture](/docs/iac/guides/building-extending/providers/provider-architecture/) has multiple layers. Layer 3 is the [Pulumi Go Provider SDK](/docs/iac/guides/building-extending/packages/pulumi-go-provider-sdk/)—the most streamlined approach for Go. Layer 2 lets you implement the gRPC interface directly in [Python](/docs/iac/guides/building-extending/providers/implementers/python/), Go, TypeScript, or any language with gRPC support.

We recommend using the Pulumi Go Provider SDK for Go providers, as it handles protocol complexity and generates schemas automatically. For other languages, or when you need full control over your schema and data structure mappings, use the [direct implementation](/docs/iac/guides/building-extending/providers/implementers/) approach.

This guide focuses on building a custom resource. For the library's full capabilities—including [functions](/docs/iac/concepts/functions/) and [components](/docs/iac/concepts/components/), the built-in testing framework, and its internal architecture—see the [Pulumi Go Provider SDK](/docs/iac/guides/building-extending/packages/pulumi-go-provider-sdk/) overview.

## Example: Build a custom `file` provider

This example walks through the implementation of a provider using the Pulumi Provider SDK. The [`file` provider](https://github.com/pulumi/pulumi-go-provider/blob/main/examples/file/main.go) demonstrates how to manage local files as resources within Pulumi. It's a minimal but powerful illustration of the provider development process.

### Features of the `file` provider

The `file` provider can be used to create and modify a local file. Here's an example of how to use it in a Pulumi program:

```yaml
resources:
  managedFile:
    type: file:File
    properties:
      path: ${pulumi.cwd}/managed.txt
      content: |
        An important piece of information
```

This example creates a new resource called `managedFile` of type `file:File`, specifying the path to write it to and the contents that should be in it. During an update, Pulumi uses the `file` provider to ensure the file exists and has the specified contents.

Next, create the `file` provider that implements this.

### Set up the project

Since the provider is a separate code project from your Pulumi programs, the first step is to create a new directory for the provider code.

```sh
$ mkdir file-provider
$ cd file-provider
```

#### Create `go.mod` file

The `go.mod` file defines the Go project. It sets up the name of the Go module, the runtime requirements, and the module dependencies. We need the Pulumi Provider SDK (aka `github.com/pulumi/pulumi-go-provider`) as well as the standard Pulumi SDK (aka `github.com/pulumi/pulumi/sdk/v3`).

***Example**: `go.mod`*

```go
module example.com/file-provider

go 1.26.6

require (
	github.com/pulumi/pulumi-go-provider v1.7.0
	github.com/pulumi/pulumi/sdk/v3 v3.271.0
)
```

You'll download these dependencies after you write the provider code.

#### Create `PulumiPlugin.yaml` file

The only other file you'll need is the `PulumiPlugin.yaml` file. This tells Pulumi two things: that this code can be loaded as a provider plugin, and what runtime environment to use for that.

***Example:** `PulumiPlugin.yaml`*

```yaml
runtime: go
```

### Implement the interface

To implement the provider, first create a file called `main.go` with the following contents:

***Example:** `main.go`*

```go
package main

import (
	"context"
	"fmt"
	"os"

	p "github.com/pulumi/pulumi-go-provider"
	"github.com/pulumi/pulumi-go-provider/infer"
	"github.com/pulumi/pulumi/sdk/v3/go/property"
)

func main() {
	provider, err := infer.NewProviderBuilder().
		WithResources(
			infer.Resource(File{}),
		).
		WithNamespace("example").
		Build()

	if err != nil {
		fmt.Fprintf(os.Stderr, "Error: %s", err.Error())
		os.Exit(1)
	}

	err = provider.Run(context.Background(), "file", "0.1.0")

	if err != nil {
		fmt.Fprintf(os.Stderr, "Error: %s", err.Error())
		os.Exit(1)
	}
}

type File struct{}

func (f *File) Annotate(a infer.Annotator) {
	a.Describe(&f, "A file projected into a pulumi resource")
}

type FileArgs struct {
	Path    string `pulumi:"path,optional"`
	Force   bool   `pulumi:"force,optional"`
	Content string `pulumi:"content"`
}

func (f *FileArgs) Annotate(a infer.Annotator) {
	a.Describe(&f.Content, "The content of the file.")
	a.Describe(&f.Force, "If an already existing file should be deleted if it exists.")
	a.Describe(&f.Path, "The path of the file. This defaults to the name of the pulumi resource.")
}

type FileState struct {
	Path    string `pulumi:"path"`
	Force   bool   `pulumi:"force"`
	Content string `pulumi:"content"`
}

func (f *FileState) Annotate(a infer.Annotator) {
	a.Describe(&f.Content, "The content of the file.")
	a.Describe(&f.Force, "If an already existing file should be deleted if it exists.")
	a.Describe(&f.Path, "The path of the file.")
}

func (File) Create(ctx context.Context, req infer.CreateRequest[FileArgs]) (resp infer.CreateResponse[FileState], err error) {
	if !req.Inputs.Force {
		_, err := os.Stat(req.Inputs.Path)
		if !os.IsNotExist(err) {
			return resp, fmt.Errorf("file already exists; pass force=true to override")
		}
	}

	if req.DryRun { // Don't do the actual creating if in preview
		return infer.CreateResponse[FileState]{ID: req.Inputs.Path}, nil
	}

	f, err := os.Create(req.Inputs.Path)
	if err != nil {
		return resp, err
	}
	defer f.Close()
	n, err := f.WriteString(req.Inputs.Content)
	if err != nil {
		return resp, err
	}
	if n != len(req.Inputs.Content) {
		return resp, fmt.Errorf("only wrote %d/%d bytes", n, len(req.Inputs.Content))
	}
	return infer.CreateResponse[FileState]{
		ID: req.Inputs.Path,
		Output: FileState{
			Path:    req.Inputs.Path,
			Force:   req.Inputs.Force,
			Content: req.Inputs.Content,
		},
	}, nil
}

func (File) Delete(ctx context.Context, req infer.DeleteRequest[FileState]) (infer.DeleteResponse, error) {
	err := os.Remove(req.State.Path)
	if os.IsNotExist(err) {
		p.GetLogger(ctx).Warningf("file %q already deleted", req.State.Path)
		err = nil
	}
	return infer.DeleteResponse{}, err
}

func (File) Check(ctx context.Context, req infer.CheckRequest) (infer.CheckResponse[FileArgs], error) {
	if _, ok := req.NewInputs.GetOk("path"); !ok {
		req.NewInputs = req.NewInputs.Set("path", property.New(req.Name))
	}
	args, f, err := infer.DefaultCheck[FileArgs](ctx, req.NewInputs)

	return infer.CheckResponse[FileArgs]{
		Inputs:   args,
		Failures: f,
	}, err
}

func (File) Update(ctx context.Context, req infer.UpdateRequest[FileArgs, FileState]) (infer.UpdateResponse[FileState], error) {
	if req.DryRun { // Don't do the update if in preview
		return infer.UpdateResponse[FileState]{}, nil
	}

	_, statErr := os.Stat(req.State.Path)
	if req.State.Content != req.Inputs.Content || os.IsNotExist(statErr) {
		f, err := os.Create(req.State.Path)
		if err != nil {
			return infer.UpdateResponse[FileState]{}, err
		}
		defer f.Close()
		n, err := f.WriteString(req.Inputs.Content)
		if err != nil {
			return infer.UpdateResponse[FileState]{}, err
		}
		if n != len(req.Inputs.Content) {
			return infer.UpdateResponse[FileState]{}, fmt.Errorf("only wrote %d/%d bytes", n, len(req.Inputs.Content))
		}
	}

	return infer.UpdateResponse[FileState]{
		Output: FileState{
			Path:    req.Inputs.Path,
			Force:   req.Inputs.Force,
			Content: req.Inputs.Content,
		},
	}, nil
}

func (File) Diff(ctx context.Context, req infer.DiffRequest[FileArgs, FileState]) (infer.DiffResponse, error) {
	diff := map[string]p.PropertyDiff{}
	if req.Inputs.Content != req.State.Content {
		diff["content"] = p.PropertyDiff{Kind: p.Update}
	}
	if req.Inputs.Force != req.State.Force {
		diff["force"] = p.PropertyDiff{Kind: p.Update}
	}
	if req.Inputs.Path != req.State.Path {
		diff["path"] = p.PropertyDiff{Kind: p.UpdateReplace}
	} else {
		_, err := os.Stat(req.Inputs.Path)
		if os.IsNotExist(err) {
			diff["path"] = p.PropertyDiff{Kind: p.Add}
		}
	}
	return infer.DiffResponse{
		DeleteBeforeReplace: true,
		HasChanges:          len(diff) > 0,
		DetailedDiff:        diff,
	}, nil
}

func (File) Read(ctx context.Context, req infer.ReadRequest[FileArgs, FileState]) (infer.ReadResponse[FileArgs, FileState], error) {
	path := req.ID
	byteContent, err := os.ReadFile(path)
	if err != nil {
		return infer.ReadResponse[FileArgs, FileState]{}, err
	}
	content := string(byteContent)
	return infer.ReadResponse[FileArgs, FileState]{
		ID: path,
		Inputs: FileArgs{
			Path:    path,
			Force:   req.State.Force,
			Content: content,
		},
		State: FileState{
			Path:    path,
			Force:   req.State.Force,
			Content: content,
		},
	}, nil
}

func (File) WireDependencies(f infer.FieldSelector, args *FileArgs, state *FileState) {
	f.OutputField(&state.Content).DependsOn(f.InputField(&args.Content))
	f.OutputField(&state.Force).DependsOn(f.InputField(&args.Force))
	f.OutputField(&state.Path).DependsOn(f.InputField(&args.Path))
}
```

Now that the code exists, download the dependencies and record their checksums in `go.sum`:

```sh
$ go mod tidy
```

The [detailed breakdown](#detailed-breakdown-of-provider-implementation) below walks through this code. First, try it in a Pulumi program.

### Use the provider in a Pulumi program

First, create a Pulumi program that uses our new provider:

```sh
$ cd ..
$ mkdir use-file-provider
$ cd use-file-provider
$ pulumi new yaml
```

This initializes a minimal YAML program. Modify the default `Pulumi.yaml` file:

***Example:** The `Pulumi.yaml` file*

```yaml
name: use-file-provider
runtime: yaml

plugins:
  providers:
    - name: file
      path: ../file-provider

resources:
  managedFile:
    type: file:File
    properties:
      path: ${pulumi.cwd}/managed.txt
      content: |
        An important piece of information
```

Save that and then run `pulumi up`:

```sh
$ pulumi up
...

     Type                 Name                   Status
 +   pulumi:pulumi:Stack  use-file-provider-dev  created (2s)
 +   └─ file:index:File   managedFile            created (0.06s)

Resources:
    + 2 created
```

If all went well, you should see a new file created called `managed.txt` with the contents `An important piece of information`.

You can verify this using `cat`:

```sh
$ cat managed.txt
An important piece of information
```

### Detailed breakdown of provider implementation

#### Preamble and dependencies

Like any other Go language module, you start with a `package` declaration and `import` block. Here we are adding a few important packages from the base library (`context`, `fmt`, and `os`) which will help us with file operations, and a selection of imports from the Pulumi Provider SDK.

```go
package main

import (
	"context"
	"fmt"
	"os"

	p "github.com/pulumi/pulumi-go-provider"
	"github.com/pulumi/pulumi-go-provider/infer"
	"github.com/pulumi/pulumi/sdk/v3/go/property"
)
```

#### Provider entrypoint and identity definitions

The next section involves defining the `main()` entrypoint function and using `infer.NewProviderBuilder()` to construct the provider instance.

The entry point uses `provider.Run(...)` to launch the provider process. It takes as arguments the name and version of the provider. Note that the name and version here will be what your end-user sees in the Pulumi program and should be unique to avoid confusion.

Building the provider instance with `infer.NewProviderBuilder(...)` uses a fluent-programming style, setting various configuration options via a chain of methods starting with the word `.With...`. In this example, we use `.WithResources` to export the `File` resource, and `.WithNamespace` to set the namespace that the generated language-specific SDKs will use. The namespace is used as a grouping of your organization's packages. We suggest using something like your GitHub organization name. If not provided, default value will be `pulumi`, which is intended for our first-party packages.

Finally, calling `.Build()` will return the provider instance.

```go
func main() {
	provider, err := infer.NewProviderBuilder().
		WithResources(
			infer.Resource(File{}),
		).
		WithNamespace("example").
		Build()

	if err != nil {
		fmt.Fprintf(os.Stderr, "Error: %s", err.Error())
		os.Exit(1)
	}

	err = provider.Run(context.Background(), "file", "0.1.0")

	if err != nil {
		fmt.Fprintf(os.Stderr, "Error: %s", err.Error())
		os.Exit(1)
	}
}
```

#### Define the `File` resource and implement the provider interface

Next, define the `File` resource. Start with an empty struct to define the type. Then add a description to the resource using `Annotate`.

```go
type File struct{}

func (f *File) Annotate(a infer.Annotator) {
	a.Describe(&f, "A file projected into a pulumi resource")
}
```

#### Define the resource arguments

Every resource needs to define the arguments used to configure it. These are done in a separate arguments type. Here we define the file path, contents, and if an existing file should be overwritten or not.

In the struct we use tags prefixed with `pulumi:` to define the language-neutral argument names. This is an important part of the Pulumi developer experience for the users of your provider. We advise using [camelCase](https://en.wikipedia.org/wiki/Camel_case) naming to provide a consistent experience across all of Pulumi's authoring languages. This is also where you can indicate if an argument is optional.

After defining the arguments, describe them using the `Annotator` from the `infer` library. This will provide context-sensitive information to developers when authoring in Pulumi with your provider.

```go
type FileArgs struct {
	Path    string `pulumi:"path,optional"`
	Force   bool   `pulumi:"force,optional"`
	Content string `pulumi:"content"`
}

func (f *FileArgs) Annotate(a infer.Annotator) {
	a.Describe(&f.Content, "The content of the file.")
	a.Describe(&f.Force, "If an already existing file should be deleted if it exists.")
	a.Describe(&f.Path, "The path of the file. This defaults to the name of the pulumi resource.")
}
```

#### Define the resource state

A resource needs to declare and manage its own state within Pulumi, so that Pulumi knows when to perform the create or update operations. Here we define a `FileState` type that indicates the necessary fields to manage. In this case, the state closely matches the creation arguments, but this may not always be the case.

As before, the tags in the struct specify the language-neutral property name to store, and we provide descriptions via annotations.

```go
type FileState struct {
	Path    string `pulumi:"path"`
	Force   bool   `pulumi:"force"`
	Content string `pulumi:"content"`
}

func (f *FileState) Annotate(a infer.Annotator) {
	a.Describe(&f.Content, "The content of the file.")
	a.Describe(&f.Force, "If an already existing file should be deleted if it exists.")
	a.Describe(&f.Path, "The path of the file.")
}
```

#### Implement the resource CRUD operations

Here's where the business logic of the resource operations happens. This example implements the full interface, with custom implementations for `Create`, `Read`, `Update`, `Delete`, `Check`, and `Diff`. However, `Create` is the only required function: the Pulumi Provider SDK provides default implementations for `Read`, `Delete`, `Check`, and `Diff`. `Update` has no default; without it, any change to the resource's inputs replaces the resource instead of updating it in place. Often, you only need to implement a few of these functions to meet your business goals.

##### The `Create` operation

The `Create` operation handles the logic of determining if the resource exists or not, and if not, it creates it using the provided argument context. In many providers this is where you would interact with external cloud APIs, databases, and other systems. In this example, the provider interacts with the local filesystem using calls to Go's `os` library.

First, we check to see if the user configured the `force` option. We can access that through the `req.Inputs` collection, which will be an instance of `FileArgs`. If `force` is true, we don't need to check to see if the file exists, otherwise, use `os.Stat` and `os.IsNotExist` to see if the specified directory and filename already exist. If it does, we exit early with an error. This will let Pulumi know that the create operation failed, and it will be propagated up to the end user via the console/log output.

To return an error, we return a null `CreateResponse` instance with an error string. The Provider SDK functions use a request and response pattern for each operation, parameterized by the argument and state types. The next piece of logic checks `req.DryRun` to see if we are in a *preview* mode or an *update* mode. If we are in preview mode, don't take any actions that would mutate the state; return early instead.

Next, implement the core logic of writing to the filesystem using the base library functions.

Finally, the last thing to do is construct the response object for the Create operation, setting the unique ID for the resource, and the new resource state values as outputs. Returning that response object without errors lets the Pulumi engine know that this operation was successful. Recording the state will be handled by the Pulumi engine.

```go
func (File) Create(ctx context.Context, req infer.CreateRequest[FileArgs]) (resp infer.CreateResponse[FileState], err error) {
	if !req.Inputs.Force {
		_, err := os.Stat(req.Inputs.Path)
		if !os.IsNotExist(err) {
			return resp, fmt.Errorf("file already exists; pass force=true to override")
		}
	}

	if req.DryRun { // Don't do the actual creating if in preview
		return infer.CreateResponse[FileState]{ID: req.Inputs.Path}, nil
	}

	f, err := os.Create(req.Inputs.Path)
	if err != nil {
		return resp, err
	}
	defer f.Close()
	n, err := f.WriteString(req.Inputs.Content)
	if err != nil {
		return resp, err
	}
	if n != len(req.Inputs.Content) {
		return resp, fmt.Errorf("only wrote %d/%d bytes", n, len(req.Inputs.Content))
	}
	return infer.CreateResponse[FileState]{
		ID: req.Inputs.Path,
		Output: FileState{
			Path:    req.Inputs.Path,
			Force:   req.Inputs.Force,
			Content: req.Inputs.Content,
		},
	}, nil
}
```

##### The `Delete` operation

The `Delete` operation removes a resource safely. This operation follows a similar pattern to `Create`, but instead of a `CreateRequest`/`CreateResponse` we have `DeleteRequest`/`DeleteResponse`.

One new concept introduced in this example function is the use of the Pulumi logger. Calling `p.GetLogger(ctx)` gets you a logger with a familiar interface. This is how you might pass informational messages and warnings to the user without throwing an error.

```go
func (File) Delete(ctx context.Context, req infer.DeleteRequest[FileState]) (infer.DeleteResponse, error) {
	err := os.Remove(req.State.Path)
	if os.IsNotExist(err) {
		p.GetLogger(ctx).Warningf("file %q already deleted", req.State.Path)
		err = nil
	}
	return infer.DeleteResponse{}, err
}
```

##### The `Check` operation

The `Check` operation is used to validate the inputs to a resource, including logic for setting sensible defaults or otherwise mutating the inputs before they are passed to the other functions.

```go
func (File) Check(ctx context.Context, req infer.CheckRequest) (infer.CheckResponse[FileArgs], error) {
	if _, ok := req.NewInputs.GetOk("path"); !ok {
		req.NewInputs = req.NewInputs.Set("path", property.New(req.Name))
	}
	args, f, err := infer.DefaultCheck[FileArgs](ctx, req.NewInputs)

	return infer.CheckResponse[FileArgs]{
		Inputs:   args,
		Failures: f,
	}, err
}
```

##### The `Update` operation

The `Update` operation modifies the resource with new values. After checking to see if we are in a preview mode or not, it overwrites the file with the new contents. `Diff` also reports an update when only `force` changes, so `Update` compares the input contents to the current state and skips the write when they match and the file still exists.

```go
func (File) Update(ctx context.Context, req infer.UpdateRequest[FileArgs, FileState]) (infer.UpdateResponse[FileState], error) {
	if req.DryRun { // Don't do the update if in preview
		return infer.UpdateResponse[FileState]{}, nil
	}

	_, statErr := os.Stat(req.State.Path)
	if req.State.Content != req.Inputs.Content || os.IsNotExist(statErr) {
		f, err := os.Create(req.State.Path)
		if err != nil {
			return infer.UpdateResponse[FileState]{}, err
		}
		defer f.Close()
		n, err := f.WriteString(req.Inputs.Content)
		if err != nil {
			return infer.UpdateResponse[FileState]{}, err
		}
		if n != len(req.Inputs.Content) {
			return infer.UpdateResponse[FileState]{}, fmt.Errorf("only wrote %d/%d bytes", n, len(req.Inputs.Content))
		}
	}

	return infer.UpdateResponse[FileState]{
		Output: FileState{
			Path:    req.Inputs.Path,
			Force:   req.Inputs.Force,
			Content: req.Inputs.Content,
		},
	}, nil
}
```

##### The `Diff` operation

The `Diff` operation compares a resource's recorded state (if any) to the current input values for the resource, to determine what kind of changes need to be made. The `diff` object is a map of property names to the kind of diff operation (if any) that a property needs to have made. The logic of this function is straightforward: compare `req.Inputs.<propertyName>` to `req.State.<propertyName>` and if they aren't equal, add to the diff that this property needs to be updated using `p.PropertyDiff{Kind: p.Update}`. Only include the properties that need to change in the `diff` map. If the path hasn't changed but the file no longer exists on disk, `Diff` reports `path` as added so that `Update` recreates the file. Finally return a `DiffResponse` containing the `diff` map, and set a few other options to configure the update behavior.

```go
func (File) Diff(ctx context.Context, req infer.DiffRequest[FileArgs, FileState]) (infer.DiffResponse, error) {
	diff := map[string]p.PropertyDiff{}
	if req.Inputs.Content != req.State.Content {
		diff["content"] = p.PropertyDiff{Kind: p.Update}
	}
	if req.Inputs.Force != req.State.Force {
		diff["force"] = p.PropertyDiff{Kind: p.Update}
	}
	if req.Inputs.Path != req.State.Path {
		diff["path"] = p.PropertyDiff{Kind: p.UpdateReplace}
	} else {
		_, err := os.Stat(req.Inputs.Path)
		if os.IsNotExist(err) {
			diff["path"] = p.PropertyDiff{Kind: p.Add}
		}
	}
	return infer.DiffResponse{
		DeleteBeforeReplace: true,
		HasChanges:          len(diff) > 0,
		DetailedDiff:        diff,
	}, nil
}
```

##### The `Read` operation

The `Read` operation fetches the resource, e.g. to refresh the live state. The `ReadRequest` has a `ID` property that can be used, in this case, to determine the path to the file, and the base library functions can be used to read the file from disk, populating the `Content` field.

```go
func (File) Read(ctx context.Context, req infer.ReadRequest[FileArgs, FileState]) (infer.ReadResponse[FileArgs, FileState], error) {
	path := req.ID
	byteContent, err := os.ReadFile(path)
	if err != nil {
		return infer.ReadResponse[FileArgs, FileState]{}, err
	}
	content := string(byteContent)
	return infer.ReadResponse[FileArgs, FileState]{
		ID: path,
		Inputs: FileArgs{
			Path:    path,
			Force:   req.State.Force,
			Content: content,
		},
		State: FileState{
			Path:    path,
			Force:   req.State.Force,
			Content: content,
		},
	}, nil
}
```

#### Managing resource output fields

Finally, `WireDependencies` specifies the dependencies between inputs and outputs: each output field declares which input it depends on, so whether an output is secret or computed follows from the inputs it depends on. The outputs themselves are defined by the `FileState` type.

```go
func (File) WireDependencies(f infer.FieldSelector, args *FileArgs, state *FileState) {
	f.OutputField(&state.Content).DependsOn(f.InputField(&args.Content))
	f.OutputField(&state.Force).DependsOn(f.InputField(&args.Force))
	f.OutputField(&state.Path).DependsOn(f.InputField(&args.Path))
}
```

<!-- TODO: write this section

### Testing with the SDK

 -->

### Multi-language support

In the [`file` provider example](#example-build-a-custom-file-provider), you created a provider in Go and used it in YAML, which works by default without any extra steps. However, if you would like to use your provider from the other Pulumi authoring languages (e.g. TypeScript, Python, Java, Go, C#) it will be necessary to generate SDKs for each target language.

The Pulumi Provider SDK streamlines this process. The following command generates language SDKs for all supported languages:

```sh
pulumi package gen-sdk <path-to-provider>
```

See [`pulumi package gen-sdk --help`](/docs/iac/cli/commands/pulumi_package_gen-sdk/) for more options. To publish those SDKs to npm, PyPI, NuGet, Maven, and Go modules, see [Pre-publishing SDKs](/docs/iac/guides/building-extending/packages/pre-publishing-sdks/).

{{% notes type="info" %}}

Historically, Pulumi providers required a `schema.json` file. This is now generated on the fly by the Pulumi Provider SDK and so you don't need to have this file on disk to use the provider. If you would like to do so, e.g., for debugging purposes, you can use [`pulumi package get-schema <path-to-provider>`](/docs/iac/cli/commands/pulumi_package_get-schema/).

{{% /notes %}}

<!-- TODO: Add example of using the file provider in all target languages in a chooser. -->

## Packaging and publishing

Using a provider from another directory on your local filesystem is the easiest way to develop a new custom provider. However, once you're ready to share with others at your company, or with the world, you'll need to explore how to publish and package your provider for consumption. Options range from hosting either publicly or privately in GitHub and GitLab, to using a private registry within Pulumi Cloud, or publishing to the public Pulumi Registry.

See the [Pulumi package authoring guide](/docs/iac/guides/building-extending/packages/publishing-packages/) for full details.
