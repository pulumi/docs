---
title_tag: "Export Audit Logs to AWS S3"
meta_desc: Learn how to configure automated export of Pulumi Cloud audit logs to an Amazon S3 bucket.
title: "Export to AWS S3 (or S3-compatible)"
h1: Export audit logs to AWS S3
menu:
  administration:
        name: Export to AWS S3 (or S3-compatible)
        parent: administration-guides-audit-logs
        weight: 2
pulumi_cloud_feature: audit-log-export
aliases:
  - /docs/administration/security-compliance/audit-logs/aws-s3/
  - /docs/administration/guides/export-audit-logs/aws-s3/
---

Pulumi Cloud can continuously export audit log events to an Amazon S3 bucket. Once configured, new events are delivered automatically — no manual downloads or API polling required.

## Configure export using the console

### AWS S3

1. Navigate to the organization's **Settings**.
1. Navigate to **Audit Logs**.
1. Use the three-dot menu and select **Configure export to Amazon S3 / S3-compatible**.

   <img src="/images/docs/reference/console/ale-menu.png" alt="Audit log export menu showing the Configure Audit Logs to S3 option">

1. Select **Amazon S3**.
1. Follow the instructions to create an AWS S3 bucket.
1. Provide a bucket name and a filepath where Pulumi audit logs will be exported, e.g., `Pulumi-audit-logs`.
1. Copy the provided policy.
1. In the AWS console create an IAM role.
1. Select **Another AWS Account** and check **Require external ID**.
1. Provide the Account ID and External ID, then attach the policy you created.
1. Provide the ARN of the IAM role.
1. Test your configuration.

   <img src="/images/docs/reference/console/test-ale-configuration.png" alt="Testing the audit log export configuration">

1. After a successful test, select **Save and apply configuration**.
1. After an hour, verify that logs have successfully started exporting.

   <img src="/images/docs/reference/console/ale-success.png" alt="Successful audit log export configuration">

### S3-compatible service

Pulumi Cloud can also export audit logs to a storage service that implements the Amazon S3 API. Pulumi Cloud authenticates to the service with an access key instead of an IAM role.

1. Navigate to the organization's **Settings**.
1. Navigate to **Audit Logs**.
1. Use the three-dot menu and select **Configure export to Amazon S3 / S3-compatible**.
1. Select **S3-compatible service**.
1. Provide the **Endpoint URL** of the service. The endpoint must use `https` and must be reachable from Pulumi Cloud.
1. Optionally, provide the **Region** that the service uses to sign requests. If you leave it empty, Pulumi Cloud uses `us-east-1`.
1. Provide a **Bucket name** and a **File path prefix** where Pulumi audit logs will be exported.
1. Create an access key that can write objects under the file path prefix, then provide its **Access key ID** and **Secret access key**.
1. Test your configuration.
1. After a successful test, select **Save and apply configuration**.
1. After an hour, verify that logs have successfully started exporting.

Pulumi Cloud encrypts the secret access key and never shows it again.
If your organization has a [customer managed key](/docs/administration/concepts/customer-managed-keys/#what-customer-managed-keys-protect), that key protects it. To change other settings later, leave **Secret access key** empty and Pulumi Cloud keeps the saved secret. If you change the endpoint URL or the access key ID, you must provide the secret access key again.

The service must complete each upload within 90 seconds. If an upload takes longer, the export for that hour fails and the export status shows `The endpoint did not respond in time`. Pulumi Cloud doesn't retry a failed hour. To export it, [backfill the audit logs](#backfill-historical-audit-logs) for that hour.

## Backfill historical audit logs

After you configure an Amazon S3 or S3-compatible export, you can export historical audit logs that are still available in Pulumi Cloud.

1. Navigate to the organization's **Settings**.
1. Navigate to **Audit Logs**.
1. Select **Backfill audit logs**.
1. Choose a **Start time** and **End time** for the events to export.
1. Select **Start backfill**.

The backfill runs in the background and writes one file for each hour in the selected range. The backfill panel shows progress and the final status.

Each backfill can cover up to 31 days, and only one backfill can run at a time. To export a longer period, start the next backfill after the previous one completes. If the export of an hour fails, the backfill stops. Correct the problem, then start a new backfill.

{{% notes type="info" %}}
On a self-hosted installation, to export to a service on a private network, list `AUDIT_LOG_EXPORT` in `PULUMI_DISABLE_SSRF_PROTECTION`. See [SSRF protection](/docs/administration/self-hosting/components/api/#ssrf-protection).
{{% /notes %}}

## Exports while an organization is locked

Pulumi Cloud doesn't export audit logs while your organization is locked, for example after its subscription ends. The export status shows `Skipped: organization is locked`, and a backfill that is already running stops before it completes.

After the organization is unlocked, hourly exports resume with new events, but Pulumi Cloud doesn't export the hours that it skipped. To export them, [backfill the audit logs](#backfill-historical-audit-logs) from one hour before the lock to the time of the unlock. If the lock stopped a backfill, start a new backfill for the same range.
