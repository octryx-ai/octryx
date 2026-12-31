// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20graph.test.mjs
//
// Explore and the workspace schema: text matches, entities and evidenced relationships stay apart, a shared link and
// every way back restore what was selected, and an incomplete answer says so.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import * as model from "../../src/chat/knowledge/explore/exploreModel.ts";
import { incompleteNote } from "../../src/admin/components/entityGraph/entityGraphPresentation.ts";
import { graph, harness } from "./entityGraphHarness.mjs";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");
const text = (node) => (node == null ? "" : typeof node === "string" ? node : Array.isArray(node) ? node.map(text).join("")
  : (node.children || []).map(text).join(""));
const settle = async () => {
  for (let i = 0; i < 5; i += 1) await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
};

function loader(extra) {
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(output, {
      module, exports: module.exports, console, Date, URL, URLSearchParams, Error, Intl, setTimeout, clearTimeout,
      FormData: class {}, ...extra,
      require: (name) => {
        if (name.endsWith(".css")) return {};
        if (name.endsWith("/adminNavigation")) return { useAdminNavigation: () => ({ openAdminTab: (tab) => extra.opened?.push(tab) }) };
        if (name.endsWith("/AdminEntityGraphViews")) return { AdminEntityGraphViews: (props) => { extra.graphProps?.push(props); return null; } };
        if (name.startsWith(".")) {
          const base = path.resolve(path.dirname(file), name);
          for (const ext of [".tsx", ".ts"]) if (fs.existsSync(base + ext)) return loadFile(base + ext);
        }
        return require(name);
      },
    });
    return module.exports;
  };
  return (relative) => loadFile(path.join(SRC, relative));
}

const fact = (subject, relation, object, statement, extra = {}) => ({
  subject, relation, object, fact: statement, version: "2.0", citation: `${subject} guide (p. 4)`, source_title: `${subject} guide`,
  source_url: null, section: null, ...extra,
});
const FACTS = [
  fact("Scheduler", "REQUIRES", "Queue", "Scheduler requires Queue"),
  fact("Queue", "REQUIRES", "Storage", "Queue requires Storage for retry limits", { source_url: "https://docs.example.test/queue" }),
  fact("Gateway", "DEPRECATED", "Release notes", "The Gateway setting is deprecated; Queue users are not affected"),
];
const BASE = "https://octryx.test/chat?area=knowledge&tab=knowledgeRelationships";

async function explore({ href = BASE, answer = () => ({ state: "ok", versions: [], episodes: 5, facts: FACTS }), status = {} } = {}) {
  const asked = [];
  const opened = [];
  const graphProps = [];
  const win = {
    location: { href, search: new URL(href).search, origin: "https://octryx.test" },
    history: { state: null, replaceState: (_s, _t, next) => { win.location.href = next; win.location.search = new URL(next).search; } },
    addEventListener() {}, removeEventListener() {},
  };
  const fetch = async (url, init) => {
    const address = String(url);
    let body = {};
    let failed = false;
    if (address.endsWith("/products")) body = { products: { Alpha: ["1.0", "2.0"], Beta: ["1.0", "2.0"] } };
    else if (address.endsWith("/graph")) body = { episodes: 5, pending_revisions: 0, readable: true, extractable: true, ...status };
    else if (address.endsWith("/changes")) {
      asked.push(JSON.parse(init.body));
      body = answer(asked.at(-1), asked.length);
      failed = body === null;
    }
    return { ok: !failed, status: failed ? 503 : 200, headers: { get: () => "application/json" },
      json: async () => body ?? {}, text: async () => JSON.stringify(body ?? {}) };
  };
  const document = { activeElement: null, addEventListener() {}, removeEventListener() {} };
  const { KnowledgeExplorePage } = loader({ fetch, window: win, document, opened, graphProps })("chat/knowledge/explore/KnowledgeExplorePage.tsx");
  const props = (view) => ({ workspaceId: "w1", view, isAdmin: true, projects: [], onWorkspaceChange() {} });
  let tree;
  await act(async () => { tree = TestRenderer.create(createElement(KnowledgeExplorePage, props("list"))); });
  await settle();
  const byId = (id) => tree.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id)[0];
  const press = async (label, within = tree.root) => {
    const found = within.findAll((node) => node.type === "button" && text(node) === label)[0];
    assert.ok(found, `button "${label}"`);
    await act(async () => found.props.onClick({ stopPropagation() {} }));
    await settle();
  };
  return {
    tree, asked, opened, graphProps, press, param: (name) => new URL(win.location.href).searchParams.get(name),
    panel: () => byId("explore-entity"),
    rows: () => tree.root.findAll((node) => node.type === "tr" && node.props["data-row-key"]),
    show: async (view) => { await act(async () => tree.update(createElement(KnowledgeExplorePage, props(view)))); await settle(); },
  };
}

test("a name match, a statement match and a server match are told apart; a loose mention is no relationship", () => {
  assert.equal(model.relationshipMatch(FACTS[0], "queue"), "name");
  assert.equal(model.relationshipMatch(FACTS[1], "retry limits"), "statement");
  assert.equal(model.relationshipMatch(FACTS[0], "background jobs"), "related");
  assert.equal(model.relationshipMatch(FACTS[0], " "), null);
  assert.equal(model.connectsEntity(FACTS[0], "queue"), true);
  assert.equal(model.connectsEntity(FACTS[2], "Release notes"), false, "the extra target of a one-subject change proves nothing");
  assert.equal(model.mentionsEntity(FACTS[2], "Queue"), true);
  assert.equal(model.mentionsEntity(FACTS[2], "Gate"), false, "part of a word is not a mention");
  assert.equal(model.mentionsEntity(FACTS[0], "Queue"), false, "an end of the relationship is not a mere mention");
});

test("results the server found by meaning stay listed and are labelled", async () => {
  const page = await explore({ href: `${BASE}&explore_q=retry%20limits` });
  assert.equal(page.asked[0].query, "retry limits");
  assert.equal(page.rows().length, 3);
  assert.match(text(page.rows()[0]), /Term in statement/);
  assert.match(text(page.rows()[1]), /Related, term not in text/);
});

test("without a match the active filters are named and can be reset", async () => {
  const page = await explore({ href: `${BASE}&explore_type=REMOVED&explore_origin=jira&explore_entity=Queue` });
  const empty = text(page.tree.toJSON());
  assert.match(empty, /No relationship matches kind “removed” · origin “Jira”/);
  assert.equal(page.param("explore_type"), "REMOVED", "a kind that is not loaded stays an active filter");
  await page.press("Reset filters");
  assert.equal(page.rows().length, 3);
  assert.equal(page.param("explore_type"), null);
  assert.equal(page.param("explore_entity"), "Queue");
});

test("a shared link opens the same product, version and entity", async () => {
  const page = await explore({ href: `${BASE}&explore_product=Beta&explore_version=1.0&explore_changes=1&explore_entity=Queue` });
  assert.deepEqual([page.asked[0].product, page.asked[0].to_version, page.asked[0].changes_only], ["Beta", "1.0", true]);
  assert.match(text(page.panel()), /Queue/);
  const gone = await explore({ href: `${BASE}&explore_product=Gone&explore_version=9` });
  assert.equal(gone.asked[0].product, "Alpha");
  assert.match(text(gone.tree.toJSON()), /The linked product “Gone” is not available/);
});

test("the entity panel separates evidenced relationships from mentions and steps back to the previous entity", async () => {
  const page = await explore({ href: `${BASE}&explore_entity=Queue` });
  const shown = text(page.panel());
  assert.match(shown, /2 relationships/);
  assert.match(shown, /Text mentions \(1\)/);
  assert.match(shown, /Queue requires Storage for retry limits/, "the evidence statement is readable, not only a tooltip");
  await page.press("Storage", page.panel());
  assert.equal(page.param("explore_entity"), "Storage");
  await page.press("Back to Queue", page.panel());
  assert.equal(page.param("explore_entity"), "Queue");
  assert.doesNotMatch(text(page.panel()), /Back to/);
});

test("an unsafe source address is never a link, and a relationship without a source is set apart", async () => {
  const facts = [
    fact("Queue", "REQUIRES", "Cache", "Queue requires Cache", { source_url: "javascript:alert(1)" }),
    fact("Queue", "REQUIRES", "Disk", "Queue requires Disk", { citation: "", source_title: "" }),
  ];
  const page = await explore({ href: `${BASE}&explore_entity=Queue`, answer: () => ({ state: "ok", versions: [], episodes: 1, facts }) });
  assert.equal(page.tree.root.findAll((node) => node.type === "a" && String(node.props.href).startsWith("javascript")).length, 0);
  assert.match(text(page.panel()), /Without a source \(1\)/);
});

test("a failed request does not leave the previous rows under the new filter", async () => {
  const page = await explore({ answer: (_body, count) => (count === 2 ? null : { state: "ok", versions: [], episodes: 5, facts: FACTS }) });
  assert.equal(page.rows().length, 3);
  const toggle = page.tree.root.findByProps({ type: "checkbox" });
  await act(async () => toggle.props.onChange({ target: { checked: true } }));
  await settle();
  assert.equal(page.rows().length, 0);
  await page.press("Try again");
  assert.equal(page.rows().length, 3);
  assert.equal(page.asked.at(-1).changes_only, true);
});

test("sources still waiting and the list limit are stated", async () => {
  const many = Array.from({ length: 200 }, (_, index) => fact(`Item ${index}`, "REQUIRES", "Queue", ""));
  const page = await explore({ status: { pending_revisions: 3 }, answer: (body) => ({ state: "ok", versions: [], episodes: 5, facts: many.slice(0, body.limit) }) });
  assert.match(text(page.tree.toJSON()), /3 documents are waiting for extraction, so relationships may be missing/);
  for (let i = 0; i < 6; i += 1) await page.press("Show more");
  assert.match(text(page.tree.toJSON()), /stops at 200 relationships/);
});

test("back from Show in graph keeps the entity and restores the term it replaced", async () => {
  const page = await explore({ href: `${BASE}&explore_q=retry&explore_type=REQUIRES&explore_entity=Queue` });
  await page.press("Show in graph");
  assert.equal(page.param("explore_q"), "Queue");
  await page.show("graph");
  assert.equal(page.graphProps.at(-1).selectName, "Queue");
  await act(async () => page.graphProps.at(-1).onShowList());
  assert.equal(page.opened.at(-1), "knowledgeRelationships");
  assert.deepEqual([page.param("explore_q"), page.param("explore_type"), page.param("explore_entity")], ["retry", null, "Queue"]);
});

const relation = (source, name, target) => ({ source, relation: name, target, count: 1,
  example: { node_id: `${source}-id`, from: `${source} A`, to: `${target} B`, citation: "Guide p. 4" } });

test("the schema puts violations first, states unchecked patterns and comes back as it was left", async () => {
  const { Panel, requests } = harness();
  let view;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "ws" })); });
  await act(async () => requests[0].resolve(graph("ws", "Entity A")));
  const press = (label) => act(async () => view.root.findAll((node) => node.type === "button" && text(node) === label)[0].props.onClick());
  const section = () => view.root.findByProps({ "aria-label": "Workspace schema" });
  const summaries = () => section().findAllByType("summary").map(text);
  const relations = [relation("Service", "uses", "Library"), relation("Service", "owns", "Team")];
  const schema = { workspace_id: "ws", query: "", match_count: 0, source_count: 1, structured_sources: 1, node_count: 3, edge_count: 2,
    sources: [], classes: [], relations, ontology: { relation_rules: { state: "configured", count: 1 },
      checks: [{ ...relations[1], status: "violation" }] } };
  await press("Ontology");
  await act(async () => requests.at(-1).resolve(schema));
  assert.match(summaries()[0], /Owns.*Violation/);
  assert.match(summaries()[1], /Uses.*Not checked/);

  const search = () => section().findByProps({ type: "search" });
  await act(async () => search().props.onChange({ target: { value: "team" } }));
  const row = () => section().findAllByType("details")[0];
  await act(async () => row().props.onToggle({ currentTarget: { open: true } }));
  await press("Explore source node");
  assert.equal(section().findAllByType("details").length, 0);
  await press("Back to schema");
  await act(async () => requests.filter((request) => request.url.includes("/graph/schema")).at(-1).resolve(schema));
  assert.equal(search().props.value, "team");
  assert.equal(summaries().length, 1);
  assert.equal(row().props.open, true);
  assert.equal(section().findAll((node) => node.type === "button" && text(node) === "Back to schema").length, 0);
  act(() => view.unmount());
});

test("a graph that misses one store says so, and an unavailable one leads to the list", async () => {
  assert.equal(incompleteNote(null), "");
  assert.equal(incompleteNote({ state: "ok", layer_states: { extracted: "ok", structured: "not_extracted" } }), "");
  assert.match(incompleteNote({ state: "ok", layer_states: { extracted: "timeout", structured: "ok" } }), /Extracted relationships did not answer/);
  const { Panel, requests } = harness();
  let view;
  let listed = 0;
  act(() => { view = TestRenderer.create(createElement(Panel, { projectId: "ws", onShowList: () => { listed += 1; } })); });
  await act(async () => requests[0].resolve({ ...graph("ws", ""), state: "unavailable", nodes: [], stats: { shown_nodes: 0, shown_edges: 0, node_types: {} } }));
  await act(async () => view.root.findAll((node) => node.type === "button" && text(node) === "Show relationship list")[0].props.onClick());
  assert.equal(listed, 1);
  act(() => view.unmount());
});

test("the graph's reading paths keep text matches out of entities and relationships", () => {
  const load = loader({ window: { location: { origin: "https://octryx.test" } } });
  const { EntityGraphEntityList } = load("admin/components/entityGraph/EntityGraphEntityList.tsx");
  const entity = (id, matched) => ({ id, name: id, links: 1, selfLinks: 0, matched });
  let view;
  act(() => { view = TestRenderer.create(createElement(EntityGraphEntityList, {
    ranked: [entity("term", true), entity("Queue", true), entity("Guide", false)], mentionIds: new Set(["term", "Guide"]),
    bases: new Map([["Queue", "name"]]), query: "queue", selectedId: "", neighborIds: new Set(), searching: true, onSelect() {},
  })); });
  assert.deepEqual(view.root.findAllByType("h4").map(text), ["Matches (1)", "Text matches, not entities (2)"]);
  act(() => view.unmount());

  const { EntityGraphRelationships } = load("admin/components/entityGraph/EntityGraphRelationships.tsx");
  const node = (id, layer) => ({ id, display_name: id, node_type: "entity", layer });
  const edge = (id, source, target, extra) => ({ id, source, target, edge_type: "USES", description: "", ...extra });
  act(() => { view = TestRenderer.create(createElement(EntityGraphRelationships, { onSelect() {}, payload: {
    workspace_id: "ws", nodes: [node("Queue"), node("Storage"), node("Guide", "evidence")],
    edges: [edge("a", "Queue", "Storage"), edge("b", "Guide", "Queue", { layer: "evidence" })],
  } })); });
  assert.deepEqual(view.root.findAllByType("summary").map(text), ["All relationships in this view (1)", "Text mentions in this view (1)"]);
  assert.match(text(view.toJSON()), /No evidence reported/);
  act(() => view.unmount());
});

test("selecting a different graph node leaves the previous list trail behind", async () => {
  const page = await explore({ href: BASE + "&explore_entity=Queue" });
  await page.press("Storage", page.panel());
  await page.press("Show in graph");
  await page.show("graph");
  await act(async () => page.graphProps.at(-1).onSelectedName("New entity"));
  await page.show("list");
  assert.equal(page.param("explore_entity"), "New entity");
  assert.doesNotMatch(text(page.panel()), /Back to Queue/);
});
