// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Run from the infrastructure directory with `yarn test-gauge-export`.

import * as assert from "assert";
import { test } from "node:test";

import { CLOUDFRONT_FIELDS, toGaugeRecord } from "./records";

function cloudfrontRecord(overrides: Record<string, string> = {}): Record<string, string> {
    return {
        "date": "2026-11-30",
        "time": "18:30:00",
        "x-host-header": "www.pulumi.com",
        "cs-uri-stem": "/docs/iac/concepts/stacks/",
        "sc-status": "200",
        "sc-bytes": "1420",
        "cs(User-Agent)": "Mozilla/5.0%20(compatible;%20GPTBot/1.0;%20+https://openai.com/gptbot)",
        "c-country": "US",
        ...overrides,
    };
}

test("the fixture carries exactly the fields the delivery selects", () => {
    assert.deepStrictEqual(Object.keys(cloudfrontRecord()).sort(), [...CLOUDFRONT_FIELDS].sort());
});

test("maps a CloudFront record onto the Gauge schema", () => {
    assert.deepStrictEqual(toGaugeRecord(cloudfrontRecord()), {
        timestamp: "2026-11-30T18:30:00Z",
        user_agent: "Mozilla/5.0 (compatible; GPTBot/1.0; +https://openai.com/gptbot)",
        host: "www.pulumi.com",
        path: "/docs/iac/concepts/stacks/",
        status: 200,
        bytes: 1420,
        country: "US",
    });
});

test("drops a request that has no user agent", () => {
    assert.strictEqual(toGaugeRecord(cloudfrontRecord({ "cs(User-Agent)": "-" })), undefined);
    assert.strictEqual(toGaugeRecord(cloudfrontRecord({ "cs(User-Agent)": "" })), undefined);
});

test("keeps a user agent that is not valid percent-encoding", () => {
    const record = toGaugeRecord(cloudfrontRecord({ "cs(User-Agent)": "bot%FF/1.0" }));
    assert.strictEqual(record?.user_agent, "bot%FF/1.0");
});

test("omits optional values that CloudFront left empty", () => {
    const record = toGaugeRecord(cloudfrontRecord({ "sc-status": "-", "sc-bytes": "-", "c-country": "-" }));
    assert.ok(record);
    assert.ok(!("status" in record));
    assert.ok(!("bytes" in record));
    assert.ok(!("country" in record));
});

test("keeps status 000, which CloudFront logs when the viewer closed the connection", () => {
    assert.strictEqual(toGaugeRecord(cloudfrontRecord({ "sc-status": "000" }))?.status, 0);
});

test("truncates values to the Gauge length limits", () => {
    const record = toGaugeRecord(cloudfrontRecord({
        "cs(User-Agent)": "a".repeat(2000),
        "cs-uri-stem": "/" + "p".repeat(3000),
    }));
    assert.strictEqual(record?.user_agent.length, 1024);
    assert.strictEqual(record?.path.length, 2048);
});

test("throws when the delivery did not select a mapped field", () => {
    const fields = cloudfrontRecord();
    delete fields["x-host-header"];
    assert.throws(() => toGaugeRecord(fields), /x-host-header/);
});
