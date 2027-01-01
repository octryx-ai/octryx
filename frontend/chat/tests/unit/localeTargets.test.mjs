// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/localeTargets.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import * as i18n from "../../src/i18n/index.ts";
import { act, byTestId, server, text, tick } from "./settingsRenderHarness.mjs";
import { createAsync, noop } from "./adminGuardRenderers.mjs";
import { loadStubbed, stubs } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const localized = (file, omitted = [], extra = {}, mocks = {}) => loadStubbed(file, omitted, extra, { "/i18n/index": i18n, ...mocks });
const speak = (locale) => act(() => i18n.setLocale(locale));
const dispose = (view) => { act(() => view.unmount()); speak("en"); };
const press = async (node) => { await act(async () => { node.props.onClick(); }); await tick(); };

test("the Teams target field words its help, parts and refusals in German and keeps formats and values", async () => {
  const { AdminChannelTargetField } = localized("features/navigation/AdminChannelTargetField.tsx");
  const field = (target) => createElement(AdminChannelTargetField, { target, setTarget: noop });
  const view = await createAsync(field("thread|https://smba.example/|Tenant ID|team1|19:c@thread"));
  const codes = () => view.root.findAllByType("code").map(text);
  const terms = () => view.root.findAllByType("dt").map(text);
  try {
    assert.deepEqual(terms(), ["Type", "Service URL", "Tenant ID", "Team ID", "Channel ID"]);
    assert.match(text(view.root), /Use one of two formats, parts separated by \|:.*Example: https.*bot conversation or channel link\./);
    const before = codes();
    speak("de");
    assert.deepEqual(terms(), ["Typ", "Dienst-URL", "Mandanten-ID", "Team-ID", "Kanal-ID"]);
    assert.deepEqual(codes(), before, "a value equal to a label is not translated");
    assert.match(text(view.root), /Teams-Ziel.*Bestehende Unterhaltung:.*Beispiel: https.*Neuer Kanal-Thread pro Zustellung/);
    act(() => view.update(field("thread|x")));
    assert.match(text(view.root), /benötigt fünf Teile: thread\|serviceUrl\|tenantId\|teamId\|channelId\./);
    act(() => view.update(field("x")));
    assert.match(text(view.root), /benötigt zwei Teile: serviceUrl\|conversationId\./);
  } finally { dispose(view); }
});

test("call agents: table, panel, prompts and errors follow the language without a new request", async () => {
  const shown = [];
  const srv = server((call) => {
    if (call.method === "DELETE") return { status: 500, body: {} };
    if (call.url.includes("/run?")) return { status: 200, body: { final_response: "Done", tools_used: [], error: null } };
    if (call.url.includes("/configs?")) return { status: 200, body: { configs: [{ id: "c1", name: "Edit", llm_model: "m1", channel_id: null }] } };
    return { status: 200, body: { models: [], channels: [] } };
  });
  const say = (answer) => (message) => { shown.push(message); return answer; };
  const { AdminCallAgentsTab } = localized("admin/components/AdminCallAgentsTab.tsx", [],
    { fetch: srv.fetch, confirm: say(true), prompt: say("Hi"), alert: say() });
  const view = await createAsync(createElement(AdminCallAgentsTab, { projects: [{ id: "p1", name: "Ops" }] }));
  try {
    await act(async () => { view.root.findByType("select").props.onChange({ target: { value: "p1" } }); });
    await tick();
    const requests = srv.calls.length;
    assert.match(text(view.root), /Call agents \(1\).*All calls/);
    speak("de");
    await tick();
    assert.equal(srv.calls.length, requests, "changing the language loads nothing");
    assert.match(text(view.root), /Anruf-Agenten \(1\).*Modell.*Edit.*m1.*Alle Anrufe/);
    await press(byTestId(view, "call-agent-new")[0]);
    assert.match(text(view.root), /Kanal \(optional\).*Claude Sonnet 4 \(Standard\).*Wartemeldung.*System-Prompt/);
    await press(button(view, "Speichern"));
    assert.match(text(view.root), /Name ist erforderlich/);
    speak("en");
    assert.match(text(view.root), /Name is required/);
    speak("de");
    const table = view.root.findAll((node) => node.props.testId === "call-agents-table")[0].props;
    await act(async () => { table.onOpen(table.rows[0]); });
    await press(button(view, "Testlauf"));
    await press(button(view, "Löschen"));
    assert.deepEqual(shown, ["Testnachricht eingeben:", "Antwort: Done\n\nVerwendete Tools: keine\n\nFehler: keiner",
      "Diesen Anruf-Agenten löschen?"]);
    assert.match(text(view.root), /Löschen fehlgeschlagen/);
  } finally { dispose(view); }
});

test("call agent messages: own words are translated, foreign ones and results stay as sent", () => {
  const { callAgentErrorText, callAgentTestResultText } = localized("admin/components/callAgentText.ts");
  assert.equal(callAgentErrorText("en", "Save failed"), "Save failed");
  assert.equal(callAgentErrorText("de", "Save failed"), "Speichern fehlgeschlagen");
  assert.equal(callAgentErrorText("de", "constructor"), "constructor");
  const result = { final_response: "Done", tools_used: ["jira_search"], error: null };
  assert.equal(callAgentTestResultText("en", result), "Response: Done\n\nTools used: jira_search\n\nError: none");
  assert.equal(callAgentTestResultText("de", result), "Antwort: Done\n\nVerwendete Tools: jira_search\n\nFehler: keiner");
});

test("call sessions: known states and times are German, unknown states and server errors stay", async () => {
  const start = Date.now() - 3 * 3600000;
  const row = (id, status, last_error = null) => ({ id, call_id: id, project_name: "Project", status, turns: 1, last_error,
    started_at: new Date(start).toISOString(), ended_at: new Date(start + 125000).toISOString() });
  const srv = server(() => ({ status: 200, body: [row("a", "active"), row("b", "ringing"), row("c", "active", "STT failed")] }));
  const { AdminCallSessionsSection } = localized("admin/components/AdminCallSessionsSection.tsx", [], { fetch: srv.fetch });
  const view = await createAsync(createElement(AdminCallSessionsSection, { teamsConfigured: true, onSetUpChannel: noop }));
  try {
    assert.match(text(view.root), /2m 5s3h agoTranscript/);
    speak("de");
    await tick();
    assert.match(text(view.root), /Teams-Anrufsitzungen.*Aktualisieren.*Anruf-ID.*Dauer/);
    assert.match(text(view.root), /Projectaktiv12 Min\. 5 Sek\.vor 3 Std\.Transkript.*ringing.*STT failed.*fehlgeschlagen/);
    assert.equal(srv.calls.length, 1, "changing the language loads nothing");
  } finally { dispose(view); }
});

const alertRow = (over) => ({ id: "s1", user_id: null, project_id: "p1", event_type: "problem.raised", channel_type: "email",
  channel_config_id: null, target: "ops@example.test", template_id: null, is_active: true, created_at: null, ...over });

test("problem alerts: rows, menu, notice, errors and the remove dialog follow the language", async () => {
  let loads = 0;
  let failure = null;
  const answer = async () => { if (failure) throw failure; };
  const { AdminProblemAlertsSection } = localized("admin/components/AdminProblemAlertsSection.tsx",
    ["/ProblemAlertForm", "/ActionMenu"], {}, {
      "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: noop }) },
      "/problemAlertsApi": { loadSubscriptions: async () => { loads += 1; return [alertRow()]; },
        removeSubscription: answer, saveSubscription: answer, sendTest: answer },
    });
  const view = await createAsync(createElement(AdminProblemAlertsSection, { channels: [], projects: [{ id: "p1", name: "Active" }] }));
  const menu = () => stubs(view, "ActionMenu")[0].props;
  const choose = async (index) => { await act(async () => { menu().items[index].onSelect(); }); await tick(); };
  try {
    assert.match(text(view.root), /Any active Email channel.*Needs configuration/);
    speak("de");
    await tick();
    assert.equal(loads, 1, "changing the language loads nothing");
    assert.match(text(view.root), /Active.*E-Mail.*ops@example\.test.*Jeder aktive Kanal für E-Mail.*Konfiguration erforderlich/);
    assert.equal(menu().row.objectName, "Meldung per E-Mail für Active");
    assert.equal(menu().items.map((item) => item.label).join(), "Bearbeiten…,Test senden,Ausschalten,Entfernen…");
    await choose(1);
    assert.match(text(view.root), /Test gesendet; er wird zugestellt\./);
    speak("en");
    assert.match(text(view.root), /Test sent; it is being delivered\./);
    speak("de");
    failure = new Error("");
    await choose(2);
    assert.match(text(view.root), /Das hat nicht funktioniert\./);
    failure = new Error("Quota reached");
    await choose(3);
    assert.match(text(view.root), /Meldung per E-Mail für Active entfernen\?.*nicht mehr an ops@example\.test gesendet\./);
    await press(button(view, "Meldung entfernen"));
    assert.match(text(view.root), /Quota reached/);
  } finally { dispose(view); }
});
