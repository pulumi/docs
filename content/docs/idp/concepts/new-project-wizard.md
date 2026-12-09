---
title: New Project Wizard
title_tag: Get started with New Project Wizard
h1: New Project Wizard
meta_desc: Learn how to create new projects from Organization Templates, with Pulumi Deployments configured out-of-the-box.
menu:
  idp:
    name: New Project Wizard
    parent: idp-concepts
    weight: 30
    identifier: idp-concepts-new-project-wizard
aliases:
- /docs/idp/developer-portals/new-project-wizard/
- /docs/pulumi-cloud/developer-platforms/new-project-wizard/
- /docs/pulumi-cloud/developer-portals/new-project-wizard/
---

The New Project Wizard (NPW) is an interactive interface in the Pulumi Cloud console that streamlines creating new [projects](/docs/iac/concepts/projects/) and [stacks](/docs/iac/concepts/stacks/). The wizard consolidates multiple setup tasks into a single workflow, allowing you to configure project settings, repository details, stack [configuration](/docs/iac/concepts/config/), [deployment settings](/docs/deployments/concepts/), and service assignments all in one place.

## What the New Project Wizard does

The New Project Wizard supports three primary workflows:

1. **Create a new project from a template**: Create a new project and its first stack by forking code from a Pulumi organization [template](/docs/idp/concepts/organization-templates/). This creates a copy of the template code in your repository, which you can then modify independently.
1. **Add a no-code stack to a template**: Add a new stack to an organization template without forking the template code. The template code remains the single source of truth, and the stack references the template directly.
1. **Add a stack to an existing project**: Add a new stack to any existing Pulumi project, whether or not it was originally created from a template.

## Configuration options

Within the New Project Wizard, you can configure:

- **Project configuration**: When creating a new project, set the project name, description, and other metadata
- **Destination repository**: Select an existing repository or create a new one on [GitHub](/docs/integrations/version-control/github-app/), [Azure DevOps](/docs/integrations/version-control/azure-devops-integration/), [GitLab](/docs/integrations/version-control/gitlab/), or [Bitbucket](/docs/integrations/version-control/bitbucket/)
- **Stack configuration values**:
  - Import [ESC environments](/docs/esc/concepts/environments/) to provide configuration and secrets
  - Set individual configuration values using a form-based interface (see note below)
- **Deployment settings**: Configure [Pulumi Deployments](/docs/deployments/concepts/) for the new stack, including [drift detection and remediation](/docs/deployments/concepts/drift/)
- **Permissions**: Select the service principal or team the stack's deployments [run as](/docs/deployments/concepts/settings/pulumi-cloud-role/#choosing-it-in-the-new-project-wizard). The wizard gives it the access it needs on the new stack.
- **Service assignment**: Assign the new stack to a Pulumi IDP [Service](/docs/idp/concepts/services/)

{{% notes type="info" %}}
Configuration value forms are displayed in two scenarios:

1. When the project file (`Pulumi.yaml`) includes a `config` section directly
1. When the project file references an upstream template via `Pulumi.yaml` (e.g., `pulumi:template: https://github.com/org/repo/tree/HEAD/template-name`)

In the second scenario, the form uses the config section from the upstream template.
{{% /notes %}}

## Accessing the New Project Wizard

You can access the New Project Wizard from multiple locations in the Pulumi Cloud console:

To create a new project from a template (fork) or add a no-code stack to a template (no fork):

- Navigate to **Stacks** → **Create Project** → select a template from the card view → select **Use this Template**
- Navigate to **Platform** → **Templates** → select a template → select **Deploy with Pulumi**

To add a stack to an existing project:

- Navigate to **Stacks** → select a stack → select **Add Stack**

## Requirements by deployment method

The wizard offers a deployment method for each new stack. What each one requires:

- **Pulumi Deployments (VCS-backed)**: writes the stack's configuration to a Git repository. Supported on [GitHub](/docs/integrations/version-control/github-app/), [Azure DevOps](/docs/integrations/version-control/azure-devops-integration/), [GitLab](/docs/integrations/version-control/gitlab/), and [Bitbucket](/docs/integrations/version-control/bitbucket/). Your organization needs an integration for that provider, and you need to authorize your individual account with it.
- **Pulumi Deployments (no-code)**: stores the stack's configuration in a [Pulumi ESC](/docs/esc/) environment instead of a repository. See [no-code stacks](/docs/idp/concepts/no-code-stacks/) for its requirements — any configured VCS provider works.
- **Local deployment**: deploy the stack from your machine with the Pulumi CLI. No VCS integration required.

## VCS authorization

To use the New Project Wizard with [Pulumi Deployments](/docs/deployments/concepts/), users must authorize their VCS provider. Pulumi supports [GitHub](/docs/integrations/version-control/github-app/), [Azure DevOps](/docs/integrations/version-control/azure-devops-integration/), [GitLab](/docs/integrations/version-control/gitlab/), and [Bitbucket](/docs/integrations/version-control/bitbucket/).

For GitHub, the authorization requires permissions to manage public and private repositories and workflows. Pulumi uses these permissions to read template sources, write template content into repositories, and optionally create new repositories. While the authorization request includes additional repository permissions, Pulumi does not use all of them. This is due to GitHub lacking fine-grained repository permissions as part of the [OAuth application scopes](https://docs.github.com/en/apps/oauth-apps/building-oauth-apps/scopes-for-oauth-apps#available-scopes).

{{% notes type="info" %}}
Make sure you configure a [version control integration](/docs/integrations/version-control/) to ensure the New Project Wizard works seamlessly with [Pulumi Deployments](/docs/deployments/concepts/).
{{% /notes %}}
