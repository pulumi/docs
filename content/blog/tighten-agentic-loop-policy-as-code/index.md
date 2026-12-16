---
title: "Tighten your agentic loop with policy as code"
# TODO: Update this date before publishing! Currently set to far future to prevent premature publication.
date: 2099-01-01
draft: false
meta_desc: "Policy as code isn't just for compliance. Six ways to turn your team's rules into checks coding agents run on their own infrastructure code."
# Leave blank — add a real hero image later with /blog-feature-image or a
# designer-supplied one (1884x1256). Never commit a placeholder. Required
# before publishing unless the post is `category: general` or `draft: true`.
feature_image:
authors:
    - alejandro-cotroneo
tags:
    - policy-as-code
    - ai-agents
    - platform-engineering
category: best-practices
schema_type: auto
related_posts:
    - policy-exceptions
    - assign-policy-groups-by-tags
    - deployment-guardrails-with-policy-as-code
resource_links:
    - type: documentation
      url: /docs/discovery-governance/concepts/policy-as-code/
      text: "Policy as code documentation"
    - type: documentation
      url: /docs/discovery-governance/guides/write-a-policy-pack/
      text: "Write a policy pack"
    - type: slack
      url: https://slack.pulumi.com/
    - type: feature-request
      url: https://github.com/pulumi/pulumi-cloud-requests/issues

# Social media copy — auto-posted to X, LinkedIn, and Bluesky when merged to master.
# Character limits: X ~280, Bluesky 300, LinkedIn 3000. Leave blank to skip a platform.
social:
    twitter: |
        Your coding agent already loops on compilers, linters, and tests. Policy as code is the next check: your team's rules, verified on every preview.

        Six policies that keep agents on your golden paths, with the code:
    linkedin: |
        Verification loops are one of the most effective ways to get better code from coding agents. When an agent can check its work, read what failed, and fix it, it saves developers' and reviewers' time, and tokens.

        Agents already loop on compilers, linters, and tests. Policy as code is the natural next check, and it isn't only for compliance. The rules reviewers repeat most often are the ones an agent can't know unless you tell it: which components to use, how to name things, how large a dev function can be, and what "done" means.

        This post walks through six team policies, with the code, and shows how to run them next to your organization's compliance packs in a single preview.
    bluesky: |
        Your coding agent already loops on compilers, linters, and tests. Policy as code is the next check: your team's rules, verified on every preview.

        Six policies that keep agents on your golden paths, with the code:
---

Verification loops are one of the most effective ways to ensure agents produce better code, faster and with fewer iterations. When an agent can check its work, understand failures, and fix them, it saves developers' and reviewers' time—and tokens. Agents already loop on compilers, linters, and tests. Policy as code is the natural next check: it validates what those tools can't.

<!--more-->

## Beyond compliance: policies for your team

Policy as code is most commonly used for compliance: encryption enabled, nothing public, and approved regions only. These rules are broadly useful and largely the same across organizations.

This post focuses on a different kind: local policies that capture how *your* team builds—which components to use, how to name things, how large a dev function can be, and what "done" means. These rules vary by team, and that's the point. They're exactly the rules an agent can't know unless you tell it, and the ones reviewers spend the most time repeating.

Here are six ideas to try with your team—and a starting point for finding more of your own.

## 1. Keep agents on your golden paths

Most platform teams publish components that do things the right way: a bucket with encryption and versioning, a function with its own role, and an alarm. Agents don't always find them, and when they don't, they write raw resources from memory.

A policy can require that every bucket, table, and function comes from a platform component, and the message can name the component to use:

```txt
aws:dynamodb/table:Table "ordersTable" is created directly. Use new platform.Table(name, { hashKey })
from ./platform instead; it adds on-demand billing, point-in-time recovery and deletion protection in production.
```

The same goes for deprecated resource types, which agents still pick up from old examples. The message names the replacement.

Here's the policy. It's a stack policy, so it sees every resource with its parent, and `isType()` matches the resource classes from the AWS SDK. The `within()` helper walks up a resource's parents, looking for one of the given type:

```typescript
import * as aws from "@pulumi/aws";
import { StackValidationPolicy } from "@pulumi/policy";

const goldenPaths = [
    { resourceClass: aws.s3.Bucket, component: "acme:platform:StorageBucket", use: "new platform.StorageBucket(name)" },
    { resourceClass: aws.dynamodb.Table, component: "acme:platform:Table", use: "new platform.Table(name, { hashKey })" },
    { resourceClass: aws.lambda.Function, component: "acme:platform:ServiceFunction", use: "new platform.ServiceFunction(name, { code, handler })" },
];

export const usePlatformComponents: StackValidationPolicy = {
    name: "use-platform-components",
    description: "Buckets, tables and functions are created through the platform's components.",
    enforcementLevel: "mandatory",
    validateStack: (args, reportViolation) => {
        for (const r of args.resources) {
            const path = goldenPaths.find((p) => r.isType(p.resourceClass));
            if (path && !within(r, path.component)) {
                reportViolation(`${r.type} "${r.name}" is created directly. Use ${path.use} from ./platform instead.`, r.urn);
            }
        }
    },
};
```

Deprecated types are even shorter. `validateResourceOfType` runs the check only for one resource class:

```typescript
validateResource: validateResourceOfType(aws.s3.BucketV2, (_, args, reportViolation) => {
    reportViolation(`${args.type} is deprecated. Use aws.s3.Bucket instead.`);
}),
```

## 2. Validate your components, not just your resources

Policies see each resource's parent and dependencies, so they can reason about components as a whole.

- **Invariants:** every storage bucket component has its public access block, encryption, and versioning. It works like a unit test for the component that runs on every real use of it.
- **Encapsulation:** nothing outside a component attaches to the resources inside it. That's the bucket policy someone adds to the platform's bucket "just this once," and the kind of shortcut agents take when no method fits. The message tells the agent to use the component's methods, or add one.

The invariant looks at a component's children:

```typescript
validateStack: (args, reportViolation) => {
    for (const bucket of args.resources.filter((r) => r.type === "acme:platform:StorageBucket")) {
        const parts = args.resources.filter((r) => r.parent?.urn === bucket.urn);
        if (!parts.some((p) => p.isType(aws.s3.BucketVersioning))) {
            reportViolation(`StorageBucket "${bucket.name}" is missing versioning. Fix platform/storage-bucket.ts.`, bucket.urn);
        }
    }
},
```

Encapsulation follows dependencies. `propertyDependencies` says which resources each input refers to, so a policy can tell when something outside a component points at what's inside it. Here, `platformComponent()` returns a resource's nearest platform component ancestor, if it has one:

```typescript
validateStack: (args, reportViolation) => {
    for (const r of args.resources) {
        for (const target of r.propertyDependencies["bucket"] ?? []) {
            const owner = platformComponent(target);
            if (owner && owner.urn !== platformComponent(r)?.urn) {
                reportViolation(
                    `"${r.name}" attaches to the internals of ${owner.type} "${owner.name}". ` +
                        "Use the component's methods, or add one.",
                    r.urn,
                );
            }
        }
    }
},
```

## 3. Enforce conventions

- Logical names in kebab-case.
- Physical names prefixed with the project and stack, so two environments never collide.
- Every resource tagged with its owner, cost center, environment, and project.
- No AWS account IDs hardcoded in ARNs.

Most conventions are a resource policy of a few lines. The message gives the exact name to use, which `kebabCase()` computes (`ordersTable` becomes `orders-table`):

```typescript
export const kebabCaseNames: ResourceValidationPolicy = {
    name: "kebab-case-names",
    description: "Logical resource names are kebab-case.",
    enforcementLevel: "mandatory",
    validateResource: (args, reportViolation) => {
        const expected = kebabCase(args.name);
        if (!args.type.startsWith("pulumi:") && expected !== args.name) {
            reportViolation(`Name "${args.name}" isn't kebab-case. Use "${expected}".`);
        }
    },
};
```

## 4. Right-size for every environment

One policy pack can serve every environment, with the limits in per-stack config: 512 MB functions and a couple of weeks of logs in dev, more of both in prod.

```txt
Log group "create-order-logs" keeps logs forever. Set retentionInDays: 7 (dev allows 3 to 14 days).
```

The policy declares its settings in `configSchema` and reads them with `getConfig()`:

```typescript
export const logRetention: ResourceValidationPolicy = {
    name: "log-retention",
    description: "Log groups keep logs for the environment's retention period.",
    enforcementLevel: "mandatory",
    configSchema: {
        properties: {
            minDays: { type: "number" },
            maxDays: { type: "number" },
            recommendedDays: { type: "number" },
        },
    },
    validateResource: validateResourceOfType(aws.cloudwatch.LogGroup, (group, args, reportViolation) => {
        const { minDays, maxDays, recommendedDays } = args.getConfig<RetentionConfig>();
        const days = group.retentionInDays ?? 0;
        if (days === 0) {
            reportViolation(
                `Log group "${args.name}" keeps logs forever. ` +
                    `Set retentionInDays: ${recommendedDays} (allowed: ${minDays} to ${maxDays} days).`,
            );
        } else if (days < minDays || days > maxDays) {
            reportViolation(`retentionInDays ${days} is outside ${minDays} to ${maxDays} days. Set retentionInDays: ${recommendedDays}.`);
        }
    }),
};
```

Each environment gets its own config file, passed with the preview:

```json
{
    "log-retention": { "minDays": 3, "maxDays": 14, "recommendedDays": 7 },
    "sizes-by-environment": { "maxFunctionMemoryMb": 512, "maxFunctionTimeoutSeconds": 30 }
}
```

## 5. Define what "done" means

A function isn't done until someone can operate it. A policy can require that every function has a log group and an alarm on its errors. The same pattern works for dashboards, backups, or anything else your team expects before a change ships.

The function, its log group, and its alarm are separate resources, so this is a stack policy that checks how they reference each other:

```typescript
validateStack: (args, reportViolation) => {
    const alarms = args.resources.filter((r) => r.isType(aws.cloudwatch.MetricAlarm));
    for (const fn of args.resources.filter((r) => r.isType(aws.lambda.Function))) {
        const hasLogs = (fn.propertyDependencies["loggingConfig"] ?? []).some((d) => d.isType(aws.cloudwatch.LogGroup));
        const hasAlarm = alarms.some((a) => (a.propertyDependencies["dimensions"] ?? []).some((d) => d.urn === fn.urn));
        if (!hasLogs || !hasAlarm) {
            reportViolation(`Function "${fn.name}" needs a log group and an error alarm. Use platform.ServiceFunction.`, fn.urn);
        }
    }
},
```

## 6. Validate resource options

[Resource options](/docs/iac/concepts/resources/options/) such as `protect` and `ignoreChanges` are visible to policies too, and the same config decides where protection is required:

```typescript
validateResource: validateResourceOfType(aws.dynamodb.Table, (table, args, reportViolation) => {
    const { requireProtect } = args.getConfig<{ requireProtect: boolean }>();
    if (requireProtect && !args.opts.protect) {
        reportViolation(`Table "${args.name}" holds data and must be protected here: set protect: true.`);
    }
    if (table.pointInTimeRecovery?.enabled !== true) {
        reportViolation(`Table "${args.name}" can't be restored. Set pointInTimeRecovery: { enabled: true }.`);
    }
}),
```

## Make every failure a fix

**Write messages with the fix.** "Retention out of range" makes the agent look up the allowed range; "Set retentionInDays: 7" gives it the fix. Include the component, name, or value in each message so agents can fix failures without consulting policy, config, or platform code.

**Tell the agent the loop exists.** One line in `AGENTS.md`, such as "run `pulumi preview --policy-pack ./policy` and keep going until it passes," is enough. Each failure then takes one edit, and the fix lands in the code, where reviewers can see it.

## Combine shared and local policy packs

Policy packs are usually shared through [policy groups](/docs/discovery-governance/concepts/policy-as-code/policy-groups/) to enforce compliance from a central place, but you can also combine them with local, project-specific conventions.

Keep the team's pack in the repository, next to the code it checks, and pass it to any preview:

```bash
pulumi preview --policy-pack ./policy --policy-pack-config ./policy/config/dev.json
```

The preview runs it alongside every pack your organization's policy groups require for that stack, so the agent gets a single list of failures: the organization's compliance rules and the team's conventions together. If other projects need the same rules later, publish it with `pulumi policy publish` and add it to a policy group.

## Getting started

You might start by looking at your own projects for a few rules that could be turned into policies. Your `AGENTS.md` files can be a useful place to begin: review the instructions you already give your agents and consider converting rules that can be checked deterministically into policies. Instructions are followed most of the time, while policies apply consistently. Over time, each conversion may save review time and make outputs more consistent.

To go further, see [Policy as code](/docs/discovery-governance/concepts/policy-as-code/) for how policies work, [Write a policy pack](/docs/discovery-governance/guides/write-a-policy-pack/) for authoring, testing, and running packs locally, and [Policy groups](/docs/discovery-governance/concepts/policy-as-code/policy-groups/) for sharing them across your organization.

We'd love to hear how it goes. Tell us what you're using policies for, what worked and what didn't, and which capabilities you'd need to write the policies you have in mind. Share feedback in the [Pulumi Community Slack](https://slack.pulumi.com/) or on [GitHub](https://github.com/pulumi/pulumi-cloud-requests/issues).
