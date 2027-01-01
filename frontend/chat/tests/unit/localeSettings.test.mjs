// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/localeSettings.test.mjs
//
// The coding settings cards and the Custom REST intake steps change language in place: open messages follow, drafts and
// names stay, and no request is repeated.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { act, button, byTestId, plain, render, text, workModules } from "./workLocaleSupport.mjs";

const settle = () => act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
const alerts = (view) => view.root.findAll((node) => node.props.role === "alert").map(text);
const type = (view, id, value) => act(() => byTestId(view.root, id)[0].props.onChange({ target: { value } }));
async function open(component, props) {
  const view = render(createElement(component, props));
  await settle();
  return view;
}

const HANDOFF = { project_id: "w1", source: "default", can_edit: true, handoff: { mode: "auto", auto_threshold_pct: 90,
  require_spare_pct: 50, allowed_requesters: "members", push: "branch", auto_trigger_pct: 99, offer_timeout_minutes: 10 } };

test("the handoff policy keeps its draft and translates an open refusal without another request", async () => {
  const calls = [];
  const { load, speak } = workModules({}, { "/handoffPolicyApi": {
    loadHandoffPolicy: async () => { calls.push("load"); return HANDOFF; },
    saveHandoffPolicy: async (_id, body) => {
      calls.push(plain(body));
      return { ok: false, status: 422, body: { detail: { errors: [{ code: "invalid_percentage", field: "require_spare_pct" }] } } };
    },
  } });
  const view = await open(load("features/agents/AgentsHandoffPolicy.tsx").AgentsHandoffPolicy, { projectId: "w1" });
  act(() => view.root.findByProps({ "aria-label": "Holder threshold" }).props.onChange({ target: { value: "85" } }));
  await act(async () => button(view.root, "Save handoff policy").props.onClick());
  const message = () => text(byTestId(view.root, "agents-handoff-policy-message")[0]);
  assert.match(message(), /^Not saved: a percentage is out of range/);
  speak("de");
  assert.match(message(), /^Nicht gespeichert: ein Prozentwert .*\(Erforderliches freies Kontingent\)\.$/);
  assert.equal(view.root.findByProps({ "aria-label": "Schwelle des haltenden Agenten" }).props.value, 85);
  assert.match(text(byTestId(view.root, "agents-handoff-policy-explanation")[0]), /mindestens 85 %.*innerhalb von 10 Minuten.*nie zugewiesen/s);
  assert.ok(button(view.root, "Änderungen verwerfen"));
  assert.equal(calls.length, 2);
  assert.equal(calls[1].allowed_requesters, "members");
  speak("en");
  assert.ok(button(view.root, "Save handoff policy"));
  act(() => view.unmount());
});

test("handoff load and server messages: own words are German, the server's stay as sent", () => {
  const { load } = workModules();
  const { policyLoadProblemText, policyProblemTexts, policySaveText } = load("features/agents/handoffPolicyText.ts");
  assert.match(policyLoadProblemText("de", { kind: "failed", error: { status: 403 } }), /^Nur Mitglieder/);
  assert.match(policyLoadProblemText("de", { kind: "failed", error: { status: 404 } }), /^Es wird keine Übergaberichtlinie/);
  assert.equal(policySaveText("de", { kind: "refused", status: 500, body: { detail: "boom" } }), "Nicht gespeichert: boom.");
  const broken = { mode: "auto", autoThresholdPct: 0, requireSparePct: 100, autoTriggerPct: 0, offerTimeoutMinutes: 0 };
  const german = policyProblemTexts("de", broken);
  assert.equal(german.length, 4);
  for (const sentence of german) assert.doesNotMatch(sentence, /must be/);
});

const DEVICE_RUNS = { project_id: "w1", can_edit: true, browser_phases: ["epic-delivery.implement"], research_phases: [],
  tool_defaults_effective: { unknown_tools: "deny", allowed_tools: ["web.run"] } };

function deviceCards(save = async () => DEVICE_RUNS) {
  const calls = { load: 0, save: [] };
  const modules = workModules({}, { "/devicesApi": {
    loadDeviceRunsPolicy: async () => { calls.load += 1; return DEVICE_RUNS; },
    saveDeviceRunsPolicy: async (_id, patch) => { calls.save.push(plain(patch)); return save(); },
  } });
  return { ...modules, calls };
}

test("run phase settings translate hints, an open problem and a saved message; phases keep their names", async () => {
  const { load, speak, calls } = deviceCards();
  const view = await open(load("features/devices/RunPhaseSettingsCard.tsx").RunPhaseSettingsCard, { projectId: "w1" });
  assert.match(text(view.root), /The browser may only open localhost of your own app\./);
  type(view, "browser-phases-input", "wrong");
  act(() => byTestId(view.root, "browser-phases-add")[0].props.onClick());
  type(view, "check-attempts-input", "5");
  await act(async () => byTestId(view.root, "check-attempts-save")[0].props.onClick());
  assert.match(alerts(view)[0], /^Write it as <workflow>\.<phase>/);
  speak("de");
  assert.match(alerts(view)[0], /^Schreiben Sie sie als <workflow>\.<phase>, zum Beispiel epic-delivery\.implement/);
  assert.match(text(view.root), /Workflow-Läufe auf Geräten.*Gespeichert\. Läufe verwenden dies/s);
  assert.equal(byTestId(view.root, "browser-phases-input")[0].props.value, "wrong", "the typed draft stays");
  assert.ok(view.root.findByProps({ "aria-label": "epic-delivery.implement entfernen" }));
  assert.equal(calls.load, 1);
  assert.deepEqual(calls.save, [{ check_attempts: 5 }]);
  act(() => view.unmount());
});

test("tool defaults translate choices and refusals; option values and tool names stay", async () => {
  const { load, speak, calls } = deviceCards(async () => { throw Object.assign(new Error("no"), { status: 403 }); });
  const view = await open(load("features/devices/ToolDefaultsCard.tsx").ToolDefaultsCard, { projectId: "w1" });
  const options = () => byTestId(view.root, "tool-default-shell")[0].findAllByType("option");
  assert.deepEqual(options().map(text), ["Free (default)", "Strict"]);
  await act(async () => byTestId(view.root, "tool-default-shell")[0].findByType("select").props.onChange({ target: { value: "strict" } }));
  speak("de");
  assert.deepEqual(options().map(text), ["Frei (Standard)", "Streng"]);
  assert.deepEqual(options().map((option) => option.props.value), ["free", "strict"]);
  assert.deepEqual(alerts(view), ["Nur Admins und Eigentümer des Workspace ändern dies."]);
  assert.match(text(byTestId(view.root, "allowed-tools")[0]), /Weiterhin erlaubt.*web\.run/s);
  assert.equal(calls.load, 1);
  assert.deepEqual(calls.save, [{ tool_defaults: { shell: "strict" } }]);
  act(() => view.unmount());
});

test("every tool default label, help and option has German words", () => {
  const { load } = workModules();
  const { TOOL_DEFAULT_ROWS, HARD_RULES_LINE } = load("features/devices/toolDefaultsModel.ts");
  const { deviceSettingsText } = load("features/devices/deviceSettingsText.ts");
  const sentences = TOOL_DEFAULT_ROWS.flatMap((row) => [row.label, row.help, ...row.options.map((option) => option.label)]);
  for (const english of [...sentences, HARD_RULES_LINE]) {
    assert.notEqual(deviceSettingsText("de", english), english, english);
    assert.equal(deviceSettingsText("en", english), english);
  }
});

const ENGINES = { project_id: "w1", engines: ["claude_code", "codex"], workspace: { allowed: ["claude_code", "codex"], default: null },
  source: "default", can_edit: true, effective: { engine: "codex", source: "workspace", platform_default: "claude_code" } };

function engineCards(answer) {
  const calls = [];
  const modules = workModules({}, {
    "/agentsFocus": { SEAT_CARD_LABEL: "Seats & data classification", seatCardHref: () => "/seats" },
    "/engineApi": {
      loadPlatformEngine: async () => { calls.push("load"); return { default: "claude_code", engines: ["claude_code", "codex"], can_edit: true }; },
      savePlatformEngine: async () => { calls.push("save"); return answer; },
    },
    "/useWorkspaceEngines": { useWorkspaceEngines: () => ({ answer: null, setAnswer() {}, problem: "unavailable" }) },
  });
  return { ...modules, calls };
}

test("the platform engine card translates a refused save and keeps the choice", async () => {
  const { load, speak, calls } = engineCards({ ok: false, status: 403, body: null });
  const { PlatformEngineCard, WorkspaceEngineCard } = load("features/engines/EngineCards.tsx");
  const view = await open(PlatformEngineCard, {});
  const codex = () => view.root.findByProps({ type: "radio", value: "codex" });
  act(() => codex().props.onChange());
  await act(async () => byTestId(view.root, "platform-engine-save")[0].props.onClick());
  assert.deepEqual(alerts(view), ["Not saved: only platform admins can change the platform default."]);
  speak("de");
  assert.deepEqual(alerts(view), ["Nicht gespeichert: Nur Plattform-Admins können den Plattformstandard ändern."]);
  assert.equal(codex().props.checked, true);
  assert.ok(button(view.root, "Verwerfen"));
  assert.deepEqual(calls, ["load", "save"]);
  act(() => view.unmount());
  const failed = await open(WorkspaceEngineCard, { projectId: "w1" });
  assert.deepEqual(alerts(failed), ["Die Einstellung der Coding-Engine konnte nicht geladen werden."]);
  act(() => failed.unmount());
});

test("the Workspace engine card translates its default, hint and missing choice", async () => {
  const { load, speak } = workModules({}, {
    "/agentsFocus": { SEAT_CARD_LABEL: "Seats & data classification", seatCardHref: () => "/seats" },
    "/engineApi": {},
    "/useWorkspaceEngines": { useWorkspaceEngines: () => ({ answer: READ, setAnswer() {}, problem: null }) },
  });
  const READ = load("features/engines/engineModel.ts").readWorkspaceEngines(ENGINES);
  const view = await open(load("features/engines/EngineCards.tsx").WorkspaceEngineCard, { projectId: "w1" });
  const allow = (engine, checked) => act(() => byTestId(view.root, `engine-allow-${engine}`)[0].props.onChange({ target: { checked } }));
  allow("claude_code", false);
  assert.match(text(view.root), /Claude Code is not allowed here, so "Platform default" means Codex\./);
  speak("de");
  assert.match(text(view.root), /Claude Code ist hier nicht erlaubt, daher bedeutet „Plattformstandard“ Codex\./);
  assert.equal(text(view.root.findAllByType("option")[0]), "Plattformstandard (Claude Code)");
  assert.equal(text(byTestId(view.root, "engine-codex-seat-link")[0]), "Agenten › Seats & Datenklassifizierung");
  allow("codex", false);
  assert.deepEqual(alerts(view), ["Erlauben Sie mindestens eine Engine."]);
  act(() => view.unmount());
});

const OPERATION = { op_key: "list", name: "List tickets", method: "GET", path: "/tickets", roles: ["reader"], scoped_roles: ["reader"], role_required: true };
const FORM = { operation: "list", role: "ghost", arguments: [{ name: "state", value: "open" }], fields: { key: "a b", title: "" },
  statusRows: [{ status: "Working", state: "" }], closedStatuses: [], writeOperation: "write", writeArguments: [], writeBody: "{", autoAnalyze: false };
const FOUND = { name: "Tickets API", list_operations: [OPERATION], write_operations: [], template_keys: ["source_key"],
  work_states: [{ key: "development", label: "Development" }] };

test("the REST steps translate problems at their fields and keep names, roles and values", async () => {
  const { load, speak } = workModules({}, { "/workIntakeSetupApi": {} });
  const { RestHowStep, RestWhatStep } = load("features/work/intake/WorkIntakeRestSteps.tsx");
  const props = { draft: { connection_id: "c1", rest: FORM }, found: FOUND, workspaceId: "w1", update() {}, errors: {} };
  const what = await open(RestWhatStep, props);
  assert.match(text(what.root), /Items come from one read operation of Tickets API\. Only its enabled read operations are offered\./);
  assert.match(text(what.root), /A role is required\. This operation's grants have a scope/);
  const how = await open(RestHowStep, props);
  assert.ok(alerts(how).includes("Title is required: an item needs a key, a title and a status."));
  speak("de");
  assert.match(text(what.root), /Leseoperation von Tickets API\./);
  assert.match(text(what.root), /List tickets · GET \/tickets.*reader \(eingeschränkt\)/s);
  assert.deepEqual(alerts(what), ["Die Rolle ghost ist für diese Operation nicht berechtigt. Wähle eine der berechtigten Rollen."]);
  assert.ok(what.root.findByProps({ "aria-label": "state entfernen" }));
  const german = alerts(how);
  for (const expected of ["Ein Punktpfad enthält keine Leerzeichen.", "Wähle den Octryx-Status.", "Der Body ist kein gültiges JSON.",
    "Titel ist erforderlich: Ein Eintrag braucht einen Schlüssel, einen Titel und einen Status."]) assert.ok(german.includes(expected), expected);
  act(() => { what.unmount(); how.unmount(); });
});

test("a dry run's result and refusal follow the language without running again", async () => {
  let runs = 0;
  let refuse = false;
  const answer = { records: 2, skipped_invalid: 1, closed: 1, role: "reader", last_page: false,
    items: [{ source_key: "T-1", title: "Login fix", source_status: "Working", work_state: "development", reporter: "acc-1" }] };
  const { load, speak } = workModules({}, { "/workIntakeSetupApi": { sampleIntake: async () => {
    runs += 1;
    if (refuse) throw { status: 409, code: "custom_rest_rate_limited" };
    return answer;
  } } });
  const { RestDryRun } = load("features/work/intake/RestIntakeDryRun.tsx");
  const view = await open(RestDryRun, { draft: { connection_id: "c1", rest: FORM }, found: FOUND, workspaceId: "w1" });
  await act(async () => button(view.root, "Run dry run").props.onClick());
  assert.match(text(view.root), /reporter acc-1.*1 record is in a closed status and would close its Work item\./s);
  speak("de");
  assert.match(text(view.root), /1 ohne Schlüssel, Titel oder Status.*T-1Login fixWorkingDevelopmentgemeldet von acc-1.*1 Datensatz hat/s);
  assert.equal(runs, 1);
  refuse = true;
  await act(async () => button(view.root, "Probelauf starten").props.onClick());
  assert.deepEqual(alerts(view), ["Die API hat den Aufruf abgelehnt (rate limited). Prüfe ihre Verbindung und Berechtigungen."]);
  speak("en");
  assert.deepEqual(alerts(view), ["The API refused the call (rate limited). Check its connection and grants."]);
  assert.equal(runs, 2);
  act(() => view.unmount());
});
