// Chat sidebar rows: markers, legend, time labels.
import assert from "node:assert/strict";
import { test } from "node:test";

import { threadSignalLabel } from "../../src/chat/threadSignalKind.ts";
import { THREAD_STATUS_KINDS, threadStatusKind } from "../../src/chat/threadStatus.ts";
import { threadStatusHint, threadStatusLabel } from "../../src/chat/threadStatusText.ts";
import { threadTimeLabel, threadTimeSection } from "../../src/chat/threadTime.ts";

// One thread per branch of getThreadSignalKind.
const SIGNAL_INPUTS = [
  { runStatus: "in_progress" },
  { runStatus: "awaiting_subagents" },
  { status: "waiting_children" },
  { runStatus: "awaiting_approval" },
  { runCompletionReason: "human_input_required" },
  { runStatus: "failed" },
  { latestTurnStopped: true },
  { runStatus: "stopped" },
  { runStatus: "completed" },
  { status: "running" },
  { status: "error" },
  { status: "pending_approval" },
  { stopReason: "user_cancelled" },
  { status: "archived" },
  {},
];

test("the legend explains exactly the statuses the code can emit, in both languages", () => {
  const emitted = new Set(SIGNAL_INPUTS.map((input) => threadStatusKind({ status: "active", ...input })));
  assert.deepEqual([...emitted].sort(), [...THREAD_STATUS_KINDS].sort());
  for (const locale of ["en", "de"]) {
    const labels = THREAD_STATUS_KINDS.map((kind) => threadStatusLabel(kind, locale));
    assert.equal(new Set(labels).size, THREAD_STATUS_KINDS.length, "each status has its own name");
    for (const kind of THREAD_STATUS_KINDS) assert.ok(threadStatusHint(kind, locale));
  }
});

test("a status that needs a look has a signal label; quiet ones have a plain name only", () => {
  assert.equal(threadSignalLabel("running"), "Running");
  assert.equal(threadSignalLabel("approval"), "Needs approval");
  assert.equal(threadSignalLabel("attention"), "Needs you");
  assert.equal(threadSignalLabel("error"), "Failed");
  assert.equal(threadSignalLabel("turn-stopped"), "Last turn stopped by a safety or quality check");
  for (const quiet of ["done", "stopped", "idle"]) assert.equal(threadSignalLabel(quiet), null);
  assert.equal(threadStatusLabel("done", "en"), "Done");
});

test("last activity reads as a time today, Yesterday, a weekday, then a date", () => {
  const now = new Date(2026, 9, 8, 15, 40);
  const at = (days, hours = 0) => new Date(now.getTime() - days * 86400000 - hours * 3600000).toISOString();

  assert.equal(threadTimeSection(at(0, 1), now), "Today");
  assert.match(threadTimeLabel(at(0, 1), now), /^\d\d:\d\d$/);
  assert.equal(threadTimeSection(at(1), now), "Yesterday");
  assert.equal(threadTimeLabel(at(1), now), "Yesterday");
  assert.equal(threadTimeSection(at(4), now), "Previous 7 days");
  assert.match(threadTimeLabel(at(4), now), /^[A-Z][a-z]{2}$/);
  assert.equal(threadTimeSection(at(30), now), "Earlier");
  assert.match(threadTimeLabel(at(30), now), /^\d{1,2} [A-Z][a-z]+$/);
  // A server timestamp without a zone is UTC.
  assert.equal(threadTimeSection("2026-10-08T12:00:00", now), threadTimeSection("2026-10-08T12:00:00Z", now));
  assert.equal(threadTimeLabel(null, now), "");
});
