// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Maps CloudFront standard-log (v2) JSON records onto the request-log schema of
// Gauge's manual AI Traffic endpoint:
// https://docs.withgauge.com/help/ai-traffic-setup

// The CloudFront fields the mapping reads. gaugeExport.ts selects exactly these
// on the log delivery, so the two cannot drift. Two things are left out on
// purpose: cs-uri-query, because query strings on this site carry email
// addresses and tokens, and c-ip, because Gauge classifies by user agent.
export const CLOUDFRONT_FIELDS = [
    "date",
    "time",
    "x-host-header",
    "cs-uri-stem",
    "sc-status",
    "sc-bytes",
    "cs(User-Agent)",
    "c-country",
];

// Length limits from Gauge's schema. A longer value fails validation there.
const MAX_USER_AGENT_LENGTH = 1024;
const MAX_HOST_LENGTH = 253;
const MAX_PATH_LENGTH = 2048;

// CloudFront writes a hyphen for a field that has no value.
const EMPTY = "-";

export interface GaugeRecord {
    timestamp: string;
    user_agent: string;
    host: string;
    path: string;
    status?: number;
    bytes?: number;
    country?: string;
}

function requireField(fields: Record<string, string>, name: string): string {
    const value = fields[name];
    if (typeof value !== "string") {
        // The delivery did not select this field: a config bug, not bad traffic.
        throw new Error(`CloudFront log record has no "${name}" field`);
    }
    return value;
}

// CloudFront percent-encodes the user agent. A client can send bytes that are
// not valid UTF-8, which decodeURIComponent rejects. That value is kept as
// logged, because one bad request must not fail the whole batch.
function decodeUserAgent(value: string): string {
    try {
        return decodeURIComponent(value);
    } catch (err) {
        if (err instanceof URIError) {
            return value;
        }
        throw err;
    }
}

function toInteger(value: string, max: number): number | undefined {
    if (!/^\d+$/.test(value)) {
        return undefined;
    }
    const n = Number(value);
    return n <= max ? n : undefined;
}

// Returns undefined for a request with no user agent, which Gauge cannot classify.
export function toGaugeRecord(fields: Record<string, string>): GaugeRecord | undefined {
    const rawUserAgent = requireField(fields, "cs(User-Agent)");
    if (rawUserAgent === "" || rawUserAgent === EMPTY) {
        return undefined;
    }

    const record: GaugeRecord = {
        // CloudFront logs date and time in UTC.
        timestamp: `${requireField(fields, "date")}T${requireField(fields, "time")}Z`,
        user_agent: decodeUserAgent(rawUserAgent).slice(0, MAX_USER_AGENT_LENGTH),
        host: requireField(fields, "x-host-header").slice(0, MAX_HOST_LENGTH),
        path: requireField(fields, "cs-uri-stem").slice(0, MAX_PATH_LENGTH),
    };

    const status = toInteger(requireField(fields, "sc-status"), 599);
    if (status !== undefined) {
        record.status = status;
    }

    const bytes = toInteger(requireField(fields, "sc-bytes"), Number.MAX_SAFE_INTEGER);
    if (bytes !== undefined) {
        record.bytes = bytes;
    }

    const country = requireField(fields, "c-country");
    if (/^[A-Za-z]{2}$/.test(country)) {
        record.country = country;
    }

    return record;
}
