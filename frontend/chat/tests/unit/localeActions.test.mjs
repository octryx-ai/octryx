import * as transcriptModel from "../../src/features/transcripts/transcriptModel.ts";
// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/localeActions.test.mjs
//
// The shared row menu, times, drawer, chips and message actions in both languages. English stays exactly as it was;
// names, values and server sentences are shown as given; a language change re-renders but never loads again.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import * as i18n from "../../src/i18n/index.ts";
import { formatDate, formatDateTime, formatExactTime, formatRecent, formatRelative } from "../../src/features/format/dateTime.ts";
import { exactTimeText, timeText } from "../../src/features/format/localeTime.ts";
import { act, text } from "./settingsRenderHarness.mjs";
import { buttons, create, createAsync, noop, plain } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";

const page = { window: { innerWidth: 1200, addEventListener() {}, removeEventListener() {} } };
const localized = (path, mocks = {}) => loadStubbed(path, [], page, { "/i18n/index": i18n, ...mocks });
const speak = (locale) => act(() => i18n.setLocale(locale));
const dispose = (view) => { act(() => view.unmount()); speak("en"); };
const labels = (view) => view.root.findAllByType("button").map((node) => node.props["aria-label"]);

const NOW = Date.parse("2026-10-07T12:00:00Z");
const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

test("English times are the shared formats, unchanged", () => {
  for (const time of [NOW - 5_000, NOW - 5 * MINUTE, NOW - 3 * HOUR, NOW - 2 * DAY, NOW - 30 * DAY, NOW + 11 * MINUTE, NOW + 3 * DAY]) {
    assert.equal(timeText("en", time, "relative", NOW), formatRelative(time, "—", NOW));
    assert.equal(timeText("en", time, "recent", NOW), formatRecent(time, "—", NOW));
    assert.equal(timeText("en", time, "date", NOW), formatDate(time));
    assert.equal(timeText("en", time, "dateTime", NOW), formatDateTime(time));
    assert.equal(exactTimeText("en", time), formatExactTime(time));
  }
});

test("German times read as an age for a week, then as a date", () => {
  const relative = (time) => timeText("de", time, "relative", NOW);
  assert.deepEqual([5_000, 5 * MINUTE, 3 * HOUR, DAY, 6 * DAY].map((age) => relative(NOW - age)),
    ["gerade eben", "vor 5 Min.", "vor 3 Std.", "vor 1 Tag", "vor 6 Tagen"]);
  assert.deepEqual([5_000, 11 * MINUTE, 2 * HOUR].map((ahead) => relative(NOW + ahead)),
    ["in weniger als einer Minute", "in 11 Min.", "in 2 Std."]);
  const zone = i18n.localTimeZone();
  for (const time of [NOW - 7 * DAY, NOW + 3 * DAY]) {
    assert.equal(relative(time), i18n.formatLocaleDateTime("de", time, zone));
    assert.equal(timeText("de", time, "recent", NOW), i18n.formatLocaleDate("de", time, zone));
  }
  assert.equal(timeText("de", NOW + HOUR, "recent", NOW), i18n.formatLocaleDate("de", NOW + HOUR, zone));
});

test("the exact time carries seconds and the zone; no moment gives no tooltip", () => {
  assert.match(i18n.formatLocaleExactTime("de", "2026-10-07T11:31:07Z", "UTC"), /^7\. Okt\. 2026, 11:31:07 UTC$/);
  assert.equal(exactTimeText("de", null), "");
  assert.equal(exactTimeText("de", "soon"), "");
});

test("TimeText follows the language and keeps its machine-readable time and fallback", () => {
  const { TimeText } = localized("features/format/TimeText.tsx");
  const value = "2026-01-02T10:00:00Z";
  const view = create(createElement(TimeText, { value, mode: "dateTime" }));
  try {
    const time = () => view.root.findByType("time");
    assert.deepEqual([text(time()), time().props.title], [formatDateTime(value), formatExactTime(value)]);
    speak("de");
    assert.deepEqual([text(time()), time().props.title], [timeText("de", Date.parse(value), "dateTime"), exactTimeText("de", value)]);
    assert.equal(time().props.dateTime, "2026-01-02T10:00:00.000Z");
    act(() => view.update(createElement(TimeText, { value: null, fallback: "Nie" })));
    assert.equal(text(view.root.findByType("span")), "Nie");
  } finally { dispose(view); }
});

test("the row menu names its object in both languages and stays open when the language changes", () => {
  const { ActionMenu } = localized("features/workflowSurfaces/ActionMenu.tsx");
  const view = create(createElement(ActionMenu, { items: [{ label: "Edit", onSelect: noop }] }));
  try {
    assert.deepEqual(buttons(view), ["More ▾"]);
    act(() => view.root.findByType("button").props.onClick({}));
    speak("de");
    assert.deepEqual(buttons(view), ["Mehr ▾", "Edit"]);
    act(() => view.update(createElement(ActionMenu, { row: { objectName: "jira-shop" }, items: [] })));
    const trigger = view.root.findByProps({ "aria-haspopup": "menu" });
    assert.deepEqual([trigger.props["aria-label"], trigger.props.title], Array(2).fill("Weitere Aktionen für jira-shop"));
    speak("en");
    assert.deepEqual([trigger.props["aria-label"], trigger.props.title], Array(2).fill("More actions for jira-shop"));
  } finally { dispose(view); }
});

test("the chip editor translates its controls, never the values or a problem's sentence", () => {
  const { ChipListEditor } = localized("features/settingsKit/SettingsKit.tsx");
  const changes = [];
  const view = create(createElement(ChipListEditor, { label: "Hosts", values: ["a.example", "b.example"], defaults: ["a.example"],
    problems: { "b.example": "Not reachable." }, onChange: (next) => changes.push(plain(next)) }));
  try {
    assert.deepEqual(labels(view), ["Remove a.example", "Remove b.example", undefined]);
    assert.equal(text(view.root.findByProps({ role: "alert" })), "“b.example”: Not reachable.");
    speak("de");
    assert.deepEqual(labels(view), ["a.example entfernen", "b.example entfernen", undefined]);
    assert.equal(text(view.root.findByProps({ role: "alert" })), "„b.example“: Not reachable.");
    assert.equal(view.root.findByType("input").props["aria-label"], "Zu „Hosts“ hinzufügen");
    assert.match(text(view.root), /Standard.*hinzugefügt.*Hinzufügen/s);
    act(() => view.root.findAllByType("button")[0].props.onClick());
    assert.deepEqual(changes, [["b.example"]]);
  } finally { dispose(view); }
});

test("the redaction mark explains itself in the chosen language and keeps the stored text", () => {
  const { RedactedText } = localized("features/redaction/RedactedText.tsx", { "/transcriptModel": transcriptModel });
  const view = create(createElement(RedactedText, { value: "token=[redacted] ok" }));
  try {
    const mark = () => view.root.findByType("mark");
    assert.equal(mark().props.title, "Removed: a secret value or a credential's output");
    speak("de");
    assert.equal(mark().props.title, "Entfernt: ein geheimer Wert oder die Ausgabe von Zugangsdaten");
    assert.equal(text(view.root), "token=[redacted] ok");
  } finally { dispose(view); }
});

test("an answer's actions and its menu read in German", () => {
  const { MessageBubbleActions } = localized("chat/MessageBubbleActions.tsx");
  const { assistantMessageMenuItems } = localized("chat/messageMoreMenu.ts");
  const input = { retryPrompt: "Explain", retrying: false, actionsDisabled: false, speaking: false, hasTurnTrace: true,
    thinkingOpen: false, thinkingLoading: false, performanceOpen: false, performanceLoading: false, traceLoading: false };
  const names = (locale) => plain(assistantMessageMenuItems(input, locale).map((item) => item.label));
  assert.deepEqual(names("en"), ["Retry the preceding prompt", "Read aloud", "Thinking details", "Performance details", "Open trace"]);
  assert.deepEqual(names("de"), ["Vorherige Eingabe wiederholen", "Vorlesen", "Denkschritte", "Leistungsdaten", "Trace öffnen"]);
  const view = create(createElement(MessageBubbleActions, { isUser: false, isThinking: false, displayContent: "Answer",
    retryPrompt: "Explain", menuItems: assistantMessageMenuItems(input, "de") }));
  try {
    speak("de");
    assert.deepEqual(labels(view), ["Nachricht kopieren", "Unterhaltung ab dieser Antwort neu ausführen", "Weitere Aktionen für diese Antwort"]);
  } finally { dispose(view); }
});

test("a plugin's confirmation changes language without loading its approval again", async () => {
  let loads = 0;
  const { PluginConfirmDialog } = localized("features/plugins/PluginConfirmDialog.tsx", {
    "/pluginUiApi": { loadApprovalWithPreview: async () => { loads++; return null; } },
  });
  const view = await createAsync(createElement(PluginConfirmDialog, { pluginName: "Roadmap", approval: { approval_id: "a1", tool_name: "create_page" },
    fetcher: noop, busy: false, error: "Refused by server", onApprove: noop, onDecline: noop }));
  try {
    assert.match(text(view.root), /Roadmap wants to change something.*The plugin Roadmap asks Octryx to:/s);
    assert.deepEqual(buttons(view), ["Cancel", "Approve"]);
    speak("de");
    assert.match(text(view.root), /Roadmap möchte etwas ändern.*Das Plugin Roadmap möchte über Octryx ausführen:/s);
    assert.match(text(view.root), /Refused by server/);
    assert.deepEqual(buttons(view), ["Abbrechen", "Genehmigen"]);
    assert.equal(loads, 1);
  } finally { dispose(view); }
});
