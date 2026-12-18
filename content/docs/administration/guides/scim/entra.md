---
title_tag: Configuring Microsoft Entra ID | SCIM
meta_desc: This page describes how to support SCIM 2.0 functionality between Pulumi and Entra ID.
title: Microsoft Entra ID
h1: "SCIM: Configuring Microsoft Entra ID"
menu:
  administration:
    name: Entra ID
    parent: administration-guides-scim
    weight: 1
    identifier: pulumi-cloud-access-management-scim-entra
aliases:
  - /docs/guides/scim/azuread/
  - /docs/administration/access-identity/scim/azuread
  - /docs/pulumi-cloud/access-management/scim/entra/
  - /docs/pulumi-cloud/access-management/scim/azuread/
  - /docs/administration/access-identity/scim/entra/
pulumi_cloud_feature: scim
---

This document outlines the steps required to configure automatic provisioning/deprovisioning of your users and groups in Pulumi using SCIM 2.0.

For the capabilities and attributes Pulumi's SCIM implementation supports, see [SCIM provisioning](/docs/administration/concepts/scim/#capabilities).

## Prerequisites

* Your organization must already be configured to use [SAML SSO](/docs/administration/guides/saml/entra/) with Pulumi.
* You must be an admin of your Pulumi organization.
* (Optional, but highly recommended) You should have more than one admin for your Pulumi organization.

## Enabling Automatic Provisioning

1. Navigate to the Microsoft Entra ID application where you have configured Single Sign On using SAML with Pulumi.
2. Select **Enterprise Applications** and select the app in which you configured Single Sign On with Pulumi earlier.
3. Select the **Provisioning** feature, and change the value of **Provisioning Mode** to **Automatic**.

### Admin Credentials

Under the **Admin Credentials** section of the **Provisioning** feature, fill out the form as follows:

* **Tenant URL**: `https://api.pulumi.com/scim/v2/{orgName}`, where `{orgName}` must be replaced with your organization’s login name (not display name). If you do not know this, navigate to your SAML settings and look at the SSO URL. It will have your organization’s login name in the URL.
* **Secret Token**: You will use a token from [Pulumi Cloud](https://app.pulumi.com/signin) as the authorization bearer token. To generate a token, navigate to your org in Pulumi Cloud, select **Settings**, then **Access Management**, and then in the **SCIM** section, generate a new token if you have never generated one for your org or regenerate it if you have already done so in the past.

{{% notes type="info" %}}
Once you generate the token, save it securely. Neither Pulumi Cloud nor Pulumi support can retrieve a token once it's been initially generated. If you lose and need the SCIM token again, you'll have to generate a new token, invalidating any previous tokens for your Pulumi organization.
{{% /notes %}}

Select **Test Connection**. You should get a success notification once the connection is successful.

### Mappings

Make sure the **Provision Microsoft Entra ID _Users_** mapping is enabled.

{{% notes type="info" %}}
If you are not yet ready to enable provisioning for Groups, disable that.
{{% /notes %}}

![mappings](/images/docs/reference/service/scim/azuread/mappings.png)

### Adjust User Attribute Mappings

Update the mapping for **userName** so that it applies **Only during object creation**. In the **Mappings** expansion panel, select **Provision Microsoft Entra ID _Users_** and then select the corresponding attribute mapping.

In the configuration window, change the value of the **Apply this mapping** drop-down to **Only during object creation**.

Make sure the mapping for the **userName** attribute is sourced from **userPrincipalName**, as indicated by the **Source attribute** drop-down.

The mapping should now be updated as shown below:

![userName](/images/docs/reference/service/scim/azuread/userName.png)

### Remove Unused Attributes

Delete all attributes **except** for the following using the **Delete** button:

* userName
* active
* displayName
* emails[type eq "work"].value
* name.givenName
* name.familyName

### Set The Emails Attribute To Required

In the user attribute mappings editor, scroll-down and click the **Show advanced options** checkbox and then the **Edit attribute list for customappsso** link.

![advanced options](/images/docs/reference/service/scim/azuread/advanced_options.png)

Check the **required** checkbox for the **emails** attribute, and click **Save**.

![email required](/images/docs/reference/service/scim/azuread/email_required.png)

You are now done with the Mappings configuration. Click **Save** and close the child windows/blades until you get back to the main **Provisioning** window where you can see the **Provisioning Status** drop-down.

## Enable Group Provisioning

{{% notes type="warning" %}}
**Team name character limit**: Pulumi team names created via SCIM must be 100 characters or fewer. If your Entra group name is longer than that, rename the group before pushing it to Pulumi. Otherwise, provisioning fails.
{{% /notes %}}

To enable the provisioning of Entra ID groups to Pulumi Cloud, select **Edit Provisioning** and then select the **Provision Microsoft Entra ID Groups** setting under the **Mappings**
expansion panel and switch the **Enabled** setting to **Yes**.

### Update Group Attribute Mappings

Scroll-down to the Attribute Mappings section while you are editing the group provisioning setup and remove the mapping
between `objectId` and `externalId`. Click **Save** once you are done.

## Enable Provisioning

Under the **Settings** expansion panel, the **Scope** drop-down should be set to **Sync only assigned users and groups**. This ensures that only the users who are assigned to this application are synced with Pulumi, and not everyone in your Entra ID account.

![settings scope](/images/docs/reference/service/scim/azuread/settings_scope.png)

Set the **Provisioning Status** to **On** and then click **Save**.

## Assign Users and/or Groups

You must assign users to the Entra ID enterprise application to have them provisioned with an account in Pulumi. Click on the **Users and groups** feature in the left nav, and assign users and/or groups to the application by searching for them.

{{% notes type="info" %}}
If you did not enable group provisioning while you were editing the provisioning setup, click on **Edit Provisioning** and enable the **Provision Microsoft Entra ID Groups** setting as well under the **Mappings** expansion panel.
{{% /notes %}}

{{% notes type="warning" %}}
Before you assign a group, check whether your Pulumi organization already has a team with the same display name. Entra ID links the group to that team instead of creating a new one, and the team keeps the members it already had. See [A group that matches an existing team keeps the team's members](/docs/administration/concepts/scim/#a-group-that-matches-an-existing-team-keeps-the-teams-members).
{{% /notes %}}

Review the **Provisioning logs** to ensure there were no errors while provisioning the users. It may take a few minutes for logs to appear. If there were validation errors, you can correct them and try again, or contact Pulumi for support.

## Remove team members that Entra ID did not add

When Entra ID links a group to a team that already existed, the team keeps its earlier members. Entra ID removes only the members it added, so the earlier members stay, and the Pulumi Cloud console does not edit the members of a SCIM-managed team. To remove one of these members, make Entra ID add the user and then remove them:

1. In Entra ID, add the user to the group that is assigned to your Pulumi enterprise application.
1. Wait for the next provisioning cycle. In the **Provisioning logs**, confirm that Entra ID updated the group. The team in Pulumi Cloud does not change, because the user was already a member.
1. Remove the user from the group in Entra ID.
1. Wait for the next provisioning cycle, and confirm in the **Provisioning logs** that Entra ID updated the group again.
1. In Pulumi Cloud, open the team and confirm that the user is no longer a member.

The user must be provisioned to your Pulumi organization before step 1, or the group update fails. For someone who should have no access to the organization, remove them from the organization in Pulumi Cloud instead.
