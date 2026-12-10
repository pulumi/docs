---
title: "The Infrastructure Interface AI Agents Need"
date: 2026-12-10T09:00:00-08:00
draft: false
meta_desc: "AI agents need infrastructure they can read as typed data, preview as structured output, and test before apply. Here is how that interface works in practice."
feature_image: feature.png
authors:
    - joe-duffy
tags:
    - ai
    - ai-agents
    - infrastructure-as-code
    - testing
category: perspectives
schema_type: auto
faq_schema: true

# Social media copy — auto-posted to X, LinkedIn, and Bluesky when merged to master.
# Character limits: X ~280, Bluesky 300, LinkedIn 3000. Leave blank to skip a platform.
social:
    twitter: |
        An AI agent working on infrastructure needs three things: resources it can read as typed data, previews it can parse as JSON, and tests it can run before anything touches the cloud.

        Here is how each layer works and where errors surface.
    linkedin: |
        Conversations about AI agents and infrastructure usually focus on the model. The interface the agent works through matters too.

        With typed resources, structured previews, and unit tests, an agent can check its own work at every step: compile, test, preview, policy, review, apply.

        In this post we walk through what each layer gives an agent, where errors surface, and what platform teams can change first.
    bluesky: |
        What interface does an AI agent need to work on infrastructure safely? Typed resources, structured previews, and tests it can run before apply.

        A walkthrough of each layer and where errors surface.
---

An AI agent needs an infrastructure interface it can read as typed data, check before it runs anything, and test in a loop. Typed resources in a general-purpose language such as TypeScript or Python, structured previews, and unit tests provide that interface. Scraped CLI output and configuration files read as plain text leave an agent inferring what the tool meant.

<!--more-->

We [laid out our view of agentic infrastructure](/blog/the-agentic-infrastructure-era/) earlier this year: infrastructure maps well into code space, and code comes with compilers, linters, and test suites that give an agent a closed, verifiable loop. This post goes one level down and looks at the interface itself. When an agent edits infrastructure, what exactly does it read, where do its mistakes show up, and how does it know it is done?

## What does an agent need from an infrastructure interface that a human doesn't?

An agent needs an interface that is machine-checkable at every step, because it has no intuition to fall back on. The interface has to carry the meaning explicitly, because the agent acts on whatever the tool returned.

In practice that comes down to four properties:

1. **Typed inputs.** The agent should be told, before it runs anything, that a field is a number, that a property is required, or that a resource does not have the attribute it just referenced.
2. **Structured output.** A preview or a failure should arrive as data with named fields.
3. **Early failure.** Every error that can be caught without touching the cloud should be caught without touching the cloud.
4. **A cheap way to test.** The agent should be able to assert behavior in seconds, in-process, many times per task.

Humans benefit from all four as well. A person compensates when they are missing by reading the docs, squinting at the diff, and asking a colleague. An agent that lacks them keeps going. Two other posts cover the surrounding pieces: [better CLI interactions for agents and humans](/blog/better-cli-interactions-for-agents-and-humans/) covers the command-line side, and [the Pulumi MCP server](/blog/mcp-server-ai-assistants/) covers schema lookup and previews through tools.

## What goes wrong when an agent scrapes CLI output?

Human-oriented output is written for people to read, so scraping it is fragile. Column widths can shift, colors add escape codes, long values can be truncated, and wording can change between releases. A regular expression written against last month's output can silently stop matching, and the agent concludes that nothing changed.

A text summary such as "3 to create, 1 to replace" tells the agent how many changes there are, but not which resource is being replaced, which property forced the replacement, or whether that resource holds data. The agent has to infer those facts from names, and names mislead.

The fix is `--json`. `pulumi preview --json` emits a single JSON document. It contains the list of steps, the change summary with counts per operation, diagnostics, and for each step the operation, the resource URN, the provider, the old and new state, and a detailed diff keyed by property path. The same `--json` flag is available on `up`, `destroy`, `refresh`, `stack output`, and `config`. For how agents use JSON output and other agent-oriented CLI features, see the [CLI for agents](/docs/ai/concepts/cli-for-agents/) documentation.

Terraform offers a comparable capability: `terraform show -json` on a saved plan gives machine-readable resource changes. Both ecosystems have structured output, so the remaining question is what the agent reads and checks before it gets to the plan.

## What does an agent miss when values are resolved only at plan time?

When a tool evaluates configuration at plan time, an agent reading the file sees expressions, and the values are computed later by the evaluator. In Terraform, the number of buckets that `count = length(var.regions)` creates, the keys that a `for_each` produces, and the value that comes out of a module are all decided at plan time by Terraform's evaluator. Neither the agent nor a regular expression can see them in the file.

Here is a Terraform security group edit where the interesting data lives somewhere other than the file being edited:

```hcl
variable "allowed_cidrs" {
  type = list(string)
}

resource "aws_security_group_rule" "https" {
  for_each          = toset(var.allowed_cidrs)
  type              = "ingress"
  from_port         = 443
  to_port           = 443
  protocol          = "tcp"
  cidr_blocks       = [each.value]
  security_group_id = module.network.web_sg_id
}
```

To answer "does this open port 443 to the world?" the agent needs the value of `var.allowed_cidrs`, which is set in a `.tfvars` file or a pipeline variable, and the value of `module.network.web_sg_id`, which comes from another module's outputs. The file in front of the agent does not contain the answer. An agent can run `terraform plan` and read the JSON, which works, but that is the slow, late step in the loop. We would like the agent to find out sooner.

This is a property of plan-time evaluation in a tool, not a judgment on the HCL language, which Pulumi supports too (see [HCL vs. Pulumi](/blog/hcl-vs-pulumi/) for how the two tools differ). The relevant detail is that the more of a program's meaning sits outside the text an agent edits, the longer the agent waits on a plan to learn what its edit did. Terraform does give agents good tools for the earlier gates, including `terraform validate` for offline schema checks and `terraform providers schema -json` for provider schemas.

## What does a typed-resource interface give an agent?

With Pulumi, the agent gets a declared schema for every resource and a compiler that checks every edit. Pulumi resources are objects in a general-purpose language: TypeScript, Python, Go, .NET, or Java. The [language SDKs](/docs/iac/languages-sdks/) are generated from each provider's schema, so every resource has declared input and output types, and the editor, the compiler, and the agent all see the same definitions.

Here is the same kind of change in TypeScript, with the CIDR list coming from stack configuration:

```typescript
import * as aws from "@pulumi/aws";
import * as pulumi from "@pulumi/pulumi";

const config = new pulumi.Config();
const allowedCidrs = config.getObject<string[]>("allowedCidrs") ?? ["10.0.0.0/16"];

export const web = new aws.ec2.SecurityGroup("web", {
    ingress: [{
        protocol: "tcp",
        fromPort: 443,
        toPort: 443,
        cidrBlocks: allowedCidrs,
    }],
});
```

The configured values are just as invisible to the agent here as they are in the Terraform version. What differs is the shape. `allowedCidrs` is declared as `string[]`, `web` is a typed object, and every property the agent touches has a declared type. Suppose the agent slips and writes `fromPort: "443"`. The next compile reports:

```
error TS2322: Type 'string' is not assignable to type 'Input<number>'.
```

That error arrives in milliseconds, names the property, and states the expected type. The agent fixes it without leaving the edit loop. The same mistake in Terraform is often converted silently, and schema-level mistakes such as an unknown attribute surface at `terraform validate`, which is also offline and fast. The typed version covers a wider range of mistakes in the language's own tooling (in Python, run a checker such as pyright to get the same result).

Because the program is ordinary code, the agent can also reason locally. A shared network component is a function or class with a typed signature, so the agent sees which arguments it takes and what it returns. General-purpose languages give an agent loops, functions, packages, and type checkers that it already uses elsewhere in the codebase. As Ewan Dawson, CTO of Compostable AI, put it in our [software factory post](/blog/seven-rules-ai-native-software-factory/): "I don't actually care if it's HCL or TypeScript, as long as my software development agents can write it. And they do a better job with TypeScript than HCL." That is one practitioner's experience. We are not aware of a head-to-head measurement, and we do not claim a measured gap.

Pulumi also supports YAML and HCL programs, and they are first-class options for teams that prefer them. The compile-time checks and mock-based unit tests described here apply to the general-purpose languages, while YAML and HCL programs rely on previews, policy, and integration tests.

## How do structured previews close the loop?

A structured preview lets the agent turn "did I break anything?" into an assertion. After the code compiles, the agent runs `pulumi preview --json` and reads the result as data. Here is an illustrative, trimmed example of what the document looks like (real output includes more fields per step):

```json
{
  "changeSummary": { "same": 14, "create": 1, "replace": 1 },
  "steps": [
    {
      "op": "replace",
      "urn": "urn:pulumi:prod::app::aws:rds/instance:Instance::db",
      "provider": "urn:pulumi:prod::app::pulumi:providers:aws::default",
      "replaceReasons": ["storageEncrypted"],
      "detailedDiff": {
        "storageEncrypted": { "kind": "update-replace" }
      }
    }
  ],
  "diagnostics": []
}
```

An agent can check this against rules written in code. For example: no `replace`, `delete`, `create-replacement`, or `delete-replaced` step may target a stateful resource type unless a human approved it. In the snippet above, that rule fires, and the agent stops and asks instead of proceeding. A text summary that said "1 to replace" would leave the agent guessing whether that one resource mattered.

The [`pulumi preview` reference](/docs/iac/cli/commands/pulumi_preview/) lists the flags, including `--json`. If you embed Pulumi in your own service or agent runtime, the [Automation API](/docs/iac/concepts/automation-api/) offers a strongly typed SDK for running previews and updates from your application, so you do not build CLI commands and parse their output yourself. Per-step detail comes from the `--json` output or the engine's event stream, so treat the preview document as the source of truth for what will change.

## Why do tests matter more for agents than for humans?

Tests matter more for agents because they hold the rules the agent cannot remember. The agent reads the repository fresh each session, so a rule that lives in a test gets run on every change, and a rule that lives in someone's head does not.

Pulumi programs can be unit tested with mocks, so tests run in-process with no cloud account and finish in seconds. The mocks are available in the general-purpose language runtimes (`pulumi.runtime.setMocks` in TypeScript, `set_mocks` in Python), and the [unit testing guide](/docs/iac/guides/testing/unit/) walks through the pattern. Here is a test for the security group above, written in jest, a framework agents already know well:

```typescript
import * as aws from "@pulumi/aws";
import * as pulumi from "@pulumi/pulumi";

pulumi.runtime.setMocks({
    newResource: (args) => ({ id: `${args.name}-id`, state: args.inputs }),
    call: (args) => args.inputs,
});

describe("web security group", () => {
    it("never opens ingress to the world", async () => {
        const { web } = await import("./index");
        const rules = await new Promise<aws.types.output.ec2.SecurityGroupIngress[]>(
            (resolve) => web.ingress.apply(resolve));
        for (const rule of rules) {
            expect(rule.cidrBlocks ?? []).not.toContain("0.0.0.0/0");
            expect(rule.ipv6CidrBlocks ?? []).not.toContain("::/0");
        }
    });
});
```

Terraform has its own testing story too: `terraform test` and `.tftest.hcl` files since v1.6, with provider mocking in later releases. The difference is the authoring surface. Pulumi tests in the general-purpose languages use the language's own test frameworks (jest, pytest, `go test`) and tooling.

Tests cover the rules your team wrote down for one program. [Policy as code](/docs/discovery-governance/concepts/policy-as-code/) applies organization-wide rules during preview and update, before resources change, so an agent hits the same guardrails a human would. Policy results are not part of the `preview --json` document, so an agent should treat a non-zero exit code and the error text as the policy signal.

## What does the full agent loop look like?

The loop is a sequence of gates, each of which fails faster and cheaper than the one after it. The agent only reaches the cloud when every earlier gate has passed:

```mermaid
flowchart LR
    A[Edit program] --> B[Type check]
    B --> C[Unit tests]
    C --> D[preview --json]
    D --> E[Policy checks]
    E --> F[Human review]
    F --> G[pulumi up]
    B -. type error .-> A
    C -. failing test .-> A
    D -. unexpected replace .-> A
    E -. violation .-> A
```

Each backward arrow is a point where the agent gets structured feedback and corrects itself without a human in the loop. The comparison below shows how three interface styles stack up on the properties from the first section:

| | CLI scraping | Plan-time evaluated config (Terraform) | Typed program |
|---|---|---|---|
| What the agent reads | Formatted text meant for people | Expressions that an evaluator resolves later | Typed objects and declared signatures |
| When errors surface | At apply, or when output stops matching | At `validate` for schema errors, at plan for value-dependent errors | At compile time, then test, then preview |
| Testability | Needs a live environment | Plan-based checks and `terraform test` (with provider mocks in later releases) | In-process unit tests with mocks in jest, pytest, or `go test` |
| Format stability | Changes between releases | Stable syntax, values resolved elsewhere | Versioned SDK types |

## What should platform teams change first?

Start with the gates that give the agent the cheapest feedback, and work toward the more expensive ones. A reasonable order:

1. **Make the agent's feedback machine-readable.** Have your agent runtime call commands with `--json` and parse the result, rather than reading terminal output.
2. **Turn on strict type checking** in the infrastructure project, so type errors fail the build.
3. **Write unit tests for your rules**, starting with the three or four mistakes that would hurt most: public ingress, unencrypted storage, replacement of stateful resources.
4. **Add preview assertions** that read the `--json` document and block replaces and deletes on stateful resource types without approval.
5. **Enforce policy** during preview, so the rules apply to agents and people alike, and have the agent read the exit code and error text when a policy fails.
6. **Keep a human review step** before `pulumi up` for anything an agent proposes in production, and loosen it only as the gates earn trust.

If your agents run inside your own service, the [Automation API](/docs/iac/concepts/automation-api/) is the place to start. It gives you a typed way to run previews and updates from code, so the agent loop above becomes a program you can test like any other.

## Frequently asked questions

### Do AI agents write better infrastructure code in typed languages?

Typed languages give an agent faster and more specific feedback, because the compiler rejects invalid edits before anything runs. We are not aware of a published head-to-head measurement of typed Pulumi programs against plan-time evaluated configuration, so treat the advantage as a mechanism that teams report seeing.

### Can an agent use `pulumi preview` output safely?

Yes, when it reads `pulumi preview --json` instead of the human-oriented display. The JSON document lists each step with its operation, resource URN, and detailed diff, so the agent can assert rules such as "no replacement of a database" in code.

### How do you test infrastructure code without a cloud account?

Use resource mocks. Pulumi's mock runtime answers resource and function calls in-process, so unit tests in jest, pytest, or `go test` run in seconds with no credentials. Terraform 1.7 and later offers `mock_provider` for the same purpose in `terraform test`. Integration tests against a real environment are still useful for end-to-end behavior.
