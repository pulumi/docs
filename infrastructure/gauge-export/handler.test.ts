// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Run from the infrastructure directory with `yarn test-gauge-export`.

import * as assert from "assert";
import { afterEach, beforeEach, test } from "node:test";
import * as zlib from "zlib";

import { decodeLogsEvent, gaugeExportHandler, LogsEvent } from "./handler";

const GPTBOT = {
    "date": "2026-11-30",
    "time": "18:30:00",
    "x-host-header": "www.pulumi.com",
    "cs-uri-stem": "/docs/",
    "sc-status": "200",
    "sc-bytes": "1420",
    "cs(User-Agent)": "GPTBot/1.0",
    "c-country": "US",
};

function logsEvent(messages: object[], messageType = "DATA_MESSAGE"): LogsEvent {
    const payload = {
        messageType,
        logEvents: messages.map((message, id) => ({ id: String(id), timestamp: 0, message: JSON.stringify(message) })),
    };
    return { awslogs: { data: zlib.gzipSync(JSON.stringify(payload)).toString("base64") } };
}

interface SentRequest {
    url: string;
    init: RequestInit;
}

function gaugeResponse(result: object): Response {
    return new Response(JSON.stringify(result), { status: 200 });
}

const realFetch = globalThis.fetch;
let sent: SentRequest[];
let nextResponse: Response;

beforeEach(() => {
    sent = [];
    nextResponse = gaugeResponse({ inserted: 1, skipped: 0, errors: [] });
    globalThis.fetch = (async (url: string, init: RequestInit) => {
        sent.push({ url, init });
        return nextResponse;
    }) as typeof fetch;
    process.env.GAUGE_ENDPOINT_URL = "https://gauge.example/ingest";
    process.env.GAUGE_BEARER_SECRET = "test-secret";
});

afterEach(() => {
    globalThis.fetch = realFetch;
    delete process.env.GAUGE_ENDPOINT_URL;
    delete process.env.GAUGE_BEARER_SECRET;
});

test("decodes a subscription batch and skips records with no user agent", () => {
    const records = decodeLogsEvent(logsEvent([GPTBOT, { ...GPTBOT, "cs(User-Agent)": "-" }]));
    assert.strictEqual(records.length, 1);
    assert.strictEqual(records[0].user_agent, "GPTBot/1.0");
});

test("ignores a control message", () => {
    assert.deepStrictEqual(decodeLogsEvent(logsEvent([], "CONTROL_MESSAGE")), []);
});

test("posts the batch to Gauge as NDJSON with the bearer secret", async () => {
    await gaugeExportHandler(logsEvent([GPTBOT, { ...GPTBOT, "cs-uri-stem": "/blog/" }]));

    assert.strictEqual(sent.length, 1);
    assert.strictEqual(sent[0].url, "https://gauge.example/ingest");
    assert.strictEqual(sent[0].init.method, "POST");
    assert.deepStrictEqual(sent[0].init.headers, {
        "Authorization": "Bearer test-secret",
        "Content-Type": "application/x-ndjson",
    });

    const lines = String(sent[0].init.body).split("\n").map(line => JSON.parse(line));
    assert.deepStrictEqual(lines.map(line => line.path), ["/docs/", "/blog/"]);
});

test("sends nothing when the batch has no usable records", async () => {
    await gaugeExportHandler(logsEvent([{ ...GPTBOT, "cs(User-Agent)": "-" }]));
    assert.strictEqual(sent.length, 0);
});

test("fails the invocation when Gauge rejects the batch", async () => {
    nextResponse = new Response("bad secret", { status: 401 });
    await assert.rejects(gaugeExportHandler(logsEvent([GPTBOT])), /HTTP 401 bad secret/);
});

test("logs the rows that Gauge rejected", async (t) => {
    const warn = t.mock.method(console, "warn", () => undefined);
    nextResponse = gaugeResponse({ inserted: 0, skipped: 1, errors: [{ row: 0, error: "bad timestamp" }] });

    await gaugeExportHandler(logsEvent([GPTBOT]));

    assert.strictEqual(warn.mock.callCount(), 1);
    assert.deepStrictEqual(JSON.parse(String(warn.mock.calls[0].arguments[0])), {
        type: "gauge_rows_rejected",
        sent: 1,
        inserted: 0,
        skipped: 1,
        errors: [{ row: 0, error: "bad timestamp" }],
    });
});

test("logs nothing when Gauge accepts every row", async (t) => {
    const warn = t.mock.method(console, "warn", () => undefined);
    await gaugeExportHandler(logsEvent([GPTBOT]));
    assert.strictEqual(warn.mock.callCount(), 0);
});

test("fails the invocation when the endpoint config is missing", async () => {
    delete process.env.GAUGE_BEARER_SECRET;
    await assert.rejects(gaugeExportHandler(logsEvent([GPTBOT])), /GAUGE_BEARER_SECRET is not set/);
});
