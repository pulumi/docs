---
title_tag: "Pulumi Cloud: Role-Based Access Control (RBAC)"
meta_desc: Learn about role-based access control in Pulumi Cloud and how it helps manage access to resources
title: "Role-Based Access Control (RBAC)"
h1: "Role-Based Access Control (RBAC)"
aliases:
  - /docs/pulumi-cloud/access-management/rbac/
  - /docs/administration/access-identity/rbac/
  - /docs/administration/access-identity/
  - /docs/pulumi-cloud/access-management/
menu:
  administration:
    parent: administration-concepts
    weight: 8
    identifier: administration-concepts-rbac
---

Role-Based Access Control (RBAC) in Pulumi Cloud controls who can access which resources in your organization and what actions they can take. You compose access from reusable building blocks — scopes, permission sets, and roles — and assign it to users, teams, service principals, and machine tokens.

{{% notes type="info" %}}
Choosing roles is available in the Pro and Enterprise editions: admins pick the organization's [default role](/docs/administration/concepts/rbac/default-roles/), give each member any built-in or custom role, and use custom permission sets, teams, and tag-based (ABAC) rules. The Essentials edition has no roles: each member is either an admin or not, and you manage access with [entity access](/docs/administration/concepts/rbac/entities/#entity-access); see [Access in the Essentials edition](#essentials). [Access on individual stacks, environments, and cloud accounts](/docs/administration/concepts/rbac/entities/#entity-access), the [Everyone team](/docs/administration/concepts/rbac/teams/#the-everyone-team), and [service principals](/docs/administration/concepts/rbac/service-principals/) are available in the Essentials, Pro, and Enterprise editions. The Free edition has a single member, who is the organization's admin. To learn more, see the [pricing page](/pricing/).
{{% /notes %}}

This model lets you:

- Define precise access levels for each type of resource.
- Reuse permission sets and roles instead of configuring access one resource at a time.
- Choose a [default role](/docs/administration/concepts/rbac/default-roles/) that every member gets unless you give them another one.
- Enforce least-privilege access across the organization.

## Access in the Essentials edition {#essentials}

The Essentials edition doesn't use roles. Instead:

- **Members** are either admins or not. Admins can manage everything, including members and settings. Other members can see the organization's stacks, environments, and cloud accounts, create their own, and manage what they create.
- **[Entity access](/docs/administration/concepts/rbac/entities/#entity-access)** gives a member, the [Everyone team](/docs/administration/concepts/rbac/teams/#the-everyone-team), or a service principal more access to a single stack, environment, or cloud account.
- **[Organization access tokens](/docs/administration/concepts/access-tokens/#creating-an-organization-access-token), [service principals](/docs/administration/concepts/rbac/service-principals/), and [deployments](/docs/deployments/concepts/settings/pulumi-cloud-role/)** get one organization-wide permission: **Admin**, **Write**, or **Read**. Read can view the organization's stacks, environments, and cloud accounts, Write can also create and change them, and Admin can manage everything.

The rest of this section's pages describe roles, which are part of the Pro and Enterprise editions.

## Where roles apply

Roles apply to these kinds of principals in Pulumi Cloud:

- **Users**: Each organization member has exactly one organization role: the organization's default role, another built-in role, or a custom role. A member can also be [given a permission set directly](/docs/administration/concepts/rbac/entities/#entity-access) on specific stacks, environments, and cloud accounts.
- **[Teams](/docs/administration/concepts/rbac/teams/)**: A team can be granted access two ways — through **roles** and through **entity access** granted directly on specific stacks, environments, and cloud accounts (outside of any role). Members of a team receive the union of the team's roles, its direct entity access grants, and their own user role.
- **[Service principals](/docs/administration/concepts/rbac/service-principals/)**: Non-human identities for automation, such as a stack's deployments. A service principal holds its own roles and entity access and never follows the default role, so without a role it can reach only what it was explicitly granted.
- **[Team tokens](/docs/administration/concepts/access-tokens/#team-access-tokens)**: Machine tokens that act on behalf of a team, authenticating as the team's [service principal](/docs/administration/concepts/access-tokens/#how-team-tokens-are-identified). A team token's permissions are the union of the roles and entity access assigned to its team. In organizations on the permissive [permission mode](/docs/administration/concepts/rbac/permission-modes/), it also gets the organization-wide default permissions.
- **[Organization access tokens](/docs/administration/concepts/access-tokens/#creating-an-organization-access-token)**: Machine tokens that are assigned exactly one role defining the token's permissions across the organization.

## How permissions accumulate for users

Access in Pulumi Cloud is built up progressively. A user's effective permissions are the union of every grant that applies to them — from the broadest organizational constraints down to the most resource-specific automatic grants.

{{% notes type="info" %}}
All grants are strictly **additive**: no rule can revoke access that another rule provides.
{{% /notes %}}

For example, a member who belongs to two teams accumulates the permissions of their own user role and entity access, plus every role assigned to each of those teams, as well as any entity access those teams grant directly:

```mermaid
flowchart LR
    UR["User role<br/>(e.g. Builder)"] --> EFF["Effective permissions<br/>(union of all grants)"]
    UE["Entity access<br/>(e.g. Stack Write<br/>on one stack)"] --> EFF
    TA["Team A roles<br/>+ entity access"] --> EFF
    TB["Team B roles<br/>+ entity access"] --> EFF
    CG["Creator grants<br/>(Stack Admin on<br/>stacks they create)"] --> EFF
```

### User role

Every member of a Pulumi organization has a user role: a built-in role such as Builder, Admin, or Billing Manager, or a custom role. Members follow the organization's [default role](/docs/administration/concepts/rbac/default-roles/) unless an admin assigns them another one.

### Entity access

A member can be [given a permission set directly](/docs/administration/concepts/rbac/entities/#entity-access) on a single stack, environment, or cloud account. These grants add to the member's role and stay in place when the member's role, or the organization's default role, changes.

### Team roles and entity access grants

Members who belong to teams inherit all roles assigned to those teams, plus their own user role. Teams can also be granted [entity access](/docs/administration/concepts/rbac/teams#team-entity-access-grants) directly on specific stacks, environments, and cloud accounts, outside of any role; team members receive that access too. Users in multiple teams accumulate permissions from every team they belong to.

### Creator grants

Whoever creates a stack is automatically granted the Stack Admin permission set on that stack, regardless of their organization role or team memberships. This applies to machine tokens as well as to people: a stack created with an [organization or team token](/docs/administration/concepts/access-tokens/) carries the same automatic grant, held by the identity the token authenticates as rather than by the person who created the token. For an organization token that identity is the organization; for a team token, it's the team's [service principal](/docs/administration/concepts/access-tokens/#how-team-tokens-are-identified), and the team itself also receives Stack Admin on the stack.

Like every other grant, a creator grant is additive, so no role or organization-wide setting suppresses it. This matters most for automation: a long-lived machine token accumulates a creator grant on every stack it has ever created, so its standing access grows well beyond what its assigned role suggests. For automation that creates stacks, have the run remove the grant or transfer stack ownership to a break-glass user or team once the stack exists, so the token keeps only the access its role provides.

To change a creator grant after the fact, open the stack, go to **Settings** > **Access**, and select **Reassign** on the **Owner** row to transfer ownership to another member, such as a break-glass user. The creator grant can't be deleted from the **Access** page; reassigning ownership is how you remove it from the identity that created the stack.

## RBAC Constructs

Pulumi Cloud's RBAC system is built on these core concepts:

- [**Scopes**](/docs/administration/concepts/rbac/scopes): Granular access rights that define specific actions on resources
- [**Permission sets**](/docs/administration/concepts/rbac/permission-sets): Predefined bundles of scopes that are commonly used together
- [**Entities and organization-level access**](/docs/administration/concepts/rbac/entities): The Pulumi Cloud objects that permission sets are granted on — stacks, environments, and cloud accounts — plus the organization-level access that governs org-wide operations. (Pulumi uses "entity" rather than "resource" here to avoid confusion with cloud infrastructure resources.)
- [**Roles**](/docs/administration/concepts/rbac/roles): Collections of permission sets applied to entities and assigned to principals. The access rules in a role that apply to entities may be applied to all entities of that type, explicitly selected entities, or they can be [tag-based (ABAC) rules](/docs/administration/concepts/rbac/roles#tag-based-abac-rules).
- [**Teams**](/docs/administration/concepts/rbac/teams): Groups of users that can be assigned roles
- [**Service principals**](/docs/administration/concepts/rbac/service-principals/): Non-human identities with their own roles and entity access, for deployments and other automation
- [**Permission modes**](/docs/administration/concepts/rbac/permission-modes/): An organization-wide setting that decides whether deployments and machine tokens get only the access they were explicitly given

These constructs build on one another. Scopes are bundled into permission sets; a permission set applied to a set of entities forms an entity access rule; and a role combines one or more entity access rules with an organization access level. The completed role is then assigned to principals. See [Roles](/docs/administration/concepts/rbac/roles) for a diagram of how a role is composed.
