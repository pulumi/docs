---
title: "Test a metered API worker's secrets with Pulumi"
date: 2026-12-08T00:00:00+08:00
draft: false
feature_image: feature.png
authors:
  - bo-zhang
category: tutorials
tags:
  - testing
  - aws
  - python
meta_desc: "Use Pulumi's Python mocks to check SecureString configuration and stack-specific names for a worker without deploying to AWS."
---

A background worker that calls a metered API needs a token. If its infrastructure accepts the token as ordinary configuration, a later refactor can make it easier to expose the value in state or export it as an output. A separate mistake is reusing the same Parameter Store path in staging and production.

<!--more-->

Here is a small Pulumi Python program that keeps those choices together and tests them with the SDK's built-in mocks. I maintain EasyDown, a media API used as an example of a metered upstream service. The [EasyDown API documentation](https://easydown.org/docs/en/api) describes the API the worker would call. The tests use a synthetic value and make no requests to AWS or the media API.

## Define the parameter and export its name

The Pulumi program needs the `pulumi` and `pulumi-aws` packages. The example was run with Python 3.13, Pulumi 3.279.0, and Pulumi AWS 7.56.0.

Save this as `media_config.py`. For an actual stack, call `provision_media_token()` from the program entry point. Set `media-worker:apiToken` as secret stack configuration. The worker's runtime identity should read the parameter under its own permissions.

```python
import pulumi
import pulumi_aws as aws


def provision_media_token():
    config = pulumi.Config("media-worker")
    token = config.require_secret("apiToken")
    stage = pulumi.get_stack()
    parameter = aws.ssm.Parameter(
        "media-api-token",
        name=f"/media-worker/{stage}/api-token",
        type="SecureString",
        value=token,
        tags={"Service": "media-worker", "Stage": stage},
        opts=pulumi.ResourceOptions(additional_secret_outputs=["value"]),
    )
    pulumi.export("mediaTokenParameterName", parameter.name)
    return parameter, token
```

`require_secret` marks the Pulumi input as secret, and the additional secret output tells Pulumi to preserve that marking for the parameter's returned value. `SecureString` selects encrypted storage in Parameter Store. The stack exports the parameter's name so a deployment can tell the worker where to read it. Each stack gets a separate path. If several Pulumi projects share one AWS account and region, reserve a distinct prefix for each project too.

## Run the test with the mock runtime

Save this as `test_media_config.py` beside the first file. `set_mocks` runs before constructing the resource. It intercepts registration in-process and returns the registered properties, making them available to the test through Pulumi outputs.

```python
import unittest

import pulumi
from pulumi.runtime import Mocks, set_all_config, set_mocks

from media_config import provision_media_token


class LocalMocks(Mocks):
    def new_resource(self, args):
        if args.typ != "aws:ssm/parameter:Parameter":
            raise AssertionError(f"Unexpected registration: {args.typ}")
        return f"{args.name}-local", args.inputs

    def call(self, args):
        raise AssertionError(f"Unexpected provider call: {args.token}")


set_mocks(LocalMocks(), project="media-worker", stack="test")
set_all_config({"media-worker:apiToken": "synthetic-token"}, ["media-worker:apiToken"])
parameter, token = provision_media_token()


class MediaParameterTest(unittest.TestCase):
    @pulumi.runtime.test
    async def test_parameter_configuration(self):
        checks = pulumi.Output.all(parameter.name, parameter.type, parameter.tags)
        name, storage_type, tags = await checks.future()
        self.assertEqual(name, "/media-worker/test/api-token")
        self.assertEqual(storage_type, "SecureString")
        self.assertEqual(tags, {"Service": "media-worker", "Stage": "test"})

    @pulumi.runtime.test
    async def test_secret_flags(self):
        self.assertTrue(await token.is_secret())
        self.assertTrue(await parameter.value.is_secret())
        self.assertFalse(await parameter.name.is_secret())
```

Run the test with `python -m unittest -v test_media_config`. Both tests should pass without AWS credentials or provider plugins. The first checks the parameter path, storage type, and tags. The second checks the secret flag without asserting or printing the secret value. If someone changes the parameter to `String` or drops the stack from the path, the configuration test fails.

## Decide what still needs a deployment test

The mock verifies what the program asks Pulumi to configure. It cannot establish that the worker's AWS role can read and decrypt the value, or that the chosen KMS key policy permits that operation. Test those separately in a disposable AWS environment before enabling the worker. Run a read with the intended runtime role and check for success without logging the returned value. When validating the infrastructure, leave the worker's job trigger disabled so that the test cannot spend upstream API credits.
