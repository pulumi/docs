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

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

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

{{% /choosable %}}
{{% choosable language python %}}

```python {hl_lines=[6]}
https = aws.lb.Listener("https",
    load_balancer_arn=load_balancer.arn,
    port=443,
    protocol="HTTPS",
    certificate_arn=certificate.arn,
    ssl_policy="ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09",
    default_actions=[{
        "type": "forward",
        "target_group_arn": target_group.arn,
    }])
```

{{% /choosable %}}
{{% choosable language go %}}

```go {hl_lines=[6]}
_, err = lb.NewListener(ctx, "https", &lb.ListenerArgs{
	LoadBalancerArn: loadBalancer.Arn,
	Port:            pulumi.Int(443),
	Protocol:        pulumi.String("HTTPS"),
	CertificateArn:  certificate.Arn,
	SslPolicy:       pulumi.String("ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09"),
	DefaultActions: lb.ListenerDefaultActionArray{
		&lb.ListenerDefaultActionArgs{
			Type:           pulumi.String("forward"),
			TargetGroupArn: targetGroup.Arn,
		},
	},
})
if err != nil {
	return err
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp {hl_lines=[7]}
var https = new Aws.LB.Listener("https", new()
{
    LoadBalancerArn = loadBalancer.Arn,
    Port = 443,
    Protocol = "HTTPS",
    CertificateArn = certificate.Arn,
    SslPolicy = "ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09",
    DefaultActions = new[]
    {
        new Aws.LB.Inputs.ListenerDefaultActionArgs
        {
            Type = "forward",
            TargetGroupArn = targetGroup.Arn,
        },
    },
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java {hl_lines=[6]}
var https = new Listener("https", ListenerArgs.builder()
    .loadBalancerArn(loadBalancer.arn())
    .port(443)
    .protocol("HTTPS")
    .certificateArn(certificate.arn())
    .sslPolicy("ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09")
    .defaultActions(ListenerDefaultActionArgs.builder()
        .type("forward")
        .targetGroupArn(targetGroup.arn())
        .build())
    .build());
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml {hl_lines=[9]}
resources:
  https:
    type: aws:lb:Listener
    properties:
      loadBalancerArn: ${loadBalancer.arn}
      port: 443
      protocol: HTTPS
      certificateArn: ${certificate.arn}
      sslPolicy: ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09
      defaultActions:
        - type: forward
          targetGroupArn: ${targetGroup.arn}
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl {hl_lines=[6]}
resource "aws_lb_listener" "https" {
  load_balancer_arn = aws_lb.web.arn
  port              = 443
  protocol          = "HTTPS"
  certificate_arn   = aws_acm_certificate.web.arn
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-Res-PQ-2025-09"

  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.web.arn
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

The same property works for Network Load Balancers, with `protocol: "TLS"`.

Set it explicitly, whichever tool you use. AWS [applies an older default policy](https://docs.aws.amazon.com/elasticloadbalancing/latest/application/describe-ssl-policies.html) to listeners created outside its console, and that policy doesn't support post-quantum key exchange.

Clients that don't support post-quantum key exchange still connect, using a classical key exchange over TLS 1.3 or TLS 1.2. The older default also accepts TLS 1.0 and 1.1, so check for clients that old before you switch.

If you're working toward the NSA's [CNSA 2.0](https://media.defense.gov/2022/Sep/07/2003071836/-1/-1/0/CSI_CNSA_2.0__FAQ_v2.2.PDF) requirements, use one of the AWS policies with `CNSA2` in its name instead.

## Turn it on for API Gateway

Regional and private REST APIs need two properties:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

```typescript {hl_lines=["3-4"]}
const api = new aws.apigateway.RestApi("api", {
    endpointConfiguration: { types: "REGIONAL" },
    securityPolicy: "SecurityPolicy_TLS13_1_2_PFS_PQ_2025_09",
    endpointAccessMode: "BASIC",
});
```

{{% /choosable %}}
{{% choosable language python %}}

```python {hl_lines=["5-6"]}
api = aws.apigateway.RestApi("api",
    endpoint_configuration={
        "types": "REGIONAL",
    },
    security_policy="SecurityPolicy_TLS13_1_2_PFS_PQ_2025_09",
    endpoint_access_mode="BASIC")
```

{{% /choosable %}}
{{% choosable language go %}}

```go {hl_lines=["5-6"]}
_, err = apigateway.NewRestApi(ctx, "api", &apigateway.RestApiArgs{
	EndpointConfiguration: &apigateway.RestApiEndpointConfigurationArgs{
		Types: pulumi.String("REGIONAL"),
	},
	SecurityPolicy:     pulumi.String("SecurityPolicy_TLS13_1_2_PFS_PQ_2025_09"),
	EndpointAccessMode: pulumi.String("BASIC"),
})
if err != nil {
	return err
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp {hl_lines=["7-8"]}
var api = new Aws.ApiGateway.RestApi("api", new()
{
    EndpointConfiguration = new Aws.ApiGateway.Inputs.RestApiEndpointConfigurationArgs
    {
        Types = "REGIONAL",
    },
    SecurityPolicy = "SecurityPolicy_TLS13_1_2_PFS_PQ_2025_09",
    EndpointAccessMode = "BASIC",
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java {hl_lines=["5-6"]}
var api = new RestApi("api", RestApiArgs.builder()
    .endpointConfiguration(RestApiEndpointConfigurationArgs.builder()
        .types("REGIONAL")
        .build())
    .securityPolicy("SecurityPolicy_TLS13_1_2_PFS_PQ_2025_09")
    .endpointAccessMode("BASIC")
    .build());
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml {hl_lines=["7-8"]}
resources:
  api:
    type: aws:apigateway:RestApi
    properties:
      endpointConfiguration:
        types: REGIONAL
      securityPolicy: SecurityPolicy_TLS13_1_2_PFS_PQ_2025_09
      endpointAccessMode: BASIC
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl {hl_lines=["3-4"]}
resource "aws_api_gateway_rest_api" "api" {
  name                 = "api"
  security_policy      = "SecurityPolicy_TLS13_1_2_PFS_PQ_2025_09"
  endpoint_access_mode = "BASIC"

  endpoint_configuration {
    types = ["REGIONAL"]
  }
}
```

{{% /choosable %}}

{{< /chooser >}}

AWS recommends moving `endpointAccessMode` to `STRICT` [after you validate your traffic](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-security-policies.html).

## Check your Google Cloud load balancers

Google Cloud load balancers have had post-quantum key exchange [on by default since October 2026](https://docs.cloud.google.com/load-balancing/docs/post-quantum-tls). If you attach an SSL policy, check that `postQuantumKeyExchange` isn't set to `DEFERRED`, which turns it off. Setting it to `ENABLED` makes the choice visible in your code:

{{< chooser language "typescript,python,go,csharp,java,yaml,hcl" >}}

{{% choosable language typescript %}}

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

{{% /choosable %}}
{{% choosable language python %}}

```python {hl_lines=[3]}
modern = gcp.compute.SSLPolicy("modern",
    profile="MODERN",
    post_quantum_key_exchange="ENABLED")
https = gcp.compute.TargetHttpsProxy("https",
    url_map=url_map.id,
    ssl_certificates=[certificate.id],
    ssl_policy=modern.id)
```

{{% /choosable %}}
{{% choosable language go %}}

```go {hl_lines=[3]}
modern, err := compute.NewSSLPolicy(ctx, "modern", &compute.SSLPolicyArgs{
	Profile:                pulumi.String("MODERN"),
	PostQuantumKeyExchange: pulumi.String("ENABLED"),
})
if err != nil {
	return err
}
_, err = compute.NewTargetHttpsProxy(ctx, "https", &compute.TargetHttpsProxyArgs{
	UrlMap: urlMap.ID(),
	SslCertificates: pulumi.StringArray{
		certificate.ID(),
	},
	SslPolicy: modern.ID(),
})
if err != nil {
	return err
}
```

{{% /choosable %}}
{{% choosable language csharp %}}

```csharp {hl_lines=[4]}
var modern = new Gcp.Compute.SSLPolicy("modern", new()
{
    Profile = "MODERN",
    PostQuantumKeyExchange = "ENABLED",
});

var https = new Gcp.Compute.TargetHttpsProxy("https", new()
{
    UrlMap = urlMap.Id,
    SslCertificates = new[]
    {
        certificate.Id,
    },
    SslPolicy = modern.Id,
});
```

{{% /choosable %}}
{{% choosable language java %}}

```java {hl_lines=[3]}
var modern = new SSLPolicy("modern", SSLPolicyArgs.builder()
    .profile("MODERN")
    .postQuantumKeyExchange("ENABLED")
    .build());

var https = new TargetHttpsProxy("https", TargetHttpsProxyArgs.builder()
    .urlMap(urlMap.id())
    .sslCertificates(certificate.id().applyValue(List::of))
    .sslPolicy(modern.id())
    .build());
```

{{% /choosable %}}
{{% choosable language yaml %}}

```yaml {hl_lines=[6]}
resources:
  modern:
    type: gcp:compute:SSLPolicy
    properties:
      profile: MODERN
      postQuantumKeyExchange: ENABLED
  https:
    type: gcp:compute:TargetHttpsProxy
    properties:
      urlMap: ${urlMap.id}
      sslCertificates:
        - ${certificate.id}
      sslPolicy: ${modern.id}
```

{{% /choosable %}}
{{% choosable language hcl %}}

```hcl {hl_lines=[4]}
resource "google_compute_ssl_policy" "modern" {
  name                      = "modern"
  profile                   = "MODERN"
  post_quantum_key_exchange = "ENABLED"
}

resource "google_compute_target_https_proxy" "https" {
  name             = "https"
  url_map          = google_compute_url_map.web.id
  ssl_certificates = [google_compute_managed_ssl_certificate.web.id]
  ssl_policy       = google_compute_ssl_policy.modern.id
}
```

{{% /choosable %}}

{{< /chooser >}}

This property needs version 9.26.0 or later of the Pulumi Google Cloud provider.

## Azure

There's nothing to turn on for Azure today:

- **Azure Front Door** [includes it in the default policy](https://learn.microsoft.com/en-us/azure/frontdoor/tls-key-exchange-policy) for new and existing profiles.
- **Azure Application Gateway** doesn't list post-quantum key exchange in its [TLS policy documentation](https://learn.microsoft.com/en-us/azure/application-gateway/application-gateway-ssl-policy-overview) as of December 2026.

## Confirm the change

After you run `pulumi up`, [check your endpoint](#check-your-endpoint) again. The negotiated group should now have `MLKEM` in its name.
