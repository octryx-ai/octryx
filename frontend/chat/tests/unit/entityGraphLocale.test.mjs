// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/entityGraphLocale.test.mjs
//
// The graph follows a language change in place: no new request, no new layout, and names, codes and server messages
// stay as they came.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { setLocale } from "../../src/i18n/index.ts";
import { GRAPH_ERRORS, graphErrorText } from "../../src/admin/components/entityGraph/entityGraphErrors.ts";
import { expandNoteText } from "../../src/admin/components/entityGraph/expandNote.ts";
import { groupNames, structureGroups } from "../../src/admin/components/entityGraph/kgCommunities.ts";
import { countLine } from "../../src/admin/components/entityGraph/kgView.ts";
import { graph, harness } from "./entityGraphHarness.mjs";

const { act } = TestRenderer;
const text = (node) => (node == null ? "" : typeof node === "string" ? node : (node.children ?? []).map(text).join(""));
const speak = (locale) => act(() => setLocale(locale));
const byText = (view, label) => view.root.findAll((node) => node.type === "button" && text(node) === label)[0];
afterEach(() => speak("en"));

function mount(props = {}) {
  const parts = harness();
  let view;
  act(() => { view = TestRenderer.create(createElement(parts.Panel, { projectId: "ws", ...props })); });
  return { ...parts, view, all: () => text(view.root) };
}

function triangle() {
  const payload = graph("ws", "Server Hub");
  const [base] = payload.nodes;
  payload.nodes = [base, ...["Alpha", "Beta"].map((id) => ({ ...base, id, display_name: id }))];
  payload.edges = [["Server Hub", "Alpha"], ["Server Hub", "Beta"], ["Alpha", "Beta"]]
    .map(([source, target], index) => ({ id: `e${index}`, source, target, edge_type: "USES", description: "" }));
  payload.stats = { ...payload.stats, node_types: { entity: 3 } };
  return payload;
}

test("a language change rewords the open graph without a new request or layout", async () => {
  const { view, requests, layouts, all } = mount();
  await act(async () => requests[0].resolve(triangle()));
  assert.match(all(), /3 entities · 3 relationships/);
  const before = [requests.length, layouts.length];
  const drawn = view.root.findByProps({ id: "canvas" }).children[0];

  speak("de");
  assert.match(all(), /3 Entitäten · 3 Beziehungen/);
  assert.ok(byText(view, "Entitätenliste"));
  assert.ok(byText(view, "Taxonomie"));
  assert.match(all(), /Die Farben zeigen stattdessen Gruppen/);
  assert.equal(view.root.findByProps({ id: "canvas" }).children[0], drawn, "entity names are user data");
  assert.deepEqual([requests.length, layouts.length], before);

  speak("en");
  assert.match(all(), /3 entities · 3 relationships/);
  act(() => view.unmount());
});

test("a shown load error follows the language; a server's own message is not translated", async () => {
  const own = mount();
  await act(async () => own.requests[0].resolve(graph("other", "Entity")));
  assert.match(own.all(), /does not match this workspace/);
  speak("de");
  assert.match(own.all(), /passt nicht zu diesem Workspace/);
  assert.ok(byText(own.view, "Graph erneut laden"));
  act(() => own.view.unmount());

  assert.equal(graphErrorText("de", "Upstream said no"), "Upstream said no");
  assert.equal(graphErrorText("en", GRAPH_ERRORS.load), GRAPH_ERRORS.load);
});

test("the source map in German keeps titles, matches and the chosen page", async () => {
  speak("de");
  const { view, requests, all } = mount({ query: "term" });
  const payload = graph("ws", "term");
  Object.assign(payload.nodes[0], { layer: "evidence", node_type: "SearchTerm", matched: true });
  payload.stats.matching_sources = 1200;
  await act(async () => requests[0].resolve(payload));
  await act(async () => requests[1].resolve({ workspace_id: "ws", groups: { jira: 1000, git_repository: 200 }, family: "jira",
    page: 1, size: 6, total: 1000, items: [{ revision_id: "1", source_title: "OPS-11: Open question", before: "a ", match: "term", after: " b" }] }));
  assert.equal(text(view.root.findByProps({ className: "sm-top" }).findByType("strong")), "1.200 Quellen mit „term“");
  assert.match(all(), /Git-Repository/);
  assert.match(all(), /1 von 6 Treffern auf dieser Seite verfügbar/);
  assert.doesNotMatch(all(), /1–6 von 1.000/);
  assert.match(all(), /Open question/);
  assert.equal(view.root.findByType("mark").children[0], "term");
  act(() => view.root.findByProps({ "aria-label": "Nächste Seite" }).props.onClick());
  assert.match(requests.at(-1).url, /family=jira&title=&page=2/);
  await act(async () => requests.at(-1).resolve({ workspace_id: "ws", groups: { jira: 1000 }, family: "jira",
    page: 2, size: 6, total: 1000, items: [] }));
  assert.match(all(), /0 von 6 Treffern auf dieser Seite verfügbar/);
  assert.equal(view.root.findByProps({ "aria-label": "Nächste Seite" }).props.disabled, false);
  const asked = requests.length;
  speak("en");
  assert.match(all(), /0 of 6 matches available on this page/);
  assert.equal(requests.length, asked);
  act(() => view.unmount());
});

test("the schema keeps its rule filter through a language change and shows raw class names", async () => {
  const { view, requests, all } = mount();
  await act(async () => requests[0].resolve(graph("ws", "Entity A")));
  act(() => byText(view, "Ontology").props.onClick());
  const relation = (target) => ({ source: "Service", relation: "uses", target, count: 1, example: null });
  await act(async () => requests[1].resolve({ workspace_id: "ws", query: "", match_count: 0, source_count: 1, structured_sources: 1,
    node_count: 2, edge_count: 2, sources: [], classes: [], relations: [relation("Library"), relation("Team")],
    ontology: { relation_rules: { state: "configured", count: 2 }, checks: [{ ...relation("Team"), status: "violation" }] } }));
  const rule = () => view.root.findAll((node) => node.type === "select" && node.props.className.includes("kg-schema__rule"))[0];
  act(() => rule().props.onChange({ target: { value: "violation" } }));
  assert.match(all(), /1 of 2 patterns/);
  speak("de");
  assert.equal(rule().props.value, "violation");
  assert.match(all(), /1 von 2 Mustern/);
  assert.match(all(), /Regelstatus · Verstoß/);
  assert.match(all(), /Service.*Uses.*Team/);
  assert.equal(requests.length, 2);
  act(() => view.unmount());
});

test("group names, Expand notes and counts in German keep the entity's name and the group's key", () => {
  const nodes = ["Hub", "A", "B"].map((id) => ({ id, display_name: id, node_type: "entity" }));
  const grouping = structureGroups(nodes, [{ source: "Hub", target: "A" }, { source: "Hub", target: "B" }]);
  assert.equal(groupNames(grouping, "en"), undefined);
  assert.equal(groupNames(grouping, "de").get("around Hub"), "um Hub");
  assert.equal(grouping.groupOf.get("A"), "around Hub");
  assert.equal(expandNoteText({ kind: "added", name: "Hub", count: 2, truncated: true }, "de"), "2 neu um Hub · für mehr erneut erweitern");
  assert.equal(countLine({ entities: 1, relationships: 0 }, "de"), "1 Entität · 0 Beziehungen");
});
