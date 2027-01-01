// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/codingAgentsGerman.test.mjs
//
// Coding and Agents pages in German: fixed words are translated, saved names and codes stay as recorded, and
// English stays the default.
import assert from "node:assert/strict";
import { test } from "node:test";

import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const testId = (view, id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const buttons = (view) => view.root.findAll((node) => node.type === "button");

test("a missing client package names the next step and who takes it, and can be tried again", async () => {
  const i18n = load("i18n/index.ts");
  const { AgentsInstallClient } = load("chat/agents/AgentsInstallClient.tsx", { index: i18n, octryxInstallApi: { loadOctryxInstall: noop } });
  let calls = 0;
  const refuse = async () => { calls += 1; throw Object.assign(new Error("x"), { status: 503 }); };
  const view = await render(AgentsInstallClient, { workspaceId: "w1", load: refuse });
  const message = () => text(testId(view, "agents-install-error")[0]);
  assert.match(message(), /client package is missing.*Ask your platform administrator/);
  act(() => i18n.setLocale("de"));
  assert.match(message(), /Client-Paket fehlt.*Plattform-Administration/);
  const retry = testId(view, "agents-install-retry")[0];
  assert.equal(text(retry), "Erneut versuchen");
  await act(async () => retry.props.onClick());
  assert.equal(calls, 2);
  act(() => view.unmount());
});

test("connected clients: the empty summary, states and refusals are German; names stay", () => {
  const model = load("chat/agents/agentPresenceModel.ts");
  assert.equal(model.presenceSummary([]), "No agent client is connected to this Workspace.");
  assert.match(model.presenceSummary([], "de"), /^Kein Agenten-Client/);
  assert.equal(model.stateLabel("limit_reached", "de"), "Limit erreicht");
  assert.match(model.presenceErrorText({ status: 403 }, "de").text, /^Nur Mitglieder/);
  const client = model.readClient({ id: "c1", user: { display_name: "Anna" }, client: "octryx-claude", profile: "seat" }, "de");
  assert.equal(model.clientLabel(client, "de"), "octryx-claude · Seat");
  assert.equal(model.clientObjectName(client, "de"), "Anna auf octryx-claude");
});

test("each page's lookup translates its own words and leaves anything else as it is", () => {
  const lookups = [
    ["chat/agents/workspacePolicyGerman.ts", "policyText", "Instance default", "Instanzstandard"],
    ["features/contentSecurity/contentHandlingGerman.ts", "handlingText", "Mask and reroute", "Maskieren und umleiten"],
    ["features/dataClassification/classificationGerman.ts", "cardText", "Save classification", "Klassifizierung speichern"],
    ["chat/coding/codingSessionsGerman.ts", "sessionsText", "Clear filters", "Filter zurücksetzen"],
    ["chat/coding/repository/repositoriesGerman.ts", "repoText", "No repository connected yet.", "Noch kein Repository verbunden."],
    ["chat/coding/governance/deliveryPipelineGerman.ts", "pipelineText", "Create the Workspace pipeline", "Workspace-Pipeline erstellen"],
    ["chat/coding/governance/codingRulesGerman.ts", "rulesText", "Add rule", "Regel hinzufügen"],
  ];
  for (const [file, name, english, german] of lookups) {
    const lookup = load(file)[name];
    assert.equal(lookup("en", english), english, file);
    assert.equal(lookup("de", english), german, file);
    assert.equal(lookup("de", "acme-orders"), "acme-orders", file);
  }
});

test("an empty repository list leads with one primary action", async () => {
  const i18n = load("i18n/index.ts");
  const { RepositoryOverview } = load("chat/coding/repository/RepositoryPage.tsx", {
    index: i18n, DataTable: { DataTable: () => null }, RepositoryRunsPanel: { RepositoryRunsPanel: () => null } });
  let added = 0;
  const view = await render(RepositoryOverview, { rows: [], mayAuthor: true, busy: false, addSourceHref: "/chat/knowledge",
    onAddForRuns: () => { added += 1; }, onConnect: noop });
  const [action] = buttons(view);
  assert.equal(buttons(view).length, 1);
  assert.match(action.props.className, /work-area__button--primary/);
  assert.equal(text(action), "Add a repository for runs");
  act(() => i18n.setLocale("de"));
  assert.equal(text(buttons(view)[0]), "Repository für Läufe hinzufügen");
  await act(async () => buttons(view)[0].props.onClick());
  assert.equal(added, 1);
  act(() => view.unmount());
});

test("every built-in pipeline stage has a German name; a renamed stage keeps the saved one", () => {
  const { DEFAULT_STAGES } = load("chat/coding/codingPipelineForm.ts");
  const { stageLabel } = load("chat/coding/governance/pipelineStageLabel.ts");
  for (const stage of DEFAULT_STAGES) {
    assert.equal(stageLabel(stage, "en"), stage.label);
    assert.notEqual(stageLabel(stage, "de"), stage.label, stage.key);
  }
  assert.equal(stageLabel({ key: "intake", label: "Our intake" }, "de"), "Our intake");
  assert.equal(stageLabel({ key: "smoke" }, "de"), "smoke");
});

test("coding rules: patterns and sources read in German, versions and names stay", () => {
  const { globText, fileToolsText } = load("chat/coding/governance/codingRulesTable.ts");
  const { sourceName } = load("chat/coding/governance/codingRulesGerman.ts");
  assert.equal(globText("**/*.pem"), "Any .pem file");
  assert.equal(globText("**/*.pem", "de"), "Jede .pem-Datei");
  assert.equal(globText("a/{b,c}", "de"), "a/{b,c}");
  assert.equal(fileToolsText(["Read", "Edit"], "de"), "Dateien lesen und ändern");
  assert.equal(sourceName("de", "Policy v12"), "Richtlinie v12");
  assert.equal(sourceName("de", "Delivery pipeline (Acme checks)"), "Bereitstellungspipeline (Acme checks)");
  assert.equal(sourceName("en", "Policy v12"), "Policy v12");
});
