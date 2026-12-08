---
title: "AWS re:Invent 2026 Recap for Platform Teams"
date: 2026-12-09
draft: false
meta_desc: "A recap of the AWS re:Invent 2026 announcements that matter to platform teams: Ops Agent, agent identities, fleet governance, and new GPU capacity."
feature_image: feature.png
authors:
    - pulumi-content-team
tags:
    - aws
    - reinvent
    - ai-agents
    - platform-engineering
    - security
category: perspectives
faq_schema: true
social:
    twitter: |
        re:Invent 2026 was about agents in production: AWS Ops Agent, IAM identities for agents and workloads, and an Agent Registry fleet view.

        Our recap of what platform teams should take back, with links to each AWS announcement and a short note on what to do in code.
    linkedin: |
        AWS re:Invent 2026 (November 30 to December 4) put agents in production at the center. AWS DevOps Agent became AWS Ops Agent, IAM gained verifiable identities for agents and workloads in preview, and Agent Registry added a fleet view for governance.

        This recap walks through the announcements that change how platform teams build on AWS, flags which ones are generally available and which are still in preview, and ends with a short list of what to do this quarter.

        Every claim links to the AWS announcement it comes from.
    bluesky: |
        re:Invent 2026 recap for platform teams: Ops Agent, agent and workload identity in IAM, Agent Registry fleet view, and new GPU capacity.

        What is GA, what is preview, and what to do in code.
---

AWS re:Invent 2026 (November 30 to December 4, Las Vegas) centered on agents running in production: AWS Ops Agent for operations work, IAM identities for agents and workloads, governance tools for agent fleets, and new GPU capacity. For platform teams, the practical takeaway is to provision, identify, and constrain agents in code, the same way you treat any other workload.

This recap covers the announcements that change how platform teams build on AWS, with the status of each and a note on what to do about it.

<!--more-->

AWS did not publish a single list of top announcements, so the sources here are the keynote recap posts ([agents](https://aws.amazon.com/blogs/aws/aws-builds-for-more-ambitious-agents/), [security](https://aws.amazon.com/blogs/aws/aws-is-making-a-higher-standard-of-security-possible/), and [developers](https://aws.amazon.com/blogs/aws/aws-builds-new-paths-from-idea-to-app-for-developers/)) and the individual What's New posts linked in each section. Many of the new services are in preview, so check the status before you plan around one.

## What does AWS Ops Agent change for teams that ship infrastructure?

AWS Ops Agent is the new name for AWS DevOps Agent. In the announcement, AWS wrote that it is "evolving AWS DevOps Agent into AWS Ops Agent, your command center for agent-driven operations" ([AWS Cloud Operations blog](https://aws.amazon.com/blogs/mt/aws-ops-agent-evolution-of-aws-devops-agent/)). Two pieces matter most to teams that change infrastructure for a living.

The first is [code change risk analysis](https://aws.amazon.com/about-aws/whats-new/2026/12/ops-agent-code-change-analysis/), which is generally available. It reviews a change before deployment and checks whether it "will break your observability metrics and alarms" and whether IAM or resource policies in production "will stop the code change from working as expected." You can set review depth per branch, so a coding agent's pull request gets a quick static pass while a merge to main gets deeper verification testing. It is free through February 2, 2027, then billed as separate line items.

The second is [directed mitigation plans](https://aws.amazon.com/about-aws/whats-new/2026/12/aws-ops-agent-directed-mitigation-plans/). During an incident, you define which actions Ops Agent can take and approve actions before they run, and the agent checks that each action is safe before applying it.

What to do in code: both features reason better when the change is a reviewable diff with a preview attached. Keep infrastructure changes in pull requests, run a preview on every one, and make the preview output part of the review, so that Ops Agent and your human reviewers evaluate the same thing. If you want an agent that works on your Pulumi stacks directly, [Pulumi Agents and Neo](/docs/ai/agents/) follow the same pattern of proposing changes as pull requests for your team to review.

## How do AWS's new agent identities fit with the IAM roles you already manage?

AWS added verifiable identities for AI agents and workloads to IAM, in preview in all commercial Regions ([What's New](https://aws.amazon.com/about-aws/whats-new/2026/12/aws-iam-agent-workload-identity/)). AWS describes the model this way: "The role defines what it can do. The identity shows exactly which agent made each request." You can reference the identity in IAM policies and audit it in AWS CloudTrail. Identities follow the SPIFFE standard and use short-lived credentials, including JSON Web Tokens and X.509 certificates, that renew automatically.

Two related previews round out the picture. [AWS IAM Credential Broker](https://aws.amazon.com/about-aws/whats-new/2026/11/aws-iam-credential-broker-preview/) gets agents credentials for external services, and [Amazon EKS Pod Identity](https://aws.amazon.com/about-aws/whats-new/2026/12/eks-supports-iam-for-agents-preview/) can now give each pod's agent or workload its own identity, enabled through the EKS console, AWS CLI, EKS API, or AWS CloudFormation. AWS also wrote a [security blog post](https://aws.amazon.com/blogs/security/aws-iam-now-gives-each-ai-agent-and-workload-its-own-identity-preview/) on the feature.

What to do in code: the identity builds on roles, so the role design is still yours. Give each agent its own role and its own Pod Identity association, scoped to the one job it does. This example does that for a hypothetical triage agent running on an existing EKS cluster, using the [`aws.eks.PodIdentityAssociation`](/registry/packages/aws/api-docs/eks/podidentityassociation/) resource:

```typescript
import * as aws from "@pulumi/aws";

const agentRole = new aws.iam.Role("triage-agent", {
    assumeRolePolicy: JSON.stringify({
        Version: "2012-10-17",
        Statement: [{
            Effect: "Allow",
            Principal: { Service: "pods.eks.amazonaws.com" },
            Action: ["sts:AssumeRole", "sts:TagSession"],
        }],
    }),
});

new aws.iam.RolePolicyAttachment("triage-agent-readonly", {
    role: agentRole.name,
    policyArn: "arn:aws:iam::aws:policy/ReadOnlyAccess",
});

new aws.eks.PodIdentityAssociation("triage-agent", {
    clusterName: "platform",
    namespace: "agents",
    serviceAccount: "triage-agent",
    roleArn: agentRole.arn,
});
```

This sets up the role and association that exist today. The new agent and workload identity setting for EKS Pod Identity is a preview feature, and this post does not claim it is available in the Pulumi AWS provider. Check the provider's release notes before you depend on it.

## How do you govern a fleet of agents on AWS?

Four announcements address this from different angles.

[AWS Agent Registry fleet view](https://aws.amazon.com/about-aws/whats-new/2026/12/aws-agent-registry-fleet-view-governance/) is generally available. It gives platform administrators "one view of every agent running across their AWS organization, with risk signals, one-click quarantine and discovery policies." For EKS, teams declare an agent by adding a reserved label to its deployment. Shadow-agent detection on EKS, which finds workloads that behave like agents but were never registered, is in preview.

[AWS Greenlight](https://aws.amazon.com/about-aws/whats-new/2026/12/aws-greenlight-preview/), in preview, is an automated reasoning service for agent rules. Approved rules are enforced outside the agent with deterministic checks on every action before it runs, and policies deploy to Amazon Bedrock AgentCore Gateway.

[AWS Continuum for agents](https://aws.amazon.com/about-aws/whats-new/2026/12/aws-continuum-for-agents-gated-preview/) is in gated preview, and its [software supply chain capability](https://aws.amazon.com/about-aws/whats-new/2026/12/continuum-software-supply-chain-preview/) checks open-source packages and MCP servers before they are installed. [AWS Assurance](https://aws.amazon.com/about-aws/whats-new/2026/12/aws-assurance-ga/) is generally available and covers 15 or more compliance frameworks.

What to do in code: the reserved-label step is a good example of governance that belongs in the deployment manifest, so a missing label fails review rather than surfacing later as a shadow agent. Treat registration labels, identity associations, and policy attachments as required parts of your agent component, and let policy checks in CI block deployments that omit them.

## What new compute and platform capacity matters?

[Amazon EC2 P7-VeraRubin UltraServers and P7-Rubin instances](https://aws.amazon.com/about-aws/whats-new/2026/12/amazon-ec2-p7-verarubin-rubin-available/) are generally available through EC2 Capacity Blocks for ML. P7-VeraRubin UltraServers are in US East (N. Virginia) and P7-Rubin instances are in US West (Oregon). AWS lists 2.3x the GPU compute of P6e-GB300 UltraServers for the former and 2.6x the GPU compute of P6-B300 instances for the latter. Because capacity comes in time-boxed blocks in specific Regions, scheduling and Region choice become infrastructure decisions your team needs to encode, not defaults.

Before the event, on November 24, AWS also announced that [CloudFormation added 206 resource types across 88 services](https://aws.amazon.com/about-aws/whats-new/2026/11/cloudformation-coverage-expansion/), including Amazon Bedrock AgentCore PolicyEngine, and that Cloud Control API supports all of them. Tooling built on those APIs can pick up new types faster than hand-written resource definitions, but confirm coverage in your provider's documentation before you plan around a specific type.

## What should platform teams do this quarter?

Start with the items that are generally available: try Ops Agent code change risk analysis on one repository while it is free, and review Agent Registry fleet view if you run agents on EKS or AgentCore. Then run a small proof of concept on the identity previews in a sandbox account, with one role and one association per agent. Hold production dependencies on anything in preview until AWS publishes general availability and pricing.

| Announcement | Status at time of writing | Where to start |
| --- | --- | --- |
| Ops Agent code change risk analysis | Generally available | One repository, static analysis on pull requests |
| Agent Registry fleet view | Generally available | Label EKS agent deployments |
| IAM agent and workload identity | Preview | Sandbox account, one role per agent |
| EKS Pod Identity agent identity | Preview | Existing Pod Identity associations |
| Greenlight | Preview | Rules for one low-risk agent |
| P7-VeraRubin and P7-Rubin | Generally available | Capacity Blocks in listed Regions |

## Frequently asked questions

### When was AWS re:Invent 2026?

AWS re:Invent 2026 ran from November 30 to December 4, 2026, in Las Vegas.

### Which re:Invent 2026 announcements are generally available?

Among the ones covered here, Ops Agent code change risk analysis, Agent Registry fleet view, AWS Assurance, and the EC2 P7-VeraRubin and P7-Rubin instances are generally available. IAM agent and workload identity, IAM Credential Broker, EKS Pod Identity agent identity, and Greenlight are in preview, and Continuum for agents is in gated preview.

### Is AWS DevOps Agent still available?

AWS announced that it is evolving AWS DevOps Agent into AWS Ops Agent, and the What's New posts now refer to Ops Agent as "formerly DevOps Agent." See the [AWS Cloud Operations blog post](https://aws.amazon.com/blogs/mt/aws-ops-agent-evolution-of-aws-devops-agent/) for details.

### Can I manage the new AWS agent features with Pulumi today?

Roles, policies, and EKS Pod Identity associations are available as Pulumi AWS provider resources today, as the example above shows. Support for the newest preview settings varies by feature, so check the provider's release notes and the registry documentation for the specific resource before you rely on it.
