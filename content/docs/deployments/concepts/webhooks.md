---
title_tag: "Pulumi Cloud Webhooks"
meta_desc: Pulumi Cloud Webhooks allow you to notify external services of events happening within your Pulumi organization. Learn how to create and manage webhooks here.
title: "Webhooks"
h1: Pulumi Cloud Webhooks
menu:
  deployments:
    name: Webhooks
    parent: deployments-concepts
    weight: 100
    identifier: deployments-concepts-webhooks
aliases:
- /docs/deployments/webhooks/
- /docs/pulumi-cloud/webhooks/
- /docs/platform/webhooks/
- /docs/reference/service/webhooks/
- /docs/console/extensions/webhooks/
- /docs/intro/console/extensions/webhooks/
- /docs/intro/console/webhooks/
- /docs/intro/pulumi-service/webhooks/
- /docs/intro/pulumi-cloud/webhooks/
pulumi_cloud_feature: webhooks
---

Pulumi Webhooks allow you to notify external services of events
happening within your Pulumi organization. For example,
you can trigger a notification whenever a stack is updated.
When an event occurs, Pulumi will notify the registered webhook listeners via a HTTP `POST`
request with metadata about the event. The webhook can then be used to emit a
notification, start running integration tests, or even update additional stacks.

There are large number of real life applications for webhooks including serving as the foundation
of most _ChatOps_ workflows.

## Overview

Pulumi Cloud webhooks can be attached to either a stack or an organization. Stack webhooks
will be notified of events specific to the stack. Organization
webhooks will be notified for events happening within each of the organization's
stacks.

Organization webhooks are in **Settings** > **Webhooks**. Saved URLs for the former location, **Settings** > **Integrations** > **Webhooks**, redirect there.

If you are looking for Environment Webhook documentation, it's [here](/docs/esc/concepts/webhooks/).

{{% notes type="info" %}}
Webhooks do not guarantee event order. You should not assume events will be received in the order they occurred.
{{% /notes %}}

### Create a Webhook

Pulumi Webhooks may be created through the UI using the steps outlined below, by using the
[Webhook resource](https://www.pulumi.com/registry/packages/pulumiservice/api-docs/webhook/) from the Pulumi provider
or by [using the API](/docs/reference/cloud-rest-api/webhooks/) directly.

{{< chooser language "typescript,python,go,csharp,hcl" >}}
{{% choosable language typescript %}}

```typescript
import * as pulumi from "@pulumi/pulumi";
import * as pulumiservice from "@pulumi/pulumiservice";
const webhook = new pulumiservice.Webhook("example-webhook", {
    active: true,
    displayName: "webhook example",
    organizationName: "example",
    payloadUrl: "https://example.com/webhook",
});
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import pulumi
import pulumi_pulumiservice
webhook = pulumi_pulumiservice.Webhook("example-webhook",
    active=True,
    display_name="webhook example",
    organization_name="example",
    payload_url="https://example.com/webhook",
)
```

{{% /choosable %}}
{{% choosable language go %}}

```go
package main

import (
	"fmt"

	"github.com/pulumi/pulumi-pulumiservice/sdk/go/pulumiservice"
	"github.com/pulumi/pulumi/sdk/v3/go/pulumi"
)
func main() {
	pulumi.Run(func(ctx *pulumi.Context) error {
		_, err := pulumiservice.NewWebhook(ctx, "example-webhook", &pulumiservice.WebhookArgs{
			Active:           pulumi.Bool(true),
			DisplayName:      pulumi.String("example webhook"),
			OrganizationName: pulumi.String("example"),
			PayloadURL:       pulumi.String("https://example.com/webhook"),
		}, nil)
		if err != nil {
			return fmt.Errorf("error creating webhook: %v", err)
		}
		return nil
	})
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp
using Pulumi;
using Pulumi.PulumiService;
class PulumiServiceWebhook: Stack
{
    public PulumiServiceWebhook()
    {
        var webhook = new Webhook("example-webhook", new WebhookArgs{
            Active = true,
            DisplayName = "example webhook",
            OrganizationName = "example",
            PayloadUrl = "https://example.com/webhook"
        });
    }
}
```

{{% /choosable %}}

{{% choosable language hcl %}}

```hcl
terraform {
  required_providers {
    pulumiservice = {
      source = "pulumi/pulumiservice"
    }
  }
}

resource "pulumiservice_webhook" "example_webhook" {
  active            = true
  display_name      = "webhook example"
  organization_name = "example"
  payload_url       = "https://example.com/webhook"
}
```

The `pulumi/` prefix on the source selects the native Pulumi provider. Run `pulumi install` after you add the `required_providers` block.

{{% /choosable %}}

{{< /chooser >}}

#### Create an Organization Webhook

1. Navigate to **Settings** > **Webhooks**.
2. Select **Create webhook**.
3. Under Destination, choose **Webhook**, **Slack** or **Microsoft Teams**.
    1. For generic JSON webhooks, provide a display name, payload URL, and optionally a secret.
    2. For Slack webhooks, provide a Slack webhook URL and a display name.
    3. For Microsoft Teams webhooks, provide a Microsoft Teams webhook URL and a display name.
4. Choose which events you would like to receive using groups and filters menu.

#### Create a Stack Webhook

1. Navigate to the stack.
2. Navigate to **Settings** > **Webhooks**
3. Select **Create webhook**.
4. Under Destination, choose **Webhook**, **Slack**, **Microsoft Teams** or **Deployment**.
   1. For generic JSON webhooks, provide a display name, payload URL, and optionally a secret.
   2. For Slack webhooks, provide a Slack webhook URL and a display name.
   3. For Microsoft Teams webhooks, provide a Microsoft Teams webhook URL and a display name.
   4. For Deployment webhooks, provide the stack to deploy in the format `project/stack`.
5. Choose which events you would like to receive using groups and filters menu.

## Event Filtering

Event filtering allows you to choose which events should be delivered to each webhook. You may choose to receive
all events in a group, or filter to specific events (only failures, only deployment events, etc.).
The following table describes the various event filters available and the context in which they are relevant.

| Filter                            | Event Kind                  | Webhook Type               | Triggered                                        |
|-----------------------------------|-----------------------------|----------------------------|--------------------------------------------------|
| `stack_created`                   | `stack`                     | Organization webhooks only | When a stack is created.                         |
| `stack_deleted`                   | `stack`                     | Organization webhooks only | When a stack is deleted.                         |
| `preview_succeeded`               | `stack_preview`             | Organization or Stack      | When a stack `preview` succeeds.                 |
| `preview_failed`                  | `stack_preview`             | Organization or Stack      | When a stack `preview` fails.                    |
| `update_succeeded`                | `stack_update`              | Organization or Stack      | When a stack `update` succeeds.                  |
| `update_failed`                   | `stack_update`              | Organization or Stack      | When a stack `update` fails.                     |
| `destroy_succeeded`               | `stack_update`              | Organization or Stack      | When a stack `destroy` succeeds.                 |
| `destroy_failed`                  | `stack_update`              | Organization or Stack      | When a stack `destroy` fails.                    |
| `refresh_succeeded`               | `stack_update`              | Organization or Stack      | When a stack `refresh` succeeds.                 |
| `refresh_failed`                  | `stack_update`              | Organization or Stack      | When a stack `refresh` fails.                    |
| `import_succeeded`                | `stack_update`              | Organization or Stack      | When a stack `import` succeeds.                  |
| `import_failed`                   | `stack_update`              | Organization or Stack      | When a stack `import` fails.                     |
| `deployment_queued`               | `deployment`                | Organization or Stack      | When a deployment is queued.                     |
| `deployment_started`              | `deployment`                | Organization or Stack      | When a deployment starts running.                |
| `deployment_succeeded`            | `deployment`                | Organization or Stack      | When a deployment succeeds.                      |
| `deployment_failed`               | `deployment`                | Organization or Stack      | When a deployment fails.                         |
| `drift_detected`                  | `drift_detection`           | Organization or Stack      | When drift is detected in a drift detection run. |
| `drift_detection_succeeded`       | `drift_detection`           | Organization or Stack      | When a drift detection run succeeds.             |
| `drift_detection_failed`          | `drift_detection`           | Organization or Stack      | When a drift detection run fails.                |
| `drift_remediation_succeeded`     | `drift_remediation`         | Organization or Stack      | When a drift remediation run succeeds.           |
| `drift_remediation_failed`        | `drift_remediation`         | Organization or Stack      | When a drift remediation run fails.              |
| `policy_violation_mandatory`      | `policy_violation`          | Organization or Stack      | When a mandatory policy violation is detected.   |
| `policy_violation_advisory`       | `policy_violation`          | Organization or Stack      | When an advisory policy violation is detected.   |
| `policy_finding_opened`           | `policy_finding`            | Organization or Stack      | When a policy finding is opened for the first time. |
| `policy_finding_reopened`         | `policy_finding`            | Organization or Stack      | When a resolved policy finding is detected again. |
| `policy_finding_resolved`         | `policy_finding`            | Organization or Stack      | When a policy finding is no longer detected.     |

Canceled and timed-out deployments are reported as failed and trigger `deployment_failed`, and a [skipped](/docs/deployments/operations/deployment-status/) deployment doesn't trigger any event.

On stacks that use [Pulumi Cloud as a Terraform state backend](/docs/integrations/terraform/state-backend/), each state push is recorded as an import.
Webhooks subscribed to `update_succeeded` or `update_failed` receive these events too, because a state push is the only way those stacks change.

`policy_finding` events come from both stack updates and [Discovery scans](/docs/discovery-governance/operations/policy-findings/). Events from a stack update are sent to organization webhooks and to that stack's webhooks; events from a scan are sent to organization webhooks only. Deployment webhooks never receive `policy_finding` events.

And this table describes the various filter groups available to easily subscribe to all events within a group.

| Group             | Event Kinds Included                                 |
|-------------------|------------------------------------------------------|
| `stacks`          | `stack`, `stack_preview`, `stack_update`             |
| `deployments`     | `deployment`, `drift_detection`, `drift_remediation` |
| `policies`        | `policy_violation`                                   |
| `policy_findings` | `policy_finding`                                     |

## Webhook Formats

When creating a webhook, you can choose between a generic JSON webhook payload, `slack` formatted events and `ms_teams` formatted events.

### Slack Webhooks

Slack Webhooks allow you to seamlessly integrate notifications about your Pulumi resources
into your Slack workspace by simply providing a [Slack incoming webhook URL](https://api.slack.com/messaging/webhooks)
and optionally choosing which events you want delivered using [event groups and filters](#event-filtering).

You can either create your own Slack app (or use an existing one you may already have installed in your workspace), or
follow the link below to quickly get started with a pre-defined Slack app manifest.

<div class="btn btn-secondary"><a target="_blank" href="https://api.slack.com/apps?new_app=1&manifest_yaml=display_information%3A%0A%20%20name%3A%20pulumi-slack-notifications%0A%20%20description%3A%20Funnel%20Pulumi%20webhooks%20to%20Slack%0A%20%20background_color%3A%20%22%238a3391%22%0Afeatures%3A%0A%20%20bot_user%3A%0A%20%20%20%20display_name%3A%20pulumi-slack-notifications%0A%20%20%20%20always_online%3A%20false%0Aoauth_config%3A%0A%20%20scopes%3A%0A%20%20%20%20bot%3A%0A%20%20%20%20%20%20-%20incoming-webhook%0Asettings%3A%0A%20%20org_deploy_enabled%3A%20false%0A%20%20socket_mode_enabled%3A%20false%0A%20%20token_rotation_enabled%3A%20false" class="tile h-full">Create a Slack app from manifest</a></div>

### Microsoft Teams Webhooks

Microsoft Teams Webhooks allow you to seamlessly integrate notifications about your Pulumi stacks and organizations
into your Microsoft Teams workspace by simply providing a [Microsoft Teams incoming webhook workflow URL](https://support.microsoft.com/en-us/office/create-incoming-webhooks-with-workflows-for-microsoft-teams-8ae491c7-0394-4861-ba59-055e33f75498)
and optionally choosing which events you want delivered using [event groups and filters](#event-filtering).

### Deployment Webhooks

The Deployment webhook destination lets you trigger updates on other stacks via [Pulumi Deployments](/docs/deployments/concepts/), usually in response to `update_succeeded` events. This enables you to keep dependent stacks up to date automatically which is often necessary when using [stack references](/docs/iac/concepts/stacks/#stackreferences).

Deployment webhooks require that your stacks are configured with [Deployment Settings](/docs/deployments/concepts/settings/).

#### Required permissions

A deployment webhook deploys its target stack, so Pulumi Cloud checks that whoever sets it up or triggers it by hand could deploy that stack themselves. The checks apply to the user or token making the request, on the target stack (the stack named in the destination, not the stack or environment the webhook belongs to):

| Action | Required scope on the target stack |
|--------|------------------------------------|
| Create a deployment webhook | `stack_deployment:create` |
| Update a webhook so it deploys in more cases: a new target, subscribing to a new event (through a filter or an event group), reactivating an inactive webhook, or changing it to a deployment webhook | `stack_deployment:create` |
| Redeliver an event | `stack_deployment:create` |
| Send a ping, or redeliver a ping event | `stack_deployment_settings:read` |

The **Stack Write** [permission set](/docs/administration/concepts/rbac/permission-sets/#default-permission-sets) grants `stack_deployment:create`, and **Stack Read** grants `stack_deployment_settings:read`. See [RBAC scopes for stacks](/docs/administration/reference/rbac-scopes/stacks/).

If the caller lacks the scope, the request fails with `403 Forbidden`. If the caller can't see the target stack at all, the request fails with `400 Bad Request` and reports that the stack does not exist.

Updates that don't widen when the webhook deploys, such as renaming it, removing a filter, or deactivating it, need no access to the target stack. Deliveries of events to existing webhooks are not checked, so webhooks keep deploying their targets after the person who created them loses access. In the delivery history, the response body of a ping delivery is redacted for callers who can't read the target stack's deployment settings, and when the target stack no longer exists.

### Generic JSON Webhooks

When using generic JSON webhooks, Pulumi will send an HTTP `POST` request to
all registered webhooks. The webhook can then be used to emit a
notification, start running integration tests, or even update additional stacks.

{{% notes type="info" %}}
If a secret is provided, webhook deliveries will contain a signature in the HTTP request header that can be used
to authenticate messages as coming from Pulumi Cloud.
{{% /notes %}}

#### Payload Examples

Each webhook payload has a format specific to the payload being emitted. Every payload will contain a sender, organization,
and stack reference as appropriate. For examples of specific payloads, see _Payload Reference_ below.

Each webhook will contain an `organization` field, which is the organization name, and a URL for the event. It may also contain the `user` who requested the action, as well as the `projectName` and `stackName` when applicable.

##### Stack Creation

```json
{
	"user": {
		"name": "Morty Smith",
		"githubLogin": "morty",
		"avatarUrl": "https://crazy-adventures.net/morty.png"
	},
	"organization": {
		"name": "Crazy Adventures",
		"githubLogin": "crazy-adventures",
		"avatarUrl": "https://crazy-adventures.net/logo.png"
	},
	"action": "created",
	"projectName": "website",
	"stackName": "website-prod"
}
```

##### Stack Update

```json
{
	"user": {
		"name": "Morty Smith",
		"githubLogin": "morty",
		"avatarUrl": "https://crazy-adventures.net/morty.png"
	},
	"organization": {
		"name": "Crazy Adventures",
		"githubLogin": "crazy-adventures",
		"avatarUrl": "https://crazy-adventures.net/logo.png"
	},
	"projectName": "website",
	"stackName": "website-prod",
	"updateUrl": "https://app.pulumi.com/crazy-adventures/website/website-prod/updates/42",
	"kind": "refresh",
	"result": "succeeded",
	"resourceChanges": {
		"update": 3,
		"delete": 1,
		"update-replace": 2
	},
    "isPreview": false
}
```

##### Stack Preview

```json
{
	"user": {
		"name": "Morty Smith",
		"githubLogin": "morty",
		"avatarUrl": "https://crazy-adventures.net/morty.png"
	},
	"organization": {
		"name": "Crazy Adventures",
		"githubLogin": "crazy-adventures",
		"avatarUrl": "https://crazy-adventures.net/logo.png"
	},
	"projectName": "website",
	"stackName": "website-prod",
	"updateUrl": "https://app.pulumi.com/crazy-adventures/website/website-prod/previews/11bf162b-d9d5-4715-8f88-20dcd0e0b167",
	"kind": "update",
	"result": "failed",
	"resourceChanges": {
		"update": 3,
		"delete": 1,
		"update-replace": 2
	},
    "isPreview": true
}
```

##### Deployment

```json
{
	"user": {
		"name": "Morty Smith",
		"githubLogin": "morty",
		"avatarUrl": "https://crazy-adventures.net/morty.png"
	},
	"organization": {
		"name": "Crazy Adventures",
		"githubLogin": "crazy-adventures",
		"avatarUrl": "https://crazy-adventures.net/logo.png"
	},
	"projectName": "website",
	"stackName": "website-prod",
	"deploymentUrl": "https://app.pulumi.com/crazy-adventures/website/website-prod/deployments/127",
    "version": 127,
	"operation": "update",
	"status": "running"
}
```

A deployment payload's `status` is one of `queued`, `running`, `succeeded`, or `failed`.
For how these map to the statuses the REST API reports, see [Deployment status](/docs/deployments/operations/deployment-status/#status-names-across-pulumi-cloud).

##### Drift detection

```json
{
  "user": {
    "name": "Morty Smith",
    "githubLogin": "morty",
    "avatarUrl": "https://crazy-adventures.net/morty.png"
  },
  "organization": {
    "name": "Crazy Adventures",
    "githubLogin": "crazy-adventures",
    "avatarUrl": "https://crazy-adventures.net/logo.png"
  },
  "projectName": "website",
  "stackName": "website-prod",
  "driftDetected": true,
  "driftRunId": "11bf162b-d9d5-4715-8f88-20dcd0e0b167",
  "status": "succeeded",
  "resourceChanges": { "update": 3, "delete": 1 },
  "referenceUrl": "https://app.pulumi.com/crazy-adventures/website/website-prod/deployments/127"
}
```

##### Drift remediation

```json
{
  "user": {
    "name": "Morty Smith",
    "githubLogin": "morty",
    "avatarUrl": "https://crazy-adventures.net/morty.png"
  },
  "organization": {
    "name": "Crazy Adventures",
    "githubLogin": "crazy-adventures",
    "avatarUrl": "https://crazy-adventures.net/logo.png"
  },
  "projectName": "website",
  "stackName": "website-prod",
  "status": "succeeded",
  "resourceChanges": { "update": 3, "delete": 1 },
  "referenceUrl": "https://app.pulumi.com/crazy-adventures/website/website-prod/deployments/128"
}
```

##### Policy finding

Each policy evaluation sends at most one `policy_finding` event per transition, listing every finding that made that transition. When the list is too large for one payload, it's split across several events: `page` numbers each one, and `pages` gives the total.

```json
{
  "organization": {
    "name": "Crazy Adventures",
    "githubLogin": "crazy-adventures",
    "avatarUrl": "https://crazy-adventures.net/logo.png"
  },
  "transition": "opened",
  "projectName": "website",
  "stackName": "website-prod",
  "updateVersion": 42,
  "page": 1,
  "pages": 1,
  "findings": [
    {
      "findingID": "3f1c2a9e-5b7d-4e8a-9c61-0d2b4f6a8e13",
      "findingURL": "https://app.pulumi.com/crazy-adventures/insights/policy/findings/issues/3f1c2a9e-5b7d-4e8a-9c61-0d2b4f6a8e13",
      "status": "open",
      "policy": "s3-no-public-read",
      "policyPack": "aws-compliance",
      "policyPackTag": "1.2.0",
      "severity": "high",
      "level": "mandatory",
      "kind": "preventative",
      "resource": "urn:pulumi:website-prod::website::aws:s3/bucketV2:BucketV2::site-bucket",
      "firstSeenAt": "2026-12-15T18:04:11Z",
      "lastSeenAt": "2026-12-15T18:04:11Z",
      "reopenCount": 0,
      "message": "Bucket allows public read access.",
      "exceptions": ["EXC-42"]
    }
  ]
}
```

`transition` is `opened`, `reopened`, or `resolved`, matching the filter that delivered the event. Events from a Discovery scan omit `projectName`, `stackName`, and `updateVersion`, and each finding carries the `accountID` of the scanned account instead. Each finding includes:

- `status`: the finding's status, such as `open`, or `fixed` once it's resolved.
- `resolvedAt`: when the finding was resolved, present only on resolved findings.
- `reopenCount`: how many times the finding has been reopened.
- `message`: the finding's first message, followed by "(and N more)" when it has several.
- `exceptions`: the IDs of the [policy exceptions](/docs/discovery-governance/concepts/policy-as-code/policy-exceptions/) that allowed the finding, omitted when there are none.

Slack and Microsoft Teams webhooks get one message per event, such as "12 policy findings were opened on website/website-prod", that links up to five of the findings.

#### Headers

Payloads contain several headers.

| Header                     | Description                                                                                                                                                   |
|----------------------------|---------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `Pulumi-Webhook-ID`        | Unique ID for each webhook sent which you can reference when looking at delivery logs in Pulumi Cloud.                                                    |
| `Pulumi-Webhook-Kind`      | The kind of webhook event, e.g. `stack_update`.                                                                                                               |
| `Pulumi-Webhook-Signature` | Only set if the webhook has a shared secret. HMAC hex digest of the request payload, using the `sha256` hash function and the webhook secret as the HMAC key. |

The following snippets show how to compute and verify the webhook signature.
For examples in other languages, see [danharper/hmac-examples](https://github.com/danharper/hmac-examples).

{{< chooser language "javascript,typescript,python,go" >}}

{{% choosable language javascript %}}

```javascript
var crypto = require('crypto');

const sharedSecret = ...
const payload = req.body.toString();

var hmacAlg = crypto.createHmac('sha256', sharedSecret);
var expectedSignature = hmacAlg.update(payload).digest('hex');
```

{{% /choosable %}}
{{% choosable language typescript %}}

```typescript
import * as crypto from "crypto";

const sharedSecret = ...
const payload = req.body.toString();

const hmacAlg = crypto.createHmac("sha256", stackConfig.sharedSecret);
const hmac = hmacAlg.update(payload).digest("hex");

const result = crypto.timingSafeEqual(Buffer.from(webhookSig), Buffer.from(hmac));
```

{{% /choosable %}}
{{% choosable language python %}}

```python
import hashlib
import hmac
import base64

message = bytes('...', 'utf-8')
secret = bytes('...', 'utf-8')

hash = hmac.new(secret, message, hashlib.sha256)
hash.hexdigest()

expected_signature = base64.b64encode(hash.digest())
```

{{% /choosable %}}
{{% choosable language go %}}

```go
func computeSignature(payload []byte, secret string) string {
	mac := hmac.New(sha256.New, []byte(secret))
	_, err := mac.Write(payload)
	contract.AssertNoErrorf(err, "computing HMAC digest")
	return fmt.Sprintf("%x", mac.Sum(nil))
}
```

{{% /choosable %}}

{{< /chooser >}}

## Webhook deliveries

Pulumi Cloud records the recent deliveries for each webhook so you can confirm that events
were received and troubleshoot any that failed. Each delivery records the event kind, when
it was sent, and the HTTP response status returned by the payload URL.

### Viewing recent deliveries

1. Navigate to the webhook you want to inspect:
   1. For an organization webhook, navigate to **Settings** > **Webhooks**.
   1. For a stack webhook, navigate to the stack, then **Settings** > **Webhooks**.
1. Select the webhook to open its page.
1. Review the list of recent deliveries. Each entry shows the event kind, when it was
   sent, and the HTTP response status returned by your endpoint.
1. Expand a delivery to inspect the full request payload, the request headers, and the
   response. Failed deliveries are the ones whose endpoint returned a non-`2xx` HTTP
   status (or did not respond at all).

The `Pulumi-Webhook-ID` header on each request — described in [Headers](#headers) —
uniquely identifies the delivery, which is useful when correlating a delivery with logs
on your receiving service.

### Redelivering a failed webhook

If a delivery failed because your endpoint was unavailable, returned an error, or
processed the event incorrectly, you can redeliver the same event from the Pulumi Cloud
console.

1. Open the webhook and locate the delivery you want to resend, as described in
   [Viewing recent deliveries](#viewing-recent-deliveries).
1. Expand the delivery to view its request and response.
1. Select the redelivery control next to the **Response**.

Redelivery resends the original payload unchanged. Webhooks do not guarantee event
order, so a redelivered event may arrive after later events.

### Redelivering from the CLI

Stack webhook deliveries can also be inspected and redelivered with the Pulumi CLI. Both
commands identify a webhook by its ID, which appears in the `ID` column of
`pulumi stack webhook list`.

List the recent deliveries for a webhook. Each row's `ID` column is the event ID, and the
`STATUS` column is the HTTP status returned by your endpoint:

```bash
pulumi stack webhook delivery list <webhook-id>
```

Then redeliver a specific event by passing the webhook ID and the event ID:

```bash
pulumi stack webhook delivery redeliver <webhook-id> <event-id>
```

See the CLI reference for
[`pulumi stack webhook delivery list`](/docs/iac/cli/commands/pulumi_stack_webhook_delivery_list/)
and
[`pulumi stack webhook delivery redeliver`](/docs/iac/cli/commands/pulumi_stack_webhook_delivery_redeliver/).

{{% notes type="info" %}}
The `pulumi stack webhook delivery` commands are experimental and available in recent
releases of the Pulumi CLI. Listing recent deliveries is also available for organization
webhooks (`pulumi org webhook delivery list`) and environment webhooks
(`pulumi env webhook delivery list`), but
redelivery is currently a stack-only CLI affordance — redeliver organization and
environment webhooks from the Pulumi Cloud console.
{{% /notes %}}

## Additional Resources

- [Managing GitHub Webhooks with Pulumi](/blog/managing-github-webhooks-with-pulumi/)
- [Pulumi Cloud REST API](/docs/reference/cloud-rest-api/)
