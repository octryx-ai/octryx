// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeAdminLocales.test.mjs
//
// The Workspace knowledge pages in English and German: an open page follows a language change, stored messages
// included; names, keys and server texts stay as they are; empty states and rights say what a person can do.
import { afterEach } from "node:test";
import { assert, test, createElement, act, byTestId, text, all, createAsync, includesAll, noop, loadStubbed, button, PANELS, alerts, press, submit, type, doc, pkg, binding } from "./phase20sourcesSupport.mjs";

const i18n = loadStubbed("i18n/index.ts", []);
const speak = (locale) => act(() => { i18n.setLocale(locale); });
const views = [];

async function mount(name, mocks, props = {}, extra = {}) {
  const module = loadStubbed(`${PANELS}/${name}.tsx`, ["/EntityGraphCitation"], extra, { "/i18n/index": i18n, ...mocks });
  const view = await createAsync(createElement(module[name], { workspaceId: "w1", ...props }));
  views.push(view);
  return view;
}

afterEach(() => {
  act(() => { views.splice(0).forEach((view) => view.unmount()); });
  speak("en");
});

test("a research note follows the language; package titles stay", async () => {
  const found = pkg("Upgrade guide", [doc("a", "proposed"), doc("b", "proposed")]);
  const api = { packages: async () => ({ packages: [found] }), researchPackage: async () => found };
  const view = await mount("KnowledgePackagesPanel", { "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api, webSearchApi: {} } });
  type(all(view, "form")[0].findAll((node) => node.type === "input")[0], "Upgrade");
  await submit(all(view, "form")[0]);
  includesAll(text(view.root), ["The agent proposed 2 sources.", "Upgrade guide"]);
  speak("de");
  includesAll(text(view.root), ["Der Agent hat 2 Quellen vorgeschlagen.", "Upgrade guide", "Akzeptierte Quellen freigeben und aufnehmen"]);
  assert.doesNotMatch(text(view.root), /The agent proposed|To review/);
});

test("a reader of bindings sees who may change them and no action, in both languages", async () => {
  const overview = { workspace_id: "w1", may_author: false, reads_from: [binding({ reason: "Shared docs" })], read_by: [] };
  const view = await mount("KnowledgeBindingsPanel", { "/workspaceKnowledgeApi": { workspaceKnowledgeApi: { bindings: async () => overview } } }, { projects: [] });
  assert.match(text(byTestId(view, "bindings-rights")[0]), /^Only a Workspace admin or owner/);
  assert.equal(all(view, "button").length, 0);
  speak("de");
  assert.match(text(byTestId(view, "bindings-rights")[0]), /^Nur Admins oder Owner/);
  includesAll(text(view.root), ["Library", "Shared docs", "Kein anderer Workspace liest diesen."]);
});

test("no feedback at all and no match for the filters are two answers, each with its next step", async () => {
  const real = loadStubbed(`${PANELS}/feedbackApi.ts`, []);
  const item = { id: "f1", rating: "good", liked: "Clear steps", disliked: null, aspects: { speed: "liked" }, workflow_key: "fix",
    message_id: "m1", session_link: "/chat/s1", memory_state: "kept", updated_at: null };
  let items = [];
  const answer = (filters) => (filters.rating === "bad" ? [] : items);
  const feedbackApi = { list: async (_, filters) => ({ items: answer(filters) }),
    summary: async (_, filters) => ({ total: answer(filters).length, good: 1, bad: 0, by_workflow: [], by_aspect: [] }) };
  const view = await mount("KnowledgeFeedbackPanel", { "./feedbackApi": { ...real, feedbackApi } });
  assert.match(text(byTestId(view, "feedback-empty")[0]), /^No answer feedback yet\./);
  assert.equal(all(view, "select").length, 0, "nothing to filter yet");
  items = [item];
  await press(view, "Refresh");
  assert.equal(all(view, "table").length, 3);
  await act(async () => { all(view, "select")[0].props.onChange({ target: { value: "bad" } }); });
  assert.match(text(byTestId(view, "feedback-empty")[0]), /^No answer feedback matches/);
  await press(view, "Clear filters");
  speak("de");
  includesAll(text(view.root), ["Gut: Clear steps", "+ Geschwindigkeit", "fix", "Sitzung öffnen"]);
});

test("a saved episode switch is confirmed in the current language; unknown keys stay raw", async () => {
  const real = loadStubbed(`${PANELS}/episodePolicy.ts`, []);
  const settings = { may_author: true, public_origin_configured: true, accept_session_episodes: false, legacy_flag: "on" };
  const api = { get: async () => settings, put: async (_, body) => ({ ...settings, ...body }) };
  const view = await mount("KnowledgeEpisodePolicyPanel", { "./episodePolicy": { ...real, episodePolicyApi: api } });
  await act(async () => { view.root.find((node) => node.type === "button" && node.props.role === "switch").props.onClick(); });
  includesAll(text(view.root), ["Saved: Accept session episodes is on."]);
  speak("de");
  includesAll(text(view.root), ["Gespeichert: Sitzungsepisoden annehmen ist ein.", "legacy_flag"]);
  assert.doesNotMatch(text(view.root), /Accept session episodes/);
});

test("a reader of the structured graph gets its state without build controls", async () => {
  const graph = { STRUCTURED_LAYERS: ["manual", "configuration", "operations"], structuredGraphApi: {
    status: async () => ({ counts_visible: false, layers: null, builds: [], runner: null }), report: async () => ({ state: "not_built" }) } };
  const view = await mount("StructuredGraphPanel", { "./structuredGraphApi": graph });
  assert.deepEqual([all(view, "input").length, button(view, "Build structured graph")], [0, undefined]);
  assert.ok(button(view, "Refresh"));
  assert.match(text(byTestId(view, "structured-graph-rights")[0]), /^Only a Workspace admin or owner/);
  speak("de");
  includesAll(text(view.root), ["Nur Admins oder Owner", "Der Build-Runner hat sich noch nicht gemeldet.", "Bauen Sie die Konfigurationsebene"]);
});

const profile = (patch = {}) => ({ source: "default", profile_id: "structured-v4", revision: null, document: {}, may_author: true, history: [], ...patch });

test("an unreadable profile document is refused with a message and never sent", async () => {
  const sent = [];
  const structuredProfileApi = { get: async () => profile(), save: async (...args) => { sent.push(args); }, validate: async (...args) => { sent.push(args); } };
  const view = await mount("StructuredProfilePanel", { "./structuredGraphApi": { structuredProfileApi } }, {}, { window: { confirm: () => true } });
  type(all(view, "textarea").at(-1), "[1]");
  await press(view, "Save and re-extract");
  await press(view, "Validate");
  assert.deepEqual([alerts(view), sent.length], [["The profile must be a JSON object."], 0]);
  speak("de");
  assert.deepEqual(alerts(view), ["Das Profil muss ein JSON-Objekt sein."]);
  assert.ok(button(view, "Speichern und neu extrahieren"));
});

test("a reader of the profile sees the values and the rights but no save; a failed load can be retried", async () => {
  let fail = true;
  const structuredProfileApi = { get: async () => { if (fail) throw new Error("Down."); return profile({ may_author: false }); } };
  const view = await mount("StructuredProfilePanel", { "./structuredGraphApi": { structuredProfileApi } }, {}, { window: { confirm: noop } });
  assert.deepEqual(alerts(view), ["The profile could not be loaded: Down."]);
  fail = false;
  await act(async () => { all(view, "button")[0].props.onClick(); });
  assert.equal(all(view, "fieldset")[0].props.disabled, true);
  assert.equal(byTestId(view, "profile-rights").length, 1);
  assert.equal(button(view, "Save and re-extract"), undefined);
  speak("de");
  includesAll(text(view.root), ["structured-v4", "Nur Admins oder Owner"]);
});

test("empty admin pages explain how to select a workspace in either language", async () => {
  const mocks = { "/useActiveWorkspace": { useActiveWorkspace: () => [""] } };
  const admin = await mount("KnowledgeAdminPage", mocks, { projects: [], tab: "knowledgeMemory" });
  const sources = await mount("AdminWorkspaceKnowledgeTab", mocks, { projects: [{ id: "w1", name: "W" }] });
  assert.match(text(admin.root), /Create a workspace first/);
  assert.match(text(sources.root), /Select a workspace/);
  speak("de");
  assert.match(text(admin.root), /Erstellen Sie zuerst einen Workspace/);
  assert.match(text(sources.root), /um seine Quellen zu sehen/);
});
