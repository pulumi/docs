---
title: "Pulumi + Entire: Infrastructure workflows for humans and agents"
date: 2026-12-15
draft: false
meta_desc: "Pulumi now integrates with Entire: preview infrastructure on every trail, gate merges on Pulumi checks, and run Pulumi Delivery pipelines from Entire repos."
feature_image: feature.png
authors:
    - engin-diri
    - lizzie-siegle
tags:
    - features
    - pulumi-cloud
    - ai-agents
    - continuous-delivery
    - entire
category: product
social:
    twitter:
    linkedin:
---

Most of us aren't typing much code anymore. Coding agents write it, often more of it than any of us could ever read line by line. Writing the code is no longer the bottleneck. Reviewing it and shipping it safely are.

Infrastructure makes this harder; a two-line diff can look harmless, yet still replace a production database. Reviewers need more than the code, they need to know what the change will do in the cloud, why it was made, and whether it's safe to merge.

<!--more-->

Today we're announcing the Pulumi integration with [Entire](https://entire.com), the agentic Git forge. Engineers and agents working in Entire repositories can now:

- Preview infrastructure changes on every [Entire trail](https://docs.entire.com/guides/trails/overview) and report the results as checks
- Block merges when a Pulumi check fails with Entire gates
- Run [Pulumi Delivery](/docs/delivery/) pipelines from Entire repositories with [`EntireSource`](/registry/packages/delivery/api-docs/entiresource/)
- Let [Pulumi Agents](/docs/ai/) clone Entire repos, push branches, and open trails for their changes

And this is without webhooks: Pulumi receives events directly through the Entire plugin.

![Workflow: an engineer or agent opens a trail in Entire, Pulumi previews it and reports a check, the Entire gate requires passing checks and approval, the merge starts a Pulumi Delivery run, and the run writes lessons to Entire memory for the next agent](pulumi-entire-workflow.svg)

## Version control is where humans and agents meet

Version control is where an agent's work gets reviewed, approved, and shipped, so it's the natural place for policy guardrails.

That's why we're continuing to invest in [version control integrations](/docs/integrations/version-control/) across Pulumi Cloud. Earlier this year we [expanded version control support](/blog/expanded-version-control-support/) so one Pulumi organization can connect to several VCS providers at once, since many teams rely on more than one tool across their software delivery lifecycle. Each VCS integration brings the same workflow:

- Infrastructure previews on every pull request
- Deploy on push, with path filters, and no separate CI/CD system required
- Neo summaries of changes in plain language, and Neo opening pull requests from a natural-language request
- Short-lived credentials over OIDC or OAuth

Entire is the next step in that direction. GitHub and GitLab were built for humans who open pull requests. Entire is built for a world where agents open most of them. It stores the agent session alongside the code it produced, and it serves repositories from a distributed network so agents clone and push from the nearest node.

Pulumi brings the infrastructure side of that picture: what will change in the cloud, whether policy allows it, and a controlled way to ship it.

## Working with Entire

Entire hosts Git repositories and lets you review changes in a way that's optimized for coding agents. These are the pieces that matter for this integration:

- **Checkpoints.** Run `entire enable` in a repo, and each commit links the agent session that produced it — prompts, outputs, and tool calls from Codex, Claude Code, Cursor, OpenCode, and others. You or another agent can reopen that session later to see why a change happened, or pick up where it left off.
- **Trails.** Entire's alternative to the pull request. A trail opens with the intent (what "done" looks like) and collects linked changes, agent sessions, review-agent findings, and checks in one place, so you can confirm the code matches the intent.
- **Gates.** Gates turn a repository's merge policy into enforced requirements: branch freshness, human approvals, blocking findings, and required checks.
- **Continuous memory.** Entire Brain and Entire Graph give the next agent the decisions, lessons, and code relationships from earlier sessions, even if it's a different agent.

Repositories can live natively in Entire or be mirrored from GitHub. With a mirror, GitHub stays the source of truth, and trails create matching pull requests.

## Connect Pulumi Cloud and Entire

The Pulumi plugin for Entire connects a Pulumi organization to an Entire project in a few steps:

1. In Pulumi Cloud, navigate to **Settings** > **Version control**, select **Add account**, choose **Entire**, and select **Install in Entire**.

    ![Version control settings in Pulumi Cloud with an Entire account connected](pulumi-cloud-version-control-entire.jpg)

1. In Entire, pick the project, choose which repositories Pulumi can access, and approve the plugin.

    ![Install Pulumi dialog in Entire with project, repository access, and plugin permissions](entire-install-pulumi-plugin.jpg)

1. Back in Pulumi Cloud, confirm the organization and select **Link installation**.

You can also start from the **Plugins** tab in Entire, which redirects to the same page in Pulumi Cloud. Stacks reference Entire repositories as `project/repo`, and GitHub mirrors work the same way. See the [Entire integration docs](/docs/integrations/version-control/entire/) for the full setup.

### Previews on every trail

Turn on **Run previews for trails** under **Stack** > **Settings** > **Deploy**. Whenever a trail opens or gets a new commit, Pulumi runs `pulumi preview` and reports the result as a check, with a link to the full diff in Pulumi Cloud. A trail that spans several repositories gets a preview for each change.

Reviewers see what will happen to the cloud next to the code diff, the intent, and the agent session that produced it.

![Pulumi checks on an Entire trail, three of three passed](entire-trail-pulumi-checks-passed.jpg)

### Gate merges on Pulumi checks

Every preview, update, and destroy shows up as a check on the commit. Under **Settings** > **Gates** in Entire, turn on the Pulumi gate. If you don't list specific required checks, any failing Pulumi check blocks the merge.

![Entire trail with the merge blocked by failing Pulumi checks and a missing approval](entire-trail-merge-blocked.jpg)

### Deploy on push and review stacks

- **Push-to-deploy:** Run an update when a commit lands on a configured branch. Path filters such as `infrastructure/**` and tag triggers such as `v*` are supported.
- **[Review stacks](/docs/deployments/concepts/review-stacks/):** Pulumi creates a temporary stack when a trail opens, updates it on each commit, and destroys it when the trail is merged or closed.

Updates and destroys appear as deployments in Entire, so each stack's state sits next to its commit.

![Pulumi deployment triggered by an Entire push, running as its own service principal](pulumi-deployment-service-principal.jpg)

### Pulumi Agents in Entire repos

Pulumi Agents can clone the Entire repositories the plugin can access, push branches, open trails, and create new repositories. Assign an agent a ticket, and the result shows up as a trail your team reviews like any other.

## Run Pulumi Delivery pipelines from Entire

Pulumi is now available as a CI plugin in Entire, alongside Depot, Buildkite, Dagger, and RWX. Pulumi Delivery pipelines can use Entire repositories as sources and start a run on every push.

A pipeline is a Pulumi program, so the source is one resource. Swap `GitHubSource` for `EntireSource`:

```typescript
import * as delivery from "@pulumi/delivery";

const repo = new delivery.EntireSource("repo", {
    repository: "acme/infra",
    branch: "main",
    trigger: true,
});
```

Commit the pipeline program, run `pulumi delivery register`, and push. Each push to `main` starts a run, which you can follow under **Delivery** in Pulumi Cloud. Runs check out code with a short-lived, read-only token scoped to that repository.

Pipelines can do more than deploy. In the walkthrough below, a Delivery pipeline wrote each release's lessons back into Entire's memory, so the next agent knew about them before it started.

![Pulumi Delivery pipeline with a memory stage and recent releases](pulumi-delivery-release-entire-memory.jpg)

See the [Delivery quickstart](/docs/delivery/get-started/) and the [`EntireSource` reference](/registry/packages/delivery/api-docs/entiresource/) to get started.

## Walkthrough: onboarding an agent

In this example, we onboard an agent the way you'd onboard a new hire: a scoped badge, a handbook, a small first task, and room to make mistakes without taking production down.

Watch the full walkthrough from our workshop, [Onboarding your first non-human platform engineer](/events/onboarding-your-first-non-human-platform-engineer/):

{{< youtube id="SPipudyDBhA" title="Onboarding your first non-human platform engineer with Pulumi and Entire" >}}

### Day one: badge and handbook

The agent is defined as code: a Pulumi Agents custom agent called "Acme platform engineer", with instructions, a Linear integration, and its own role. [Pulumi ESC](/docs/esc/) gives it read-only AWS access. It can run `pulumi preview` but never `pulumi up`.

The instructions also say "never run `pulumi up`", but a prompt is just text. The real guardrail is access control managed by ESC.

![Read-only role definition for the agent: preview with read-only AWS credentials, no updates](pulumi-agent-read-only-role.jpg)

The handbook is an `AGENTS.md` file plus Entire's continuous memory, so the agent can look up past decisions before it changes anything.

### First ticket: alert on 500 errors

We assigned the agent a Linear ticket: "Alert us when the shop returns 500 errors." It read the house rules and recalled an earlier decision from Entire memory (the load balancer stays internal). It then wrote the change, ran a preview, and opened a trail with its plan and reasoning.

On the trail, Entire's code review agent and Neo independently flagged the same problem: the alarm had no notification action, so nobody would be paged. One agent's work was reviewed by agents on both platforms before a human looked at it.

![Entire code review finding that the CloudWatch alarm has no alarm actions configured](entire-code-review-finding.jpg)

After a human approved, the merge triggered an update. The deployment ran as its own service principal, not as the agent, and created the CloudWatch alarm exactly as previewed.

### Second ticket: a mistake caught in review

The next ticket looked like a tidy-up: rename the DynamoDB ledger key to `id`. It's a two-line diff. But a new hash key means a replacement table, which would be empty.

The table is marked `protect`, so the preview failed and the agent stopped without pushing. When a human pushed the same change anyway, the Pulumi check failed on the trail, and the gate blocked the merge. The mistake surfaced during review, where it's cheap to fix, instead of in production.

![Pulumi preview failing because the DynamoDB ledger table is protected from replacement](pulumi-preview-protected-table.jpg)

### Lessons that stick

Entire proposed a one-sentence lesson on the trail: never change a DynamoDB table's hash key attribute in place. A human approved it, and a Delivery pipeline wrote it to Entire's shared memory. When the ticket came back, the agent recalled the lesson and declined the work in about 90 seconds, without editing a file or running a preview.

![One-sentence lesson on the trail about never changing the DynamoDB hash key in place](entire-trail-lesson.jpg)

That's the pattern: agents do the work, and humans decide what ships. Pulumi and Entire together keep the guardrails, the evidence, and the memory in place.

## Get started

1. [Sign up for Pulumi Cloud](https://app.pulumi.com/signup) or sign in to your organization.
1. Connect Entire under **Settings** > **Version control**, following the [Entire integration docs](/docs/integrations/version-control/entire/).
1. Turn on trail previews for a stack, or point a Delivery pipeline at an Entire repo with `EntireSource`.
1. Browse the [example code](https://github.com/pulumi/workshops/tree/main/onboarding-your-first-non-human-platform-engineer) from the walkthrough.

Entire is free to use. You can [sign up here](https://entire.com/login).

We'd love to hear what you build! Come find us in the [Pulumi Community Slack](https://slack.pulumi.com) or in the [Entire Discord](https://discord.gg/jZJs3Tue4S).
