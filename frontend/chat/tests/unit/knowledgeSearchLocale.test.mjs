// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeSearchLocale.test.mjs
// Knowledge → Search in German: the wording follows the language at once; titles, passages, products, versions and
// server messages stay as they are.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { afterEach, test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import * as i18n from "../../src/i18n/index.ts";
import { askInChatDraft } from "../../src/admin/components/workspaceKnowledge/search/askInChat.ts";
import { answerStateText } from "../../src/admin/components/workspaceKnowledge/search/answerApi.ts";
import { relevanceText } from "../../src/admin/components/workspaceKnowledge/search/relevanceText.ts";
import { searchTimingText } from "../../src/admin/components/workspaceKnowledge/search/searchProgress.ts";
import {
  availabilityList, availabilityText, matchText, metaText, openInText, placeText, refusalText, scopeText,
} from "../../src/admin/components/workspaceKnowledge/search/searchText.ts";
import { KNOWLEDGE_STORAGE_GUIDE } from "../../src/features/workspaceKnowledge/knowledgeSearchPresenter.ts";
import { act, byTestId, server, SRC, text, tick } from "./settingsRenderHarness.mjs";

const require = createRequire(import.meta.url);
const ts = require("typescript");

afterEach(() => i18n.setLocale("en"));

const hit = (key, extra = {}) => ({
  evidence_key: key, text: `Rotate credentials ${key}.`, citation: "", source_title: `Doc ${key}`, source_url: null, products: [],
  version: null, kind: null, pages: null, section: null, found_by: ["lexical", "vector"], relevance: null, similarity: null, ...extra,
});

test("German wording keeps names, sections, products and versions as data", () => {
  assert.equal(scopeText("de", { mode: "lexical", products: ["billing"], version: "2.0" }),
    "Dieser Workspace und mit ihm geteiltes Wissen · billing 2.0 · Nur Stichwörter");
  assert.equal(matchText("de", hit("a"), ["rotate"]), "Gefunden über Stichwörter und ähnliche Bedeutung; enthält „rotate“");
  assert.equal(matchText("de", hit("a", { found_by: [] }), ["rotate"]), "");
  assert.equal(placeText("de", hit("a", { section: "Doc a > Setup", pages: [4, 5], lines: [7, 7] })), "§ Setup · S. 4–5 · Zeile 7");
  assert.equal(metaText("de", hit("a", { bound: true, workspace: "Team B", products: ["billing"], version: "2.0" })), "Geteilt aus Team B · billing · 2.0");
  assert.equal(openInText("de", "confluence"), "In Confluence öffnen");
  assert.equal(openInText("de", ""), "Quelle öffnen");
  assert.equal(searchTimingText({ total: 3200, lexical: 200 }, "de"), "Gefunden in 3,2 s (Stichwörter 0,2 s)");
  assert.equal(answerStateText("no_answer", "de"), "Keine Antwort aus diesen Textstellen.");
  assert.equal(askInChatDraft("Wie?", [hit("a")], "de"), "Wie?\n\nDiese Quellen aus der Wissenssuche verwenden:\n1. Doc a");
  const rows = availabilityList("de", { lexical: "ok", brand_new: "odd_state" });
  assert.deepEqual(rows.map((row) => [row.label, row.state]), [["Stichwortsuche", "Verfügbar"], ["Brand new", "Odd state"]]);
  assert.equal(availabilityText("de", rows), "1 von 2 verfügbar");
});

test("refusals and the reranker's state keep their rules in German", () => {
  assert.equal(refusalText("de", "needs_configuration", true).link.href, KNOWLEDGE_STORAGE_GUIDE);
  assert.equal(refusalText("de", "needs_configuration", false).link, undefined, "a member gets no installation step");
  assert.match(refusalText("de", "unavailable", true).title, /nicht erreichbar/);
  assert.equal(refusalText("de", "other", true), null);
  const settings = { reranker: { state: "needs_configuration", hold_reason: "region_missing" },
    data_classification: { effective: "internal", source: "workspace" } };
  const held = relevanceText("de", settings, undefined);
  assert.equal(held.active, false);
  assert.match(held.text, /^Relevanzsortierung nicht verfügbar: .*AWS-Region/);
  assert.equal(held.classification, "Datenklassifizierung: internal (für diesen Workspace gesetzt).");
  assert.doesNotMatch(relevanceText("de", settings, "denied").text, /Region/, "another state's reason never explains this one");
  assert.equal(relevanceText("de", settings, "ok").text, "Relevanzsortierung aktiv.");
  assert.equal(relevanceText("de", null, undefined), null);
});

// Every module is the real one; only src/i18n is shared with this file, so the test can switch the language.
function loadPanel(fetch) {
  const cache = new Map([[path.join(SRC, "i18n/index.ts"), { exports: i18n }]]);
  const window = { location: { origin: "http://localhost", search: "", href: "http://localhost/chat" }, setTimeout: () => 0,
    localStorage: { getItem: () => null, setItem() {} } };
  const document = { activeElement: null, addEventListener() {}, removeEventListener() {}, querySelector: () => null };
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), { fileName: file, compilerOptions: {
      module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true, target: ts.ScriptTarget.ES2022,
    } }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(output, { module, exports: module.exports, console, URL, URLSearchParams, FormData, fetch, window, document,
      setTimeout, clearTimeout, setInterval, clearInterval,
      require: (name) => {
        if (name.endsWith(".css")) return {};
        if (name.startsWith(".")) {
          const base = path.resolve(path.dirname(file), name);
          for (const ext of [".tsx", ".ts"]) if (fs.existsSync(base + ext)) return loadFile(base + ext);
        }
        return require(name);
      } });
    return module.exports;
  };
  return loadFile(path.join(SRC, "admin/components/workspaceKnowledge/KnowledgeSearchPanel.tsx")).KnowledgeSearchPanel;
}

test("the page changes language in place: query, results and answer stay, and nothing is requested again", async () => {
  const evidence = [hit("a", { products: ["billing"], changed_at: "2024-03-12T08:00:00Z" }), hit("b", { products: ["ledger"] })];
  const srv = server((call) => {
    if (call.url.endsWith("/search")) return { status: 200, body: { evidence, mode_states: { lexical: "ok" } } };
    if (call.url.endsWith("/answer")) return { status: 200, body: { state: "ok", sentences: [{ text: "Rotate monthly.", cites: ["a"] }] } };
    return { status: 200, body: {} };
  });
  const Panel = loadPanel(srv.fetch);
  let view;
  await act(async () => { view = TestRenderer.create(createElement(Panel, { workspaceId: "w1", showOverview: false })); });
  const input = () => view.root.findByProps({ type: "text" });
  act(() => input().props.onChange({ target: { value: "credentials" } }));
  await act(async () => { view.root.findByType("form").props.onSubmit({ preventDefault() {} }); });
  await tick();
  await tick();
  assert.equal(text(view.root.findByType("h2")), "2 source passages for “credentials”");
  const requests = srv.calls.length;

  await act(async () => i18n.setLocale("de"));
  await tick();
  assert.equal(srv.calls.length, requests, "a language change asks the server nothing");
  assert.equal(text(view.root.findByType("h2")), "2 Textstellen zu „credentials“");
  assert.equal(input().props.value, "credentials");
  assert.equal(input().props.placeholder, "Frage stellen");
  assert.equal(text(byTestId(view, "search-filters-toggle")[0]), "Filter");
  assert.equal(byTestId(view, "answer-cite")[0].props["aria-label"], "Quelle 1: Doc a");
  const page = text(view.root);
  assert.match(page, /Rotate monthly\./, "the answer is data");
  assert.match(page, /Rotate credentials a\./, "a passage is data");
  assert.match(page, /empfangen 12\. März 2024/);
  assert.doesNotMatch(page, /Search|Preview|Found|Filters|Ask in chat|Cited sources|Related entities|Available/);

  await act(async () => i18n.setLocale("en"));
  assert.equal(text(view.root.findByType("h2")), "2 source passages for “credentials”");
  act(() => view.unmount());
});
