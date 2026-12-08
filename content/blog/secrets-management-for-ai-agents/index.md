---
title: "Secrets Management for AI Agents: Short-Lived Credentials"
date: 2026-12-09
draft: false
meta_desc: "Give each AI agent task its own short-lived, narrowly scoped cloud credential through OIDC instead of a stored key. Includes a Pulumi ESC example in Python."
feature_image: feature.png
authors:
    - pulumi-content-team
tags:
    - esc
    - secrets
    - security
    - ai-agents
category: best-practices
schema_type: auto

social:
    twitter: |
        Long-lived cloud keys are a poor fit for AI agents. A short-lived credential issued per task through OIDC leaves nothing worth stealing in the agent's context, config, or logs.

        How to set it up with Pulumi ESC, with a Python example and a comparison of static keys, vault-based secrets, and OIDC.
    linkedin: |
        An AI agent reads environment variables, prints tool output into its own context, and follows instructions it finds in the data it processes. A static cloud key that sits in any of those places is one prompt injection away from leaving your network.

        The alternative is to issue each agent task its own credential at run time, scoped to the task and expiring in minutes. This post compares static keys, vault-based secrets, and OIDC dynamic credentials, then walks through a Pulumi ESC setup for AWS with a Python launcher that opens a different environment for a read-only task and a deploy task.

        It also covers the questions that come up next: how short is short enough, what to do with API keys that cannot be federated, and what to review in the audit log.
    bluesky: |
        AI agents read env vars, echo tool output into context, and follow instructions hidden in data. A stored cloud key in any of those places is one prompt injection from leaking.

        Per-task OIDC credentials with Pulumi ESC, with a Python example.
---

Give each AI agent task its own short-lived, narrowly scoped credential, issued at run time through OpenID Connect (OIDC) federation, so no long-lived key sits in the agent's context, configuration, or logs. [Pulumi ESC](/docs/esc/) does this by exchanging a signed OIDC token for temporary cloud credentials every time an environment opens, and the credentials expire on their own.

This post compares three ways to hand credentials to an agent, then builds the OIDC version for AWS with a Python launcher.

<!--more-->

## Why are long-lived keys a poor fit for AI agents?

A long-lived key works for whoever holds it, from any machine, until someone revokes it. A human engineer keeps such a key in a password manager or a config file and rarely reads it aloud. An agent behaves differently. It inherits the environment variables of its process, reads files in its working directory, and writes tool output back into a model context that may be logged, summarized, or sent to a third party. It also acts on instructions it finds in the data it processes, which is the situation the [OWASP Top 10 for LLM Applications](https://genai.owasp.org/llmrisk/llm062025-excessive-agency/) describes under Excessive Agency: a system granted more capability than the task needs.

Each of those paths can carry a static key out of your environment. Public leaks show how often keys end up somewhere they should not be: GitGuardian's [State of Secrets Sprawl 2025](https://www.gitguardian.com/state-of-secrets-sprawl-report-2025) reports 23,770,171 new hardcoded secrets added to public GitHub repositories in 2024, up 25% year over year. Agents add more processes that read secrets and more places to print them.

Volume also matters. One engineer may use one key. A team running agents may start dozens of tasks a day, each with a different job, and a shared key forces every task to carry the permissions of the most privileged one. Revoking that key interrupts all of them at once.

## What are the options for agent credentials?

There are three common patterns. Each is reasonable in some setting, and the table shows where they differ.

| | Static keys | Vault-based secrets | OIDC dynamic credentials |
| --- | --- | --- | --- |
| Credential lifetime | Until someone rotates it | Lease-based, minutes to hours | Minutes to hours, set per session |
| Where the secret lives | Config file, CI variable, or secret store | Secrets server, issued on request | Nowhere at rest; minted at open time |
| What the agent authenticates with | The key itself | A Vault token or auth-method identity | A signed OIDC token with a pinned subject |
| Scope granularity | Whatever the key's owner has | Per role or policy | Per IAM role, plus optional session policies |
| Revocation | Delete the key and break every consumer | Revoke the lease or token | Let it expire, or detach the role's trust |
| Audit trail | Cloud logs show the key, not the task | Vault audit log and cloud logs | ESC audit log and a session name in cloud logs |
| Operational cost | Low to start, high to rotate | You run and secure the Vault service | Trust policy per cloud account |
| Fit for agents | Weak | Good, with the service to operate | Good, with nothing stored |

Static keys are the easiest to start with and the hardest to contain. HashiCorp Vault's dynamic secrets are a strong answer when you already operate Vault: it issues credentials on demand and attaches a [lease](https://developer.hashicorp.com/vault/docs/concepts/lease) that can be renewed or revoked. The cost is a service to run, unseal, and secure, plus a credential the agent needs in order to authenticate to Vault in the first place. OIDC federation removes that bootstrap secret. The agent's launcher proves its identity with a token, the cloud provider checks the token against a trust policy, and the provider returns credentials that expire.

The approaches also combine. ESC has [`vault-login`](/docs/esc/providers/login/vault-login/) and `vault-secrets` providers, so an environment can authenticate to Vault with OIDC and read from it, which keeps Vault policy in place while removing the stored Vault token. For a broader survey of tools, see the [secrets management tools guide](/blog/secrets-management-tools-guide/).

## How do you give an agent short-lived credentials with Pulumi ESC?

Create one IAM role per credential profile, trust ESC's OIDC issuer for that role, and describe the credentials in an ESC environment. The agent's launcher then opens the environment for the task at hand. Four steps cover it.

### Step 1: Register Pulumi Cloud as an identity provider and create a role

In AWS, add an OIDC identity provider with the URL `https://api.pulumi.com/oidc` and the audience `aws:<your-org>`. Then create a role whose trust policy pins the subject to a single environment. By default the subject has the format `pulumi:environments:org:<organization name>:env:<project name>/<environment name>`, so a role for read-only agent work can accept only the `agents/reader` environment:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::123456789012:oidc-provider/api.pulumi.com/oidc"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "api.pulumi.com/oidc:aud": "aws:acme",
          "api.pulumi.com/oidc:sub": "pulumi:environments:org:acme:env:agents/reader"
        }
      }
    }
  ]
}
```

The [AWS OIDC guide](/docs/esc/guides/configuring-oidc/aws/) shows the console steps, and its default policy uses a wildcard in the subject so any environment in your organization can assume the role. For agents, use the exact subject, as above. Attach a permissions policy that grants only what the task needs, such as read access to a set of buckets.

### Step 2: Define the environment

Create the environment `acme/agents/reader` with an `aws-login` block and a short duration:

```yaml
values:
  aws:
    login:
      fn::open::aws-login:
        oidc:
          duration: 15m
          roleArn: arn:aws:iam::123456789012:role/agent-reader
          sessionName: agent-reader
  environmentVariables:
    AWS_ACCESS_KEY_ID: ${aws.login.accessKeyId}
    AWS_SECRET_ACCESS_KEY: ${aws.login.secretAccessKey}
    AWS_SESSION_TOKEN: ${aws.login.sessionToken}
    AWS_REGION: us-west-2
```

AWS accepts session durations from 900 seconds (15 minutes) up to the role's maximum session duration, according to the [`AssumeRoleWithWebIdentity` reference](https://docs.aws.amazon.com/STS/latest/APIReference/API_AssumeRoleWithWebIdentity.html), so 15 minutes is the shortest setting. The [`aws-login` provider reference](/docs/esc/providers/login/aws-login/) also documents `policyArns`, which attaches additional managed policies to the session. The effective permissions are the intersection of the role and those policies, so a session can receive strictly less than the role allows.

### Step 3: Run the agent under the environment

The simplest launcher is the Pulumi CLI. [`pulumi env run`](/docs/iac/cli/commands/pulumi_env_run/) opens the environment, exposes the `environmentVariables` to the command, and filters secret values out of the command's output streams:

```bash
pulumi env run acme/agents/reader -- python run_agent.py
```

The agent process receives temporary AWS credentials and nothing else. There is no key in a dotfile for it to read, and the credentials stop working when the session expires. The command's lifetime defaults to two hours and the `--lifetime` flag shortens it.

### Step 4: Open a different environment for each kind of task

A launcher written with the [ESC Python SDK](/docs/esc/languages-sdks/python/) can choose the environment per task, so a summarization task never holds deploy permissions. Install it with `pip install pulumi-esc-sdk` and set `PULUMI_ACCESS_TOKEN` for the launcher:

```python
import os

import boto3
from pulumi_esc_sdk import esc_client

ORG = os.environ["PULUMI_ORG"]

# One environment per credential profile, each backed by its own IAM role.
PROFILES = {
    "inspect": ("agents", "reader"),
    "deploy": ("agents", "deployer"),
}


def aws_session_for(task_kind: str) -> boto3.Session:
    project, env = PROFILES[task_kind]
    client = esc_client.default_client()
    _, values, _ = client.open_and_read_environment(ORG, project, env)
    login = values["aws"]["login"]
    return boto3.Session(
        aws_access_key_id=login["accessKeyId"],
        aws_secret_access_key=login["secretAccessKey"],
        aws_session_token=login["sessionToken"],
        region_name="us-west-2",
    )


# A read-only task gets read-only credentials that expire in 15 minutes.
s3 = aws_session_for("inspect").client("s3")
print([b["Name"] for b in s3.list_buckets()["Buckets"]])
```

The launcher holds a Pulumi access token, so give that token only to the launcher and not to the agent. Pulumi Cloud checks open permission on the environment each time, which means you decide which identities can open `agents/deployer` and which can open only `agents/reader`. For production environments, [open approvals](/docs/esc/concepts/approvals/) require a review before anyone can open the environment and see its credentials, and update approvals require one before the environment is modified.

If you want the agent to receive the token for a service beyond your cloud, such as a package registry or an AI platform, the same pattern applies. The [OIDC tokens for any service](/blog/esc-oidc-tokens-for-any-service/) post covers the `fn::open::oidc` provider.

## How does this fit with least privilege and MCP authorization?

Credentials are one layer of three. The credential decides what cloud API calls can succeed. The tool layer decides which actions an agent may request, which the post on [scoping agent authorization for MCP](/blog/scoping-agent-authorization-mcp/) covers. The policy layer decides how narrow each role should be to begin with, which [least privilege for AI agents on Kubernetes and cloud](/blog/least-privilege-ai-agents-kubernetes-cloud/) walks through. Short-lived credentials make the other two layers more forgiving, because a mistake in tool scoping or role design exposes a credential that expires in minutes and not a key that lasts for months.

## What should you review after agents run?

Every operation on an ESC environment is recorded in your organization's [audit log](/docs/esc/administration/audit-logs/), with the timestamp, the user, the action, and the source IP address. That tells you who opened `agents/deployer` and when. On the AWS side, the `sessionName` you set in the environment appears in the session identity that CloudTrail records, so a distinct name per profile lets you find every call made under it. Review both when an agent does something unexpected, and use the session name to separate one profile's activity from another's.

## Frequently asked questions

### Do AI agents need their own cloud identity?

Yes, in practice. A distinct role per credential profile lets you grant the task its own permissions and find its activity in the cloud audit log. If the agent runs with a human's credentials, every action looks like that human's, and the agent inherits everything the human can do.

### How short should an agent's credentials be?

Short enough to expire soon after the task ends, and no shorter than the task needs. With AWS the floor for an OIDC-assumed role is 15 minutes. A single task that runs longer can open the environment again before the session ends, since each open mints new credentials.

### What about secrets that cannot be federated, like third-party API keys?

Keep them in an ESC environment as encrypted values, grant the agent a separate environment that holds only the keys that task needs, and rotate them with [ESC rotators](/docs/esc/concepts/rotators/) for the services that have one. Where the service supports OIDC, use `fn::open::oidc` and remove the stored key altogether.

### Can I keep using Vault?

Yes. ESC can log in to Vault with OIDC and read from it, which keeps your Vault policies and removes the stored Vault token from the launcher. Use whichever source of truth you already trust and let ESC deliver the result to the agent.

### Does this work for coding agents running in CI?

Yes. The CI job or the agent's launcher opens the environment with `pulumi env run`, and the agent process receives the temporary variables. The same trust-policy pattern applies to any OIDC-capable cloud, including Azure and Google Cloud, with the matching `azure-login` and `gcp-login` providers.

## Get started

Start with the [Pulumi ESC getting started guide](/docs/esc/get-started/) and the [AWS OIDC setup](/docs/esc/guides/configuring-oidc/aws/), then swap your agent's stored key for `pulumi env run`. If you do not have an account yet, [sign up for Pulumi Cloud](https://app.pulumi.com/signup) and create your first environment.
