---
title_tag: "Infrastructure posture report | Pulumi Policies"
meta_desc: Get a regular infrastructure posture report that checks every stack in your organization against the Pulumi Best Practices policy packs.
title: Infrastructure posture report
h1: Infrastructure posture report
menu:
  discovery-governance:
    name: Infrastructure posture report
    parent: dg-operations
    weight: 15
---

{{< pulumi-cloud >}}
The infrastructure posture report is available in the Essentials, Pro, and Enterprise editions.
{{< /pulumi-cloud >}}

The infrastructure posture report is a regular snapshot of how your organization's stacks measure up against the [Pulumi Best Practices](/docs/discovery-governance/guides/pre-built-policy-packs/) policy packs. On a schedule set by your edition, Pulumi Cloud scans the latest state of every stack in your organization against those packs and summarizes what it found: how many resources were evaluated, how many have no findings, and which issues affect the most resources.

The scan is read-only. It changes nothing in your infrastructure or your stacks, and it uses no new credentials. You don't need to assign the packs to a policy group first.

The report summarizes policy findings. It's not a compliance audit.

## How often reports arrive

| Edition | Schedule |
|---|---|
| Pro and Enterprise | Monthly, by the first of every month |
| Essentials | Every 3 months, counted from when an admin first turned on the report |

On the Essentials edition, a report that runs late doesn't move the next one. If a scheduled run ends without a report, the scan tries again at the start of next month rather than 3 months later.

If your organization changes editions, its schedule changes within a day. An upgrade to Pro or Enterprise switches to monthly reports. A downgrade to Essentials switches to the 3-month schedule, starting at the next 3-month anniversary of when the report was first turned on.

## Who can see the report

The report counts findings across every stack and cloud account in your organization, so it's available to members who can read policy results, every stack, and every cloud account. Only members who can update the organization, such as organization admins, can turn the report on or off.

While the report is off, members don't see it. Admins still do, so they can turn it back on.

## Turn on the report

1. Navigate to your organization in Pulumi Cloud.
1. Navigate to **Governance** > **Posture report** in the left navigation.
1. Review the preview, which shows how many stacks the scan covers and which packs it checks them against.
1. Select **Turn on**.

The first scan starts right away, and the first report appears on the page when it finishes. After that, new reports arrive on your edition's [schedule](#how-often-reports-arrive). Turning on the report is recorded in the [audit log](/docs/administration/concepts/audit-logs/) with your name and the time.

If you select **Not now**, the report stays off and members don't see the page. An admin can turn it on at any time from the same page.

If the first scan ends without a report, the page says why:

- **Nothing to report yet:** your organization had no stacks to scan. The next report covers any stacks you create.
- **Your first report couldn't be prepared:** the scan couldn't evaluate enough of your stacks. The next scan tries again at the start of next month.

## Read the report

The report opens with the scope of the scan:

- **Stacks evaluated:** the stacks whose latest state was checked, with any that failed to evaluate or weren't evaluated.
- **Resources evaluated:** the resources in those stacks.
- **Policies run:** the policies in the Pulumi Best Practices packs, and the pack versions the scan used.

### Summary and coverage

The summary counts findings. A finding is one resource failing one policy, so a resource that fails the same policy more than once counts as one finding.

Coverage is the percentage of evaluated resources with no findings. It's rounded down, so it shows 100% only when no resource has a finding.

The report covers resources managed in Pulumi stacks. It doesn't scan discovered resources from cloud accounts that Pulumi IaC doesn't manage yet.

### Top issues

Top issues group findings by policy and resource family, such as every `aws:s3` resource that fails the same policy. Groups are ranked by severity, then by how many resources they affect. Select **Show findings** on a group to see a sample of the affected resources, and open each finding in [Policy findings](/docs/discovery-governance/operations/policy-findings/), where you can assign and resolve it.

Each report is a snapshot. It doesn't change as you resolve findings; the next report reflects the change.

### Past reports

Use the report menu at the top of the page to open a past report. A past report shows each finding's resources as they were at delivery, so its findings may have changed since. Reports are kept for a year.

### Export the report

Select **Export** to download the report:

- **Download CSV:** the report's scope, finding counts by severity, and top issues as a spreadsheet.
- **Save as PDF:** a printable version of the report, showing who exported it and when.

## Enable continuous monitoring

The report is a periodic snapshot. To track and resolve findings as they happen, select **Enable monitoring** on the report. This creates a **Pulumi Best Practices Audit** [policy group](/docs/discovery-governance/concepts/policy-as-code/policy-groups/) that evaluates every stack against the Pulumi Best Practices packs in audit mode, so findings appear in [Policy findings](/docs/discovery-governance/operations/policy-findings/) as stacks are updated. Audit policy groups never block deployments.

Enabling monitoring requires permission to create policy groups. On the Essentials edition, which doesn't include custom policy groups, the report offers an upgrade to Pro instead.

## Turn off the report

To turn off the report, an admin opens the settings menu on the report page and selects **Turn off posture reports**. This hides the report for everyone in the organization. Policy findings stay available in [Policy findings](/docs/discovery-governance/operations/policy-findings/).

Past reports are kept for a year. When an admin turns the report back on, past reports show again right away and scheduled reports resume. On Pro and Enterprise, if this month's report hasn't run yet, it runs within a day; otherwise the next one arrives at the start of next month. On Essentials, the 3-month schedule still counts from when the report was first turned on, so turning it off and on again doesn't restart it: if a report is due, it runs within a day; otherwise the next one arrives on schedule.

In-app and email notices for the report are managed separately in your notification settings.
