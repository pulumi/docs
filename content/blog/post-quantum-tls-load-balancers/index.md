---
title: "Turn on post-quantum key exchange for your load balancers"
date: 2099-01-01 # TODO: set the publish date before merging
draft: false
meta_desc: "See where AWS, Google Cloud, and Azure stand on post-quantum TLS key exchange, and turn it on with Pulumi."
feature_image:
authors:
    - alberto-pose
tags:
    - aws
    - security
category: tutorials
schema_type: auto
social:
    twitter:
    linkedin:
    bluesky:
---

On December 2, the NSA [told owners of national security systems](https://www.nsa.gov/Press-Room/Press-Releases-Statements/Press-Release-View/Article/4662430/nsa-advises-immediate-transition-to-post-quantum-cryptography-to-protect-nation/) to speed up their move to post-quantum cryptography. The reason applies to everyone: someone can record your encrypted traffic today and decrypt it once quantum computers are powerful enough.

For most cloud load balancers, the fix is one property in your Pulumi program, or it's already on. Check your endpoint first, then follow the section for your platform.

This post covers key exchange, which is what protects recorded traffic. Moving certificates to post-quantum signatures is a separate step.

<!--more-->

## Check your endpoint

With OpenSSL 3.5 or later, connect to your load balancer:

```bash
openssl s_client -connect example.com:443 -servername example.com -brief </dev/null
```

If the negotiated group has `MLKEM` in its name, the connection is post-quantum:

```output
Negotiated TLS1.3 group: X25519MLKEM768
```

Depending on your platform and client, you might see `SecP256r1MLKEM768` or `SecP384r1MLKEM1024` instead. Those are post-quantum too.

If you don't see `MLKEM`, what to do next depends on what terminates TLS:

- **AWS load balancer:** [set `sslPolicy`](#turn-it-on-for-aws-load-balancers).
- **AWS API Gateway:** [set two properties](#turn-it-on-for-api-gateway).
- **Google Cloud load balancer:** [check your SSL policy](#check-your-google-cloud-load-balancers).
- **Azure Front Door or Application Gateway:** [see where Azure stands](#azure).

## Turn it on for AWS load balancers

Set `sslPolicy` on the listener to one of the post-quantum policies. AWS recommends this one:

```typescript {hl_lines=[6]}
const listener = new aws.lb.Listener("https", {
    loadBalancerArn: loadBalancer.arn,
    port: 443,
    protocol: "HTTPS",
    certificateArn: certificate.arn,
    sslPolicy: "ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09",
    defaultActions: [{ type: "forward", targetGroupArn: targetGroup.arn }],
});
```

The same property works for Network Load Balancers, with `protocol: "TLS"`.

Set it explicitly, whichever tool you use. AWS [applies an older default policy](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/describe-ssl-policies.html) to listeners created outside its console, and that policy doesn't support post-quantum key exchange.

Clients that don't support post-quantum key exchange still connect, using a classical key exchange over TLS 1.3 or TLS 1.2. The older default also accepts TLS 1.0 and 1.1, so check for clients that old before you switch.

If you're working toward the NSA's [CNSA 2.0](https://media.defense.gov/2022/Sep/07/2003071836/-1/-1/0/CSI_CNSA_2.0__FAQ_v2.2.PDF) requirements, use one of the AWS policies with `CNSA2` in its name instead.

## Turn it on for API Gateway

Regional and private REST APIs need two properties:

```typescript {hl_lines=["3-4"]}
const api = new aws.apigateway.RestApi("api", {
    endpointConfiguration: { types: "REGIONAL" },
    securityPolicy: "SecurityPolicy_TLS13_1_2_PFS_PQ_2025_09",
    endpointAccessMode: "BASIC",
});
```

AWS recommends moving `endpointAccessMode` to `STRICT` [after you validate your traffic](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-security-policies.html).

## Check your Google Cloud load balancers

Google Cloud load balancers have had post-quantum key exchange [on by default since October 2026](https://docs.cloud.google.com/load-balancing/docs/post-quantum-tls). If you attach an SSL policy, check that `postQuantumKeyExchange` isn't set to `DEFERRED`, which turns it off. Setting it to `ENABLED` makes the choice visible in your code:

```typescript {hl_lines=[3]}
const sslPolicy = new gcp.compute.SSLPolicy("modern", {
    profile: "MODERN",
    postQuantumKeyExchange: "ENABLED",
});

const proxy = new gcp.compute.TargetHttpsProxy("https", {
    urlMap: urlMap.id,
    sslCertificates: [certificate.id],
    sslPolicy: sslPolicy.id,
});
```

This property needs version 9.26.0 or later of the Google Cloud provider.

## Azure

There's nothing to turn on for Azure today:

- **Azure Front Door** [includes it in the default policy](https://learn.microsoft.com/en-us/azure/frontdoor/tls-key-exchange-policy) for new and existing profiles.
- **Azure Application Gateway** doesn't list post-quantum key exchange in its [TLS policy documentation](https://learn.microsoft.com/en-us/azure/application-gateway/application-gateway-ssl-policy-overview) as of December 2026.

## Confirm the change

After you run `pulumi up`, [check your endpoint](#check-your-endpoint) again. The negotiated group should now have `MLKEM` in its name.
