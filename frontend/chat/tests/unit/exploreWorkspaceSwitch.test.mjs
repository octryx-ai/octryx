// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/exploreWorkspaceSwitch.test.mjs
//
// Explore keeps its search and selected entity in the address. They belong to one Workspace: another Workspace opens
// without them, while a direct link and a repeated choice of the same Workspace keep them.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { act, box, load } from "./renderGuardHarness.mjs";

const PAGE = "https://octryx.test/chat?area=knowledge&tab=knowledgeRelationships";
const EXPLORE = "&explore_q=alpha-term&explore_type=REQUIRES&explore_origin=jira&explore_entity=APPSRV&explore_entity_page=1";
const PROJECTS = [{ id: "ws-a", name: "Alpha", isDefault: true }, { id: "ws-b", name: "Beta" }];
const FACTS = [{ fact: "APPSRV requires Java SE 17", relation: "REQUIRES", subject: "APPSRV", object: "Java SE 17", version: "1.0",
  citation: "Admin guide (p. 7)", source_title: "Admin guide", source_url: null, section: null }];

function browser(href) {
  const target = new EventTarget();
  const stored = new Map();
  const win = {
    location: { href, search: new URL(href).search, origin: "https://octryx.test" },
    history: { state: null, replaceState(_state, _title, next) {
      win.location.href = String(next);
      win.location.search = new URL(next).search;
    } },
    localStorage: { getItem: (key) => stored.get(key) ?? null, setItem: (key, value) => stored.set(key, value),
      removeItem: (key) => stored.delete(key) },
    addEventListener: (...args) => target.addEventListener(...args),
    removeEventListener: (...args) => target.removeEventListener(...args),
    dispatchEvent: (event) => target.dispatchEvent(event),
    setTimeout, clearTimeout,
  };
  return win;
}

const settle = async () => {
  for (let i = 0; i < 5; i += 1) await act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });
};

async function open(href, view = "relationships") {
  const requests = [];
  const graphProps = [];
  const fetch = async (url, init) => {
    requests.push(`${url} ${init?.body ?? ""}`);
    const path = String(url);
    const body = path.endsWith("/products") ? { products: { Guide: ["1.0"] } }
      : path.endsWith("/graph") ? { episodes: 5, pending_revisions: 0, readable: true, extractable: true }
        : path.endsWith("/changes") ? { state: "ok", versions: ["1.0"], episodes: 5, facts: FACTS, counts: {} } : {};
    return { ok: true, status: 200, headers: { get: () => "application/json" }, json: async () => body, text: async () => JSON.stringify(body) };
  };
  const win = browser(href);
  const globals = { window: win, fetch, CustomEvent, FormData: class {},
    document: { activeElement: null, addEventListener() {}, removeEventListener() {} } };
  const activeWorkspace = load("features/workspace/activeWorkspace.ts", {}, globals);
  activeWorkspace.setActiveWorkspaceUser("u-alex");
  const { KnowledgeAreaPage } = load("chat/knowledge/KnowledgeAreaWorkspace.tsx", {
    activeWorkspace,
    adminNavigation: { useAdminNavigation: () => ({ openAdminTab() {} }) },
    useKnowledgePermissions: { useKnowledgePermissions: () => false },
    KnowledgeSearchPanel: { KnowledgeSearchPanel: box("search") },
    KnowledgeSourceInventory: { KnowledgeSourceInventory: box("sources") },
    KnowledgeResearchSourcesPanel: { KnowledgeResearchSourcesPanel: box("research") },
    AdminEntityGraphViews: { AdminEntityGraphViews: (props) => { graphProps.push(props); return createElement("div"); } },
  }, globals);
  let tree;
  await act(async () => { tree = TestRenderer.create(createElement(KnowledgeAreaPage, { projects: PROJECTS, view, isAdmin: true })); });
  await settle();
  return {
    win, requests, graphProps,
    store: async (id) => { await act(async () => activeWorkspace.storeWorkspacePreference(id)); await settle(); },
    panels: () => tree.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === "explore-entity"),
    exploreParams: () => Array.from(new URL(win.location.href).searchParams.keys()).filter((key) => key.startsWith("explore_")),
    unmount: () => act(() => tree.unmount()),
  };
}

test("another Workspace opens without the previous Explore search and entity", async () => {
  const page = await open(`${PAGE}&workspace_id=ws-a${EXPLORE}`);
  assert.equal(page.panels().length, 1);
  assert.ok(page.requests.some((request) => request.includes("ws-a") && request.includes("alpha-term")));

  await page.store("ws-b");
  assert.equal(page.panels().length, 0, "no entity of the previous Workspace");
  assert.deepEqual(page.exploreParams(), []);
  const asked = page.requests.filter((request) => request.includes("ws-b"));
  assert.ok(asked.some((request) => request.includes("/changes")), "the new Workspace loads its own list");
  assert.ok(asked.every((request) => !/alpha-term|APPSRV/.test(request)));
  assert.equal(new URL(page.win.location.href).searchParams.get("tab"), "knowledgeRelationships", "the page stays");
  page.unmount();
});

test("the graph gets neither term nor entity, also when the first Workspace was only the default", async () => {
  const page = await open(`${PAGE.replace("knowledgeRelationships", "knowledgeGraph")}${EXPLORE}`, "graph");
  assert.equal(page.graphProps.at(-1).projectId, "ws-a");
  assert.equal(page.graphProps.at(-1).selectName, "APPSRV");
  await act(async () => page.graphProps.at(-1).setProjectId("ws-b"));
  await settle();
  const other = page.graphProps.filter((props) => props.projectId === "ws-b");
  assert.ok(other.length);
  assert.ok(other.every((props) => props.query === "" && props.selectName === ""));
  assert.deepEqual(page.exploreParams(), []);
  page.unmount();
});

test("a direct link opens its entity, and storing the same Workspace again keeps it", async () => {
  const page = await open(`${PAGE}&workspace_id=ws-b&explore_entity=APPSRV`);
  assert.equal(page.panels().length, 1);
  await page.store("ws-b");
  assert.equal(page.panels().length, 1);
  assert.deepEqual(page.exploreParams(), ["explore_entity"]);
  assert.ok(page.requests.every((request) => !request.includes("ws-a")));
  page.unmount();
});
