// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Lambda handler that forwards CloudFront access logs to Gauge's manual AI
// Traffic endpoint. A CloudWatch Logs subscription filter invokes it with
// batches of CloudFront JSON log records (see gaugeExport.ts).
//
// A failed POST throws, so the invocation fails and shows in the function's
// error metric. The batch is not stored anywhere else by this function: the
// Parquet copy in the website logs bucket stays the system of record.

import * as zlib from "zlib";
import type { GaugeRecord } from "./records";
import { toGaugeRecord } from "./records";

// The subscription-filter invocation payload: base64 of a gzipped JSON document.
export interface LogsEvent {
    awslogs: {
        data: string;
    };
}

interface LogsPayload {
    messageType: string;
    logEvents: { message: string }[];
}

// The part of Gauge's response that this function reads.
interface GaugeResult {
    inserted: number;
    skipped: number;
    errors: unknown[];
}

export function decodeLogsEvent(event: LogsEvent): GaugeRecord[] {
    const json = zlib.gunzipSync(Buffer.from(event.awslogs.data, "base64")).toString("utf8");
    const payload: LogsPayload = JSON.parse(json);

    // CloudWatch Logs sends CONTROL_MESSAGE to test that the destination is reachable.
    if (payload.messageType !== "DATA_MESSAGE") {
        return [];
    }

    const records: GaugeRecord[] = [];
    for (const logEvent of payload.logEvents) {
        const record = toGaugeRecord(JSON.parse(logEvent.message));
        if (record) {
            records.push(record);
        }
    }
    return records;
}

function requireEnv(name: string): string {
    const value = process.env[name];
    if (!value) {
        throw new Error(`${name} is not set`);
    }
    return value;
}

export async function gaugeExportHandler(event: LogsEvent): Promise<void> {
    const endpointUrl = requireEnv("GAUGE_ENDPOINT_URL");
    const bearerSecret = requireEnv("GAUGE_BEARER_SECRET");

    const records = decodeLogsEvent(event);
    if (records.length === 0) {
        return;
    }

    const response = await fetch(endpointUrl, {
        method: "POST",
        headers: {
            "Authorization": `Bearer ${bearerSecret}`,
            "Content-Type": "application/x-ndjson",
        },
        body: records.map(record => JSON.stringify(record)).join("\n"),
    });

    if (!response.ok) {
        const detail = (await response.text()).slice(0, 500);
        throw new Error(`Gauge rejected ${records.length} records: HTTP ${response.status} ${detail}`);
    }

    // Gauge answers 200 even when it rejects single rows, so those are logged.
    // With ?dry_run=1 on the endpoint URL the counts are the same but nothing is stored.
    const result = (await response.json()) as GaugeResult;
    if (result.skipped > 0 || result.errors.length > 0) {
        console.warn(JSON.stringify({
            type: "gauge_rows_rejected",
            sent: records.length,
            inserted: result.inserted,
            skipped: result.skipped,
            errors: result.errors.slice(0, 5),
        }));
    }
}
