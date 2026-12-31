// rendered through a transpile + vm harness (no browser; layout itself is unverified here).
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import * as api from "../../src/features/workspaceKnowledge/workspaceKnowledgeApi.ts";
import * as request from "../../src/features/workspaceKnowledge/workspaceKnowledgeRequest.ts";
import * as presenter from "../../src/features/workspaceKnowledge/knowledgeSearchPresenter.ts";
import * as entryModel from "../../src/features/knowledge/knowledgeEntryModel.ts";
import * as entryStatus from "../../src/features/knowledge/knowledgeEntryStatus.ts";
import * as searchFacets from "../../src/features/workspaceKnowledge/search/searchFacets.ts";
import * as searchFamilies from "../../src/admin/components/workspaceKnowledge/search/searchFamilies.ts";
import * as snippet from "../../src/admin/components/workspaceKnowledge/search/snippet.ts";
import * as searchProgress from "../../src/admin/components/workspaceKnowledge/search/searchProgress.ts";
import * as askInChat from "../../src/admin/components/workspaceKnowledge/search/askInChat.ts";
import * as answerApi from "../../src/admin/components/workspaceKnowledge/search/answerApi.ts";
import * as localeTime from "../../src/features/format/localeTime.ts";
import * as dateTime from "../../src/features/format/dateTime.ts";
import * as SidePanel from "../../src/layout/SidePanel.ts";
import * as connectorFreshness from "../../src/features/workspaceKnowledge/connectorFreshness.ts";
import * as searchStartModel from "../../src/admin/components/workspaceKnowledge/search/searchStartModel.ts";
import * as factSourceLink from "../../src/features/workspaceKnowledge/factSourceLink.ts";
import * as installedKnowledge from "../../src/features/providers/installedKnowledge.ts";
import * as connectorPresence from "../../src/features/connectors/connectorPresence.ts";
import * as i18n from "../../src/i18n/index.ts";
import * as searchText from "../../src/admin/components/workspaceKnowledge/search/searchText.ts";
import * as relevanceText from "../../src/admin/components/workspaceKnowledge/search/relevanceText.ts";
import * as filterOptions from "../../src/admin/components/workspaceKnowledge/search/filterOptions.ts";
import * as evidenceLink from "../../src/admin/components/workspaceKnowledge/search/evidenceLink.ts";
const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const src = fileURLToPath(new URL("../../src/", import.meta.url));
const modules = { localeTime, factSourceLink, workspaceKnowledgeApi: api, workspaceKnowledgeRequest: request, knowledgeSearchPresenter: presenter, knowledgeEntryModel: entryModel,
  knowledgeEntryStatus: entryStatus, searchFacets, searchFamilies, snippet, searchProgress, askInChat, answerApi, dateTime, SidePanel, connectorFreshness,
  searchStartModel, searchText, relevanceText, filterOptions, evidenceLink,
  connectorPresence, installedKnowledge,
  // The localization contract, imported as src/i18n/index.
  index: i18n };

// Loads a .tsx component; relative imports resolve to stubs, the pure modules above or further .tsx files.
function load(file, stubs) {
  const exports = {};
  const output = ts.transpileModule(fs.readFileSync(path.join(src, file), "utf8"),
    { compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX } }).outputText;
  vm.runInNewContext(output, { exports, require(name) {
    if (!name.startsWith(".")) return require(name);
    if (name.endsWith(".css")) return {};
    const base = path.basename(name);
    if (stubs[base]) return stubs[base];
    if (modules[base]) return modules[base];
    const target = path.join(path.dirname(file), `${name}.tsx`);
    if (fs.existsSync(path.join(src, target))) return load(target, stubs);
    throw new Error(`unexpected import ${name} from ${file}`);
  } });
  return exports;
}

function searchStub() {
  const state = { busy: false, error: null, query: "", result: null, calls: [] };
  // Bodies are built inside the vm realm; a JSON copy compares them by value.
  state.submit = async (body) => { state.calls.push(JSON.parse(JSON.stringify(body))); };
  return { state, stubs: {
    useKnowledgeSearch: { useKnowledgeSearch: () => state },
    KnowledgeEntryOverview: { KnowledgeEntryOverview: () => null },
    useKnowledgeEntryOverview: { useKnowledgeEntryOverview: () => ({ listing: null }) },
  } };
}

function renderSearch(state, stubs, showOverview = false) {
  const { KnowledgeSearchPanel } = load("admin/components/workspaceKnowledge/KnowledgeSearchPanel.tsx", stubs);
  let view;
  act(() => { view = TestRenderer.create(createElement(KnowledgeSearchPanel, { workspaceId: "w1", showOverview })); });
  return view;
}
const text = (node) => node.children.map((child) => (typeof child === "string" ? child : text(child))).join("");
const button = (view, label) => view.root.findAll((n) => n.type === "button" && text(n).startsWith(label))[0];

export { act, button, load, renderSearch, searchStub, text };
