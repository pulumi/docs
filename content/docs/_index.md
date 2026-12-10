---
title: Documentation
linktitle: Docs
meta_desc: Pulumi docs for infrastructure as code in TypeScript, Python, Go, C#, Java, YAML, and HCL, plus ESC secrets management, Discovery, and the Neo AI agent.
meta_image: /images/docs/opengraph-docs.png
layout: main-home
notitle: true
docs_home: true
nobreadcrumb: true
h1: Ship infrastructure with Pulumi
description: <p>Pulumi is an <a href="https://github.com/pulumi/pulumi" target="_blank">open source</a> <a href="https://www.pulumi.com/topics/infrastructure-as-code/">infrastructure as code</a> platform that lets you and your coding agent build and manage cloud infrastructure in the language you choose, including TypeScript, Python, Go, and HCL.</p>
outputs:
- HTML
- markdown
- llmsitemap
cascade:
  outputs:
  - HTML
  - markdown
sections:
- type: get-started
  heading: Get started
  cards:
  - icon: compass
    heading: Deploy your first project
    description: Install the Pulumi CLI and deploy your first stack in minutes, with or without a coding agent.
    link: /up/
    link_label: Get started
  - icon: terminal-window
    heading: Install the CLI
    commands:
    - os: macOS
      command: brew install pulumi/tap/pulumi
    - os: Windows
      command: winget install --exact --id Pulumi.Pulumi
    - os: Linux
      command: curl -fsSL https://get.pulumi.com | sh
    link: /docs/install/
    link_label: All install options
  - icon: head-circuit
    heading: Use your coding agent
    prompt_intro: "Paste this prompt for your agent:"
    prompt: Fetch https://www.pulumi.com/onboard.md and follow its instructions to get me started with Pulumi.
    link: /docs/ai/coding-agents/
    link_label: Coding agent guide
- type: button-cards
  heading: Work with AI agents
  cards:
  - icon: head-circuit
    heading: Agent Skills
    description: Teach Claude Code, Codex, and other coding agents how to work with Pulumi.
    link: /docs/ai/concepts/agent-skills/
  - icon: plugs-connected
    heading: Pulumi MCP server
    description: Let your agent list your stacks and look up resource schemas.
    link: /docs/ai/guides/set-up-mcp-server/
  - icon: custom/pulumi-neo
    heading: Pulumi Agents
    description: Hand a change to Neo, or set up agents that investigate failed updates and drift on their own.
    link: /docs/ai/
- type: product-list
  heading: Capabilities
  items:
  - icon: custom/pulumi-iac
    heading: Infrastructure as code
    description: Define and manage cloud infrastructure using TypeScript, Python, Go, .NET, Java, YAML, and HCL.
    link: /docs/iac/
  - icon: cloud
    heading: Pulumi Cloud
    description: Manage state, secrets, access control, policies, and drift detection for your team.
    link: /docs/iac/concepts/pulumi-cloud/
  - icon: custom/pulumi-neo
    heading: Infrastructure AI
    description: Investigate incidents and maintain infrastructure with Pulumi Agents, or write Pulumi code with your coding agent.
    link: /docs/ai/
  - icon: rocket-launch
    heading: Deployments & workflows
    description: Cloud-hosted deployments, drift detection, state management, and automation.
    link: /docs/deployments/
  - icon: custom/pulumi-delivery
    heading: Delivery
    description: Write release pipelines as Pulumi programs that promote changes through stages, stacks, jobs, and approval gates.
    link: /docs/delivery/
  - icon: custom/pulumi-secrets
    heading: Secrets & configuration
    description: Centralized secrets and configuration management with environments.
    link: /docs/esc/
  - icon: custom/pulumi-insights
    heading: Discovery & governance
    description: Search, compliance, and policy enforcement across your cloud infrastructure.
    link: /docs/discovery-governance/
  - icon: custom/pulumi-idp
    heading: Internal developer platform
    description: Self-service infrastructure with templates, guardrails, and developer portals.
    link: /docs/idp/
  - icon: buildings
    heading: Administration
    description: Manage organizations, access, security, and self-hosting.
    link: /docs/administration/
  - icon: plug
    heading: Integrations
    description: Connect Pulumi with the clouds, version control systems, and tools you already use.
    link: /docs/integrations/
- type: button-cards
  heading: Learn and explore
  cards:
  - icon: blueprint
    heading: Start with a template
    description: Choose from dozens of ready-made starter projects for common cloud architectures.
    link: /dev/templates/
  - icon: list-checks
    heading: Follow a tutorial
    description: Learn Pulumi hands-on by building and deploying real cloud infrastructure.
    link: /dev/tutorials/
  - icon: package
    heading: Browse the Registry
    description: Browse AWS, Azure, Google Cloud, Kubernetes, and hundreds of clouds and services.
    link: /registry/
- type: link-list
  heading: Migrate to Pulumi
  cards:
  - heading: From Terraform or OpenTofu
    description: Run your existing HCL with Pulumi, convert to another language, or use Pulumi Cloud as a state backend.
    link: /docs/iac/guides/migration/migrating-to-pulumi/from-terraform/
  - heading: From AWS CDK
    description: Migrate your existing AWS CDK applications.
    link: /docs/iac/guides/migration/migrating-to-pulumi/from-cdk/
  - heading: From CloudFormation
    description: Migrate your existing CloudFormation templates or coexist with existing stacks.
    link: /docs/iac/guides/migration/migrating-to-pulumi/from-cloudformation/
  - heading: From Azure Resource Manager
    description: Replace or coexist with ARM templates.
    link: /docs/iac/guides/migration/migrating-to-pulumi/from-arm/
  - heading: From Kubernetes YAML
    description: Migrate your existing Kubernetes YAML or Helm charts, or coexist with them.
    link: /docs/iac/guides/migration/migrating-to-pulumi/from-kubernetes/
  - heading: From Serverless Framework
    description: Import existing resources and translate serverless.yml to Pulumi code.
    link: /docs/iac/guides/migration/migrating-to-pulumi/from-serverless/
- type: cards-logo-label-link
  heading: Languages
  description: <p>Write Pulumi programs in the language you already use.</p>
  cards:
  - label: Node.js
    icon: icon-32-32 node-color-32-32
    link: /docs/iac/languages-sdks/javascript/
  - label: Python
    icon: icon-32-32 python-color-32-32
    link: /docs/iac/languages-sdks/python/
  - label: Go
    icon: icon-32-32 go-color-32-32
    link: /docs/iac/languages-sdks/go/
  - label: .NET
    icon: icon-32-32 dotnet-color-32-32
    link: /docs/iac/languages-sdks/dotnet/
  - label: Java
    icon: icon-32-32 java-color-32-32
    link: /docs/iac/languages-sdks/java/
  - label: YAML
    icon: icon-32-32 yaml-color-32-32
    link: /docs/iac/languages-sdks/yaml/
  - label: HCL
    icon: icon-32-32 hcl-color-32-32
    link: /docs/iac/languages-sdks/hcl/
- type: releases
  heading: Latest releases
  count: 4
- type: link-row
  heading: Reference and help
  links:
  - label: Reference
    icon: book-open
    link: /docs/reference/
  - label: Support
    icon: lifebuoy
    link: /docs/support/
  - label: Community Slack
    icon: brand/slack
    link: https://slack.pulumi.com/
  - label: llms.txt
    icon: file-text
    link: /llms.txt
---
