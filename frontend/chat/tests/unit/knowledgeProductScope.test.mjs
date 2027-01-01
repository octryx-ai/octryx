// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeProductScope.test.mjs
//
// Relationships and Changes start from a product that really has a version, at its newest one; an explicit choice is
// kept, and a missing version is said with its next step instead of an empty page.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, byTestId, text, tick } from "./settingsRenderHarness.mjs";
import { all, createAsync, noop, plain } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const PRODUCTS = { alpha: [""], beta: ["", "1.0", "10.0", "9.0"], gamma: ["2.0", "2.0-rc1"] };

async function relationships(products, search = "", canManageSources = true) {
  const language = loadStubbed("i18n/index.ts", []);
  const asked = [];
  const opened = [];
  const api = { products: async () => ({ products }), graphStatus: async () => ({ episodes: 3, pending_revisions: 0, readable: true, extractable: true }),
    changes: async (_, body) => { asked.push(plain(body)); return { state: "ok", versions: [], episodes: 3, facts: [] }; } };
  const window = { location: { href: `https://octryx.test/chat${search}`, search, origin: "https://octryx.test" }, history: { state: null, replaceState: noop },
    addEventListener: noop, removeEventListener: noop };
  const { KnowledgeRelationshipsPanel } = loadStubbed("chat/knowledge/KnowledgeRelationshipsPanel.tsx", [], { window },
    { "/i18n/index": language, "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api } });
  const view = await createAsync(createElement(KnowledgeRelationshipsPanel, { canManageSources, workspaceId: "w1", filter: { text: "", type: "", origin: "" }, entity: "",
    onSelectEntity: noop, onFacts: noop, onBusy: noop, onOpen: (tab) => opened.push(tab) }));
  await tick();
  return { view, asked, opened, language, scope: () => all(view, "select").map((node) => node.props.value) };
}

async function changes(products) {
  const asked = [];
  const extracted = [];
  const api = { products: typeof products === "function" ? products : async () => ({ products }),
    graphStatus: async () => ({ episodes: 3, pending_revisions: 0 }), extractGraph: async (...args) => { extracted.push(args); return {}; },
    changes: async (_, body) => { asked.push(plain(body)); return { state: "ok", versions: [], episodes: 3, facts: [] }; } };
  const { KnowledgeChangesPanel } = loadStubbed("admin/components/workspaceKnowledge/KnowledgeChangesPanel.tsx", [], {},
    { "/workspaceKnowledgeApi": { workspaceKnowledgeApi: api } });
  const view = await createAsync(createElement(KnowledgeChangesPanel, { workspaceId: "w1" }));
  await tick();
  return { view, asked, extracted, scope: () => all(view, "input").slice(0, 3).map((node) => node.props.value),
    enter: (index, value) => act(() => { all(view, "input")[index].props.onChange({ target: { value } }); }) };
}

test("the usable versions are trimmed, listed once and ordered by number; an unknown product has none", () => {
  const { latestVersion, versionsOf } = loadStubbed("features/workspaceKnowledge/productVersions.ts", []);
  const products = { beta: ["10.0", " 9.0 ", "", "9.0", " ", "1.0"] };
  assert.deepEqual(plain(versionsOf(products, "beta")), ["1.0", "9.0", "10.0"]);
  assert.equal(latestVersion(products, "beta"), "10.0");
  assert.deepEqual(plain(versionsOf(products, "toString")), []);
  assert.equal(latestVersion(products, "missing"), "");
});

test("Relationships skips a product without versions and asks for the newest version by number", async () => {
  const page = await relationships(PRODUCTS);
  assert.deepEqual(page.scope(), ["beta", "10.0"]);
  assert.deepEqual([page.asked[0].product, page.asked[0].to_version], ["beta", "10.0"]);
  assert.match(text(page.view.root), /Showing beta 10\.0, the first product with a version/);
  const versions = all(page.view, "select")[1].findAll((node) => node.type === "option").map(text);
  assert.deepEqual(versions, ["Choose a version", "1.0", "9.0", "10.0"], "no empty version is offered");
});

test("Relationships keeps a valid linked choice and says when a linked version is gone", async () => {
  const linked = await relationships(PRODUCTS, "?explore_product=beta&explore_version=1.0");
  assert.deepEqual(linked.scope(), ["beta", "1.0"]);
  assert.doesNotMatch(text(linked.view.root), /Showing|not available/);
  const gone = await relationships(PRODUCTS, "?explore_product=gamma&explore_version=7");
  assert.deepEqual(gone.scope(), ["gamma", "2.0"]);
  assert.match(text(gone.view.root), /linked version “7” is not available. Showing 2\.0 instead/);
});

test("Relationships names a missing version with one action and asks nothing", async () => {
  const chosen = await relationships(PRODUCTS, "?explore_product=alpha");
  assert.deepEqual(chosen.scope(), ["alpha", ""], "the explicit product is kept");
  assert.match(text(chosen.view.root), /No document of alpha carries a version/);
  const none = await relationships({ alpha: [""] });
  assert.deepEqual(none.scope(), ["", ""]);
  assert.match(text(none.view.root), /No product in this workspace has a version yet/);
  await act(async () => { button(none.view, "Open Sources").props.onClick(); });
  assert.deepEqual(none.opened, ["workspaceKnowledge"]);
  assert.deepEqual([chosen.asked, none.asked], [[], []]);
});

test("Changes suggests the workspace's own product and range and extracts nothing by itself", async () => {
  const page = await changes(PRODUCTS);
  assert.deepEqual(page.scope(), ["beta", "9.0", "10.0"]);
  assert.match(text(byTestId(page.view, "changes-scope")[0]), /Suggested from this workspace: beta 10\.0/);
  page.enter(0, "gamma");
  assert.deepEqual(page.scope(), ["gamma", "", "2.0"], "a release candidate of the same version is no earlier version");
  assert.deepEqual([page.asked, page.extracted], [[], []]);
});

test("Changes names its filter briefly and keeps the extraction scope", async () => {
  const { view } = await changes(PRODUCTS);
  const filter = all(view, "label").find((node) => /Only typed change records/.test(text(node)));
  assert.equal(text(filter).trim(), "Only typed change records");
  assert.match(text(view.root), /Extraction runs governed model calls for every section of the product version/);
});

test("Changes keeps what was entered before the products arrive, cleared fields included", async () => {
  let arrive;
  const page = await changes(() => new Promise((resolve) => { arrive = resolve; }));
  assert.deepEqual(page.scope(), ["", "", ""]);
  page.enter(0, "custom");
  page.enter(1, "");
  page.enter(2, "5.1");
  await act(async () => { arrive({ products: PRODUCTS }); });
  assert.deepEqual(page.scope(), ["custom", "", "5.1"]);
  await act(async () => { all(page.view, "form")[0].props.onSubmit({ preventDefault: noop }); });
  assert.deepEqual([page.asked[0].product, page.asked[0].from_version, page.asked[0].to_version], ["custom", null, "5.1"]);
});

test("Changes invents no product when none has a version or the list cannot be loaded", async () => {
  const none = await changes({ alpha: [""] });
  assert.deepEqual(none.scope(), ["", "", ""]);
  assert.match(text(byTestId(none.view, "changes-scope")[0]), /No product in this workspace has a version yet.*Open Sources/);
  assert.equal(button(none.view, "Show changes").props.disabled, true);
  const failed = await changes(async () => { throw new Error("Down."); });
  assert.match(text(byTestId(failed.view, "changes-scope")[0]), /could not be loaded. Enter a product and version by hand/);
  failed.enter(0, "custom");
  failed.enter(2, "1.0");
  assert.equal(button(failed.view, "Show changes").props.disabled, false);
});

test("readers can return to search without being sent to restricted Sources", async () => {
  const reader = await relationships({ alpha: [""] }, "", false);
  assert.deepEqual(all(reader.view, "button").map(text), ["Search documents"]);
  act(() => reader.language.setLocale("de"));
  assert.match(text(reader.view.root), /Kein Produkt hat eine Versionsangabe/);
  await act(async () => button(reader.view, "Dokumente durchsuchen").props.onClick());
  assert.deepEqual(reader.opened, ["knowledgeLibrary"]);
  assert.deepEqual(reader.asked, []);
  act(() => reader.view.unmount());
});
