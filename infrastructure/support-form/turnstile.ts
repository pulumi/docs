// Copyright 2016-2026, Pulumi Corporation.  All rights reserved.

// Checks the Cloudflare Turnstile token that the support form sends.
// https://developers.cloudflare.com/turnstile/get-started/server-side-validation/

const SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify";
const TURNSTILE_TIMEOUT_MS = 2000;

// Cloudflare's documented maximum.
const MAX_TOKEN_LENGTH = 2048;

// Error codes that are about the visitor's token. Any other code means that we
// could not get an answer, for example because our secret key is wrong.
const TOKEN_ERRORS = ["missing-input-response", "invalid-input-response", "timeout-or-duplicate"];

export type TurnstileResult =
    | { status: "passed" }
    | { status: "rejected"; reason: string }
    | { status: "unavailable"; reason: string };

export async function verifyTurnstile(token: string | undefined, ip: string | undefined): Promise<TurnstileResult> {
    if (!token) {
        return { status: "rejected", reason: "missing-input-response" };
    }
    if (token.length > MAX_TOKEN_LENGTH) {
        return { status: "rejected", reason: "invalid-input-response" };
    }

    try {
        const res = await fetch(SITEVERIFY_URL, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ secret: process.env.TURNSTILE_SECRET_KEY, response: token, remoteip: ip }),
            signal: AbortSignal.timeout(TURNSTILE_TIMEOUT_MS),
        });
        const result = (await res.json()) as { success: boolean; "error-codes"?: string[] };
        if (result.success === true) {
            return { status: "passed" };
        }
        const codes = result["error-codes"] || [];
        const reason = codes.join(",") || `status ${res.status}`;
        const tokenIsBad = codes.length > 0 && codes.every(code => TOKEN_ERRORS.includes(code));
        return { status: tokenIsBad ? "rejected" : "unavailable", reason };
    } catch (err) {
        return { status: "unavailable", reason: err instanceof Error ? err.message : String(err) };
    }
}
