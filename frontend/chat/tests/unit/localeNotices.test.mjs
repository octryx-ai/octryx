// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/localeNotices.test.mjs
//
// Chat times and placeholders, the transcript, a run's origin and the operations labels in both languages. English
// stays exactly as it was; server sentences and names are shown as given; a language change loads nothing again.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import * as i18n from "../../src/i18n/index.ts";
import { chatClockText, chatDateTimeText, chatExactTimeText } from "../../src/chat/chatTimeText.ts";
import { messageCaption } from "../../src/chat/messagePanelText.ts";
import { blockLabel, blockMeta, streamTabLabel, transcriptSubtitle } from "../../src/chat/transcripts/transcriptText.ts";
import { formatChatDateTime, formatChatShortDateTime, formatChatTime } from "../../src/features/format/chatTimestamp.ts";
import { exactTimeText, timeText } from "../../src/features/format/localeTime.ts";
import { opsErrorText } from "../../src/features/operations/operationsText.ts";
import { agoText, countTiles, deviceState, problemWords, runStateLabel, slotsText } from "../../src/features/operations/operationsWords.ts";
import { updatedText } from "../../src/features/operations/useOperationsLive.ts";
import { act, text } from "./settingsRenderHarness.mjs";
import { create, createAsync, noop } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";

const AT = "2026-10-07T11:31:07Z";
const speak = (locale) => act(() => i18n.setLocale(locale));
const dispose = (view) => { act(() => view.unmount()); speak("en"); };
const localized = (path, stubs = [], mocks = {}, extra = {}) => loadStubbed(path, stubs, extra, { "/i18n/index": i18n, ...mocks });

test("chat times: English is the shared format, German follows localeTime, no time gives the fallback", () => {
  assert.equal(chatClockText("en", AT), formatChatTime(AT));
  assert.equal(chatDateTimeText("en", AT), formatChatShortDateTime(AT));
  assert.equal(chatExactTimeText("en", AT), formatChatDateTime(AT));
  assert.equal(chatClockText("de", AT), i18n.formatLocaleClock("de", AT, i18n.localTimeZone()));
  assert.equal(chatDateTimeText("de", AT), timeText("de", Date.parse(AT), "dateTime"));
  assert.equal(chatExactTimeText("de", AT), exactTimeText("de", AT));
  // A server time without a zone is UTC in both languages.
  assert.equal(chatDateTimeText("de", "2026-10-07T11:31:07"), chatDateTimeText("de", AT));
  for (const locale of ["en", "de"]) {
    assert.deepEqual([chatClockText(locale, "soon", "soon"), chatDateTimeText(locale, null), chatExactTimeText(locale, null)], ["soon", "", "—"]);
  }
});

test("a waiting message's own caption is translated, the server's activity message is not", () => {
  const caption = "Working through the configured systems…";
  assert.equal(messageCaption("en", caption), caption);
  assert.equal(messageCaption("de", caption), "Die eingerichteten Systeme werden abgefragt…");
  assert.equal(messageCaption("de", "Reading PROJ-1"), "Reading PROJ-1");
});

test("transcript labels: the view's words change, a tool's name never does", () => {
  assert.equal(blockLabel("en", { kind: "user", label: "You" }), "You");
  assert.equal(blockLabel("de", { kind: "user", label: "You" }), "Sie");
  assert.equal(blockLabel("de", { kind: "tool_use", label: "Entry" }), "Entry");
  assert.equal(blockLabel("de", { kind: "tool_use", label: "Tool call" }), "Tool-Aufruf");
  assert.equal(blockMeta("en", { timestamp: null, line: 4 }), "line 4");
  assert.equal(blockMeta("de", { timestamp: AT, line: 4 }), `${chatClockText("de", AT)} · Zeile 4`);
  assert.equal(streamTabLabel("en", "main"), "Main");
  assert.equal(streamTabLabel("de", "main"), "Haupt-Agent");
  const item = { sessionId: "s", firstAt: null, lastAt: null, bytesStored: 512 };
  assert.equal(transcriptSubtitle("en", item, { lines: 2 }), "2 lines · 512 B stored");
  assert.equal(transcriptSubtitle("de", item, { lines: 2 }), "2 Zeilen · 512 B gespeichert");
});

test("an open transcript changes language without reading a page again", async () => {
  let loads = 0;
  const { TranscriptViewer } = localized("chat/transcripts/TranscriptViewer.tsx", ["/TranscriptBlock"], {
    "/SidePanel": { SidePanel: ({ children }) => children },
    "react-dom": { createPortal: (node) => node },
    "/transcriptApi": { loadTranscriptPage: async () => { loads += 1; throw Object.assign(new Error("failed"), { status: 503 }); } },
  }, { document: { body: {} } });
  const items = [{ sessionId: "s1", firstAt: AT, lastAt: AT, bytesStored: 10, streams: [{ stream: "main", lines: 3, firstLine: 1 }] }];
  const view = await createAsync(createElement(TranscriptViewer, { items, onClose: noop }));
  try {
    const alert = () => text(view.root.findByProps({ role: "alert" }));
    assert.equal(alert(), "The next lines could not be loaded.");
    const before = loads;
    speak("de");
    assert.equal(alert(), "Die nächsten Zeilen konnten nicht geladen werden.");
    assert.equal(text(view.root.findByProps({ "data-testid": "transcript-load-more" })), "Erneut versuchen");
    assert.equal(loads, before);
  } finally { dispose(view); }
});

test("a run's origin line reads in both languages", () => {
  const { RunOrigin } = localized("chat/workflowRun/RunOrigin.tsx");
  const view = create(createElement(RunOrigin, { run: { test_alert: true }, events: [{ kind: "run_started", created_at: AT }] }));
  try {
    const line = (id) => text(view.root.findByProps({ "data-testid": id }));
    assert.equal(line("workflow-run-started"), `Started ${timeText("en", Date.parse(AT), "dateTime")}`);
    assert.equal(line("workflow-run-trigger"), "Trigger: test alert");
    speak("de");
    assert.equal(line("workflow-run-started"), `Gestartet: ${timeText("de", Date.parse(AT), "dateTime")}`);
    assert.equal(line("workflow-run-trigger"), "Auslöser: Testalarm");
  } finally { dispose(view); }
});

test("operations times: English unchanged, German as an age", () => {
  assert.deepEqual([2, 30, 300, 7200, 172800].map((age) => agoText(age)), ["just now", "30 s ago", "5 min ago", "2 h ago", "2 d ago"]);
  assert.deepEqual([2, 30, 300, 7200, 172800].map((age) => agoText(age, "de")),
    ["gerade eben", "vor 30 Sek.", "vor 5 Min.", "vor 2 Std.", "vor 2 Tagen"]);
  assert.equal(agoText(null, "de"), "");
  assert.equal(updatedText(0, 4_000), "Updated 4 s ago");
  assert.equal(updatedText(0, 120_000, "de"), "Aktualisiert: vor 2 Min.");
  assert.equal(updatedText(null, 1, "de"), "");
});

test("operations states: labels are translated, the server's title and people's names stay", () => {
  const run = { state: "needs_you", idleSeconds: 300, problems: [{ reasonCode: "needs_you", severity: "problem", title: "Question open" }] };
  assert.deepEqual([runStateLabel(run).label, runStateLabel(run, "de").label], ["Needs you 5 min", "Eingabe nötig · 5 Min."]);
  assert.equal(runStateLabel(run, "de").title, "Question open");
  const other = { ...run, responsible: { id: "u2", name: "Anna", isMe: false } };
  assert.deepEqual([runStateLabel(other).label, runStateLabel(other, "de").label], ["Waits for Anna 5 min", "Wartet auf Anna · 5 Min."]);
  assert.equal(problemWords({ reasonCode: "budget_limit" }), "Paused: the budget limit was reached");
  assert.equal(problemWords({ reasonCode: "budget_limit" }, null, "de"), "Pausiert: Budgetlimit erreicht");
  assert.equal(deviceState({ online: true, paused: true }, "de").label, "Pausiert");
  assert.deepEqual([slotsText({ jobsRunning: 1, maxParallelJobs: 3 }), slotsText({ jobsRunning: 1, maxParallelJobs: 3 }, "de")], ["1 of 3", "1 von 3"]);
  const counts = { working: 1, needs_you: 0, silent: 0, looping: 0, problem: 0, stopped: 0, cost24hUsd: 0, seatApiEquivalent24hUsd: 0 };
  assert.deepEqual(countTiles(counts, "de").map((tile) => tile.key), countTiles(counts).map((tile) => tile.key));
  assert.equal(countTiles(counts, "de")[0].label, "In Arbeit");
});

test("operations errors: the client's own sentences are translated, a server refusal is shown as given", () => {
  assert.equal(opsErrorText("en", "The request failed (503)."), "The request failed (503).");
  assert.equal(opsErrorText("de", "The request failed (503)."), "Die Anfrage ist fehlgeschlagen (503).");
  assert.equal(opsErrorText("de", "Operations could not be loaded."), "Der Betrieb konnte nicht geladen werden.");
  assert.equal(opsErrorText("de", "Refused by server"), "Refused by server");
});
