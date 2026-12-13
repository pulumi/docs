// Unit tests for dropStaleRuns in scripts/await-in-progress.js.
//
// The turnstile's only early exit is `recent.length === 0`, so a run that never
// completes blocks it forever: it stays lower-id than every new run, the loop
// always runs out the 45-minute cap, and the script then proceeds unserialized.
// Three such runs accumulated here by 2026-09 and GitHub refuses to cancel or
// delete two of them, so filtering by age is the only remedy. These tests pin
// both halves: a wedged run is dropped, and a live one never is.

const { test } = require("node:test");
const assert = require("node:assert/strict");

const { dropStaleRuns, ghostCandidates, countJobs, maxRunAgeMs, ghostMinAgeMs } = require("./await-in-progress.js");

const NOW = Date.parse("2026-09-21T23:00:00Z");
const ago = ms => new Date(NOW - ms).toISOString();
const HOUR = 60 * 60 * 1000;

// html_url is derived from id rather than fixed, because the warning names the run
// by its URL -- a hardcoded url would let a test assert on an id the message never
// actually contains.
function run(overrides = {}) {
    const id = overrides.id ?? 1;
    return {
        id,
        status: "in_progress",
        html_url: `https://github.com/pulumi/docs/actions/runs/${id}`,
        run_started_at: ago(5 * 60 * 1000),
        ...overrides,
    };
}

// Collects log output so a test can assert the skip is announced, not silent.
function capture() {
    const lines = [];
    return { lines, log: line => lines.push(line) };
}

test("keeps a run that just started", () => {
    const kept = dropStaleRuns([run()], NOW, () => {});
    assert.equal(kept.length, 1);
});

test("keeps a long-running but still-possible run", () => {
    // Just inside the bound. A real deploy this slow would be pathological, but
    // run age is not job runtime -- a run can sit queued for a long time and then
    // execute -- so anything inside the bound must still be waited on.
    const kept = dropStaleRuns([run({ run_started_at: ago(maxRunAgeMs - HOUR) })], NOW, () => {});
    assert.equal(kept.length, 1, "a run inside the bound must still be waited on");
});

// Run age is not job runtime: GitHub's six-hour timeout starts when the job gets
// a runner, so a queued-then-executing run can legitimately be older than six
// hours while genuinely holding the stack. The bound has to clear that case.
test("keeps a run older than the six-hour job timeout but inside the bound", () => {
    const kept = dropStaleRuns([run({ run_started_at: ago(12 * HOUR) })], NOW, () => {});
    assert.equal(kept.length, 1, "12h old is not proof a run is wedged");
});

test("drops a run older than a job can possibly run", () => {
    const kept = dropStaleRuns([run({ run_started_at: ago(maxRunAgeMs + HOUR) })], NOW, () => {});
    assert.equal(kept.length, 0);
});

// The real thing: run 32907599016, queued since 2026-08-25 and uncancellable.
test("drops the real wedged run that caused this", () => {
    const zombie = run({
        id: 32907599016,
        status: "queued",
        run_started_at: "2026-08-25T22:44:44Z",
        html_url: "https://github.com/pulumi/docs/actions/runs/32907599016",
    });
    const live = run({ id: 35659427886 });

    const kept = dropStaleRuns([zombie, live], NOW, () => {});
    assert.deepEqual(kept.map(r => r.id), [35659427886], "the zombie must not survive");
});

// Without a log line a wedged queue is indistinguishable from a busy one, which
// is exactly why this went unnoticed for three days.
test("announces every run it skips, naming it", () => {
    const { lines, log } = capture();
    dropStaleRuns([run({
        id: 32907599016,
        status: "queued",
        run_started_at: "2026-08-25T22:44:44Z",
        html_url: "https://github.com/pulumi/docs/actions/runs/32907599016",
    })], NOW, log);

    assert.equal(lines.length, 1);
    assert.match(lines[0], /32907599016/, "the skipped run must be identified");
    assert.match(lines[0], /queued/, "its status belongs in the message");
    assert.match(lines[0], /\d+h ago/, "its age belongs in the message");
});

test("says nothing when it skips nothing", () => {
    const { lines, log } = capture();
    dropStaleRuns([run(), run({ id: 2 })], NOW, log);
    assert.deepEqual(lines, [], "a healthy queue must stay quiet");
});

// Fail safe: this filter may only remove runs it can prove are too old. An
// unusable timestamp is not proof, and waiting needlessly beats deploying into
// a stack someone else holds.
test("keeps a run whose timestamp is missing or unparseable", () => {
    const kept = dropStaleRuns([
        run({ id: 1, run_started_at: undefined, created_at: undefined }),
        run({ id: 2, run_started_at: "not a date" }),
    ], NOW, () => {});
    assert.equal(kept.length, 2, "an unreadable timestamp must not cause a skip");
});

test("falls back to created_at when run_started_at is absent", () => {
    const kept = dropStaleRuns([run({
        run_started_at: undefined,
        created_at: ago(maxRunAgeMs + HOUR),
    })], NOW, () => {});
    assert.equal(kept.length, 0, "created_at should be used when run_started_at is missing");
});

test("preserves the other runs and their order", () => {
    const runs = [run({ id: 3 }), run({ id: 1, run_started_at: ago(maxRunAgeMs * 30) }), run({ id: 2 })];
    const kept = dropStaleRuns(runs, NOW, () => {});
    assert.deepEqual(kept.map(r => r.id), [3, 2], "filtering must not reorder what it keeps");
});

// GitHub renders at most 10 warning annotations per step. dropStaleRuns is called
// once per poll -- up to ~45 times per deploy -- so without a shared `warned` set
// one wedged run would crowd out the "giving up on the queue" warning that
// actually explains the deploy's behaviour.
test("announces each wedged run once across repeated polls", () => {
    const { lines, log } = capture();
    const warned = new Set();
    const zombie = run({ id: 32907599016, run_started_at: "2026-08-25T22:44:44Z" });

    for (let poll = 0; poll < 45; poll++) {
        dropStaleRuns([zombie], NOW, log, warned);
    }

    assert.equal(lines.length, 1, "45 polls must produce one warning, not 45");
});

test("still drops the run on every poll, not just the first", () => {
    const warned = new Set();
    const zombie = run({ id: 32907599016, run_started_at: "2026-08-25T22:44:44Z" });

    const first = dropStaleRuns([zombie], NOW, () => {}, warned);
    const second = dropStaleRuns([zombie], NOW, () => {}, warned);

    assert.equal(first.length, 0);
    assert.equal(second.length, 0, "suppressing the log must not stop the filtering");
});

test("announces each distinct wedged run once", () => {
    const { lines, log } = capture();
    const warned = new Set();
    const runs = [
        run({ id: 23509983446, run_started_at: "2026-03-24T20:09:46Z" }),
        run({ id: 32907599016, run_started_at: "2026-08-25T22:44:44Z" }),
    ];

    dropStaleRuns(runs, NOW, log, warned);
    dropStaleRuns(runs, NOW, log, warned);

    assert.equal(lines.length, 2, "each run gets its own warning, once");
    assert.match(lines.join("\n"), /23509983446/);
    assert.match(lines.join("\n"), /32907599016/);
});

// Ghosts: runs stuck `queued` with zero jobs. These must be dropped well before the
// 48-hour bound, and nothing that might be a real run may be dropped with them.

function queued(overrides = {}) {
    return run({ status: "queued", run_started_at: ago(ghostMinAgeMs + HOUR), ...overrides });
}

test("drops the real ghost run from 2026-12-01: queued, 0 jobs, past the hour", () => {
    const ghost = queued({ id: 46595888111 });
    const live = run({ id: 46737886157 });
    const kept = dropStaleRuns([ghost, live], NOW, () => {}, new Set(), new Map([[46595888111, 0]]));
    assert.deepEqual(kept.map(r => r.id), [46737886157]);
});

test("keeps a queued run with no jobs that is inside the hour", () => {
    const young = queued({ run_started_at: ago(ghostMinAgeMs - 60 * 1000) });
    const kept = dropStaleRuns([young], NOW, () => {}, new Set(), new Map([[young.id, 0]]));
    assert.equal(kept.length, 1, "a run this young may still be expanding its jobs");
});

test("keeps an old queued run that has jobs", () => {
    // Waiting for a runner looks like this, and that run will hold the stack.
    const waiting = queued();
    const kept = dropStaleRuns([waiting], NOW, () => {}, new Set(), new Map([[waiting.id, 1]]));
    assert.equal(kept.length, 1, "jobs mean the run is real");
});

test("keeps an old queued run whose job count is unknown", () => {
    const unknown = queued();
    const kept = dropStaleRuns([unknown], NOW, () => {}, new Set(), new Map());
    assert.equal(kept.length, 1, "a failed jobs lookup must not cause a skip");
});

test("never treats a non-queued run as a ghost", () => {
    const runs = ["in_progress", "waiting"].map((status, i) => queued({ id: i + 1, status }));
    const counts = new Map(runs.map(r => [r.id, 0]));
    const kept = dropStaleRuns(runs, NOW, () => {}, new Set(), counts);
    assert.equal(kept.length, 2);
});

test("a run exactly at the hour is not yet a ghost candidate", () => {
    assert.deepEqual(ghostCandidates([queued({ run_started_at: ago(ghostMinAgeMs) })], NOW), []);
    assert.equal(ghostCandidates([queued({ run_started_at: ago(ghostMinAgeMs + 1000) })], NOW).length, 1);
});

test("only queued runs past the hour are ghost candidates", () => {
    const runs = [
        queued({ id: 1 }),
        queued({ id: 2, run_started_at: ago(5 * 60 * 1000) }),
        queued({ id: 3, status: "in_progress" }),
        queued({ id: 4, run_started_at: "not a date" }),
    ];
    assert.deepEqual(ghostCandidates(runs, NOW).map(r => r.id), [1]);
});

test("announces a ghost once, naming it and its job count", () => {
    const { lines, log } = capture();
    const warned = new Set();
    const ghost = queued({ id: 46595888111 });
    for (let poll = 0; poll < 3; poll++) {
        dropStaleRuns([ghost], NOW, log, warned, new Map([[ghost.id, 0]]));
    }
    assert.equal(lines.length, 1);
    assert.match(lines[0], /46595888111/);
    assert.match(lines[0], /0 jobs/);
});

function stubOctokit(listJobs) {
    return { rest: { actions: { listJobsForWorkflowRun: listJobs } } };
}

test("countJobs records total_count for each run, asking for one job per page", async () => {
    const calls = [];
    const octokit = stubOctokit(async params => {
        calls.push(params);
        return { data: { total_count: params.run_id === 1 ? 0 : 3 } };
    });
    const counts = await countJobs(octokit, "pulumi", "docs", [queued({ id: 1 }), queued({ id: 2 })]);
    assert.deepEqual([...counts.entries()].sort(), [[1, 0], [2, 3]]);
    assert.ok(calls.every(c => c.per_page === 1 && c.owner === "pulumi" && c.repo === "docs"));
});

test("countJobs leaves a run out when its lookup fails, so it is still waited on", async () => {
    const octokit = stubOctokit(async ({ run_id }) => {
        if (run_id === 1) {
            throw new Error("HTTP 502");
        }
        return { data: { total_count: 0 } };
    });
    const runs = [queued({ id: 1 }), queued({ id: 2 })];
    const realLog = console.log;
    console.log = () => {};
    let counts;
    try {
        counts = await countJobs(octokit, "pulumi", "docs", runs);
    } finally {
        console.log = realLog;
    }
    assert.equal(counts.has(1), false);
    const kept = dropStaleRuns(runs, NOW, () => {}, new Set(), counts);
    assert.deepEqual(kept.map(r => r.id), [1], "the run whose lookup failed must be kept");
});
