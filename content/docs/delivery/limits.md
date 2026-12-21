---
title_tag: Pulumi Delivery limits
meta_desc: Size and time limits for Pulumi Delivery pipelines and runs.
title: Limits
h1: Limits
menu:
  delivery:
    name: Limits
    parent: delivery-home
    weight: 30
aliases: []
---

## Size and time limits

Pulumi Delivery enforces these limits on each pipeline and run:

| Limit | Value |
| --- | --- |
| Pipelines in an organization on the Free edition | 1 |
| Stack entries, jobs, and artifacts in a pipeline | 1,000. Each `Stacks` entry, `Job`, and `Artifact` counts as one. |
| Stages in a pipeline | 1,000 |
| Sources in a pipeline | 100 |
| Config per `Stacks` entry | 100 keys and 64 KiB |
| [Passes](/docs/delivery/concepts/#runs) in a run | 5,000, then the run fails. |
| Time limit of a pass | 1 hour |
| Time limit of a stack update, job, or Terraform run | 2 hours by default. Set `timeout` on a `Stacks` entry, `Job`, or `TerraformWorkspace` to change it, from 5 minutes to 24 hours. |
| Job outputs | 1 MiB |
| HTTP gate interval | 10 seconds to 1 hour. The default is 30 seconds. |
| HTTP gate `requestTimeout` | 1 to 20 seconds, and at most the interval. The default is 10 seconds. |
| HTTP gate `timeout` | 1 minute to 7 days, and at least the interval. The default is 24 hours. |
| HTTP gate URL | 2,048 bytes |
| HTTP gate request headers | 50, and 8 KiB in total |
| HTTP gate request body | 16 KiB |
| HTTP gate response body | 64 KiB |
| HTTP gate success expression | 1,024 bytes |
| Schedule gate frequency | At most one tick every 5 minutes |
| [Run stack](/docs/delivery/concepts/#runs) retention | Deleted 90 days after the run ends, or when the pipeline stack is deleted |

<!-- TODO(launch): Confirm that a pass doesn't wait on stack updates or jobs (whose limit can be up to 24 hours), and say so here. -->
