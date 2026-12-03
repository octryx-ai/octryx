// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/agentChecks.test.mjs
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { approveBlocker, bodyOf, fromConvention, scopeWords } from "../../src/chat/coding/governance/agentChecksModel.ts";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");
const text = (node) => (typeof node === "string" ? node : (node.children || []).map(text).join(""));
const byTestId = (view, id) => view.root.findAll((node) => node.props["data-testid"] === id);
const tick = () => act(async () => { await new Promise((resolve) => setTimeout(resolve, 0)); });

function load(relative, extra = {}) {
  const cache = new Map();
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    assert.ok(fs.readdirSync(path.dirname(file)).includes(path.basename(file)), `no file with this exact case: ${file}`);
    const output = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(output, {
      module, exports: module.exports, console, Date, URL, URLSearchParams, Error, Number, Object, Math, Promise, Intl,
      encodeURIComponent, FormData, setInterval, clearInterval, setTimeout, CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init?.detail; } },
      ...extra,
      require: (name) => {
        if (name.endsWith(".css")) return {};
        if (name.startsWith(".")) {
          const base = path.resolve(path.dirname(file), name);
          for (const ext of [".tsx", ".ts"]) if (fs.existsSync(base + ext)) return loadFile(base + ext);
        }
        return require(name);
      },
    });
    return module.exports;
  };
  return loadFile(path.join(SRC, relative));
}

const CHECK = {
  id: "ack_1", key: "prices-in-cents", version: 1, name: "Prices in cents", rule: "Money amounts are integer cents.",
  scope: { repositories: ["acme/shop"], paths: ["shop/*.py"] }, severity: "blocking", state: "proposed", enabled: true,
  author: { kind: "person", user_id: "u-1" }, edits: [], decision: null,
};

test("a check names where it applies and who may not approve it", () => {
  assert.equal(scopeWords(CHECK.scope), "acme/shop · shop/*.py");
  assert.equal(scopeWords({}), "Every repository · every file");
  assert.match(approveBlocker(CHECK, "u-1", true), /second person/);
  assert.match(approveBlocker({ ...CHECK, edits: [{ by: "u-2", at: "", fields: ["rule"] }] }, "u-2", true), /second person/);
  assert.equal(approveBlocker(CHECK, "u-3", true), "");
  assert.deepEqual(bodyOf({ name: " Cents ", rule: " Integer cents. ", repositories: "acme/shop, acme/pay", paths: "", severity: "warning" }),
    { name: "Cents", rule: "Integer cents.", severity: "warning", scope: { repositories: ["acme/shop", "acme/pay"], paths: [] } });
  assert.deepEqual(fromConvention("In shop/**/*.py: prices are integer cents.", "github:acme/shop", false),
    { name: "prices are integer cents", rule: "In shop/**/*.py: prices are integer cents.", severity: "warning",
      scope: { repositories: ["github:acme/shop"], paths: [] } });
  assert.deepEqual(fromConvention("Run make lint before a push.", "*", true).scope, { repositories: [], paths: [] });
});

function panelWith(check, { viewerId = "u-3", mayApprove = true } = {}) {
  const posts = [];
  const fetch = async (url, init) => {
    if (init?.method === "POST") {
      posts.push({ url: String(url), body: JSON.parse(init.body) });
      const approved = String(url).endsWith("/approve");
      return { ok: true, status: 200, json: async () => ({ ...(check ?? CHECK), ...JSON.parse(init.body),
        state: approved ? "approved" : "proposed", version: String(url).endsWith("/change") ? 2 : 1 }) };
    }
    return { ok: true, status: 200, json: async () => ({ items: check ? [check] : [] }) };
  };
  const { AgentCheckPanel } = load("chat/coding/governance/AgentCheckPanel.tsx", { fetch });
  let view;
  const changed = [];
  act(() => { view = TestRenderer.create(createElement(AgentCheckPanel, { base: "/api/v1/workspaces/ws-1/agent-checks", check, viewerId, mayApprove,
    onClose() {}, onChanged: (next) => changed.push(next) })); });
  return { get view() { return view; }, posts, changed };
}

test("a new check is proposed with its rule, scope and severity", async () => {
  const panel = panelWith(null);
  await tick();
  const set = (id, value) => act(() => { byTestId(panel.view, id)[0].props.onChange({ target: { value } }); });
  set("agent-check-name", "Prices in cents");
  set("agent-check-rule", "Money amounts are integer cents.");
  set("agent-check-paths", "shop/*.py");
  set("agent-check-severity", "blocking");
  const form = panel.view.root.findAll((node) => node.type === "form")[0];
  await act(async () => { form.props.onSubmit({ preventDefault() {} }); });
  assert.deepEqual(panel.posts[0], { url: "/api/v1/workspaces/ws-1/agent-checks", body: { name: "Prices in cents",
    rule: "Money amounts are integer cents.", severity: "blocking", scope: { repositories: [], paths: ["shop/*.py"] } } });
  assert.equal(panel.changed.length, 1);
});

test("its author gets no Approve; a second person approves; an approved check is changed as a new version", async () => {
  const own = panelWith(CHECK, { viewerId: "u-1" });
  await tick();
  assert.equal(byTestId(own.view, "agent-check-approve").length, 0);
  assert.match(text(byTestId(own.view, "agent-check-blocker")[0]), /second person/);
  const other = panelWith(CHECK);
  await tick();
  await act(async () => { byTestId(other.view, "agent-check-approve")[0].props.onClick(); });
  assert.equal(other.posts[0].url, "/api/v1/workspaces/ws-1/agent-checks/ack_1/approve");
  const approved = panelWith({ ...CHECK, state: "approved" });
  await tick();
  assert.match(text(byTestId(approved.view, "agent-check-body")[0]), /octryx\/check\/prices-in-cents/);
  await act(async () => { byTestId(approved.view, "agent-check-change")[0].props.onClick(); });
  await act(async () => { byTestId(approved.view, "agent-check-severity")[0].props.onChange({ target: { value: "warning" } }); });
  const form = approved.view.root.findAll((node) => node.type === "form")[0];
  await act(async () => { form.props.onSubmit({ preventDefault() {} }); });
  assert.equal(approved.posts[0].url, "/api/v1/workspaces/ws-1/agent-checks/ack_1/change");
  assert.equal(approved.changed[0].version, 2);
});

test("switching off asks why", async () => {
  const panel = panelWith({ ...CHECK, state: "approved" });
  await tick();
  await act(async () => { byTestId(panel.view, "agent-check-switch")[0].props.onClick(); });
  assert.equal(byTestId(panel.view, "agent-check-confirm")[0].props.disabled, true);
  await act(async () => { byTestId(panel.view, "agent-check-reason")[0].props.onChange({ target: { value: "noisy this week" } }); });
  await act(async () => { byTestId(panel.view, "agent-check-confirm")[0].props.onClick(); });
  assert.deepEqual(panel.posts[0], { url: "/api/v1/workspaces/ws-1/agent-checks/ack_1/enabled", body: { enabled: false, reason: "noisy this week" } });
});

test("a team's check posts to the team and names its status context", async () => {
  const teamCheck = { ...CHECK, id: "atk_1", team_id: "team-1", state: "approved" };
  const panel = (() => {
    const posts = [];
    const fetch = async (url, init) => {
      if (init?.method === "POST") { posts.push(String(url)); return { ok: true, status: 200, json: async () => teamCheck }; }
      return { ok: true, status: 200, json: async () => ({ items: [teamCheck] }) };
    };
    const { AgentCheckPanel } = load("chat/coding/governance/AgentCheckPanel.tsx", { fetch });
    let view;
    act(() => { view = TestRenderer.create(createElement(AgentCheckPanel, { base: "/api/v1/teams/team-1/agent-checks",
      check: teamCheck, viewerId: "u-3", mayApprove: true, onClose() {}, onChanged() {} })); });
    return { get view() { return view; }, posts };
  })();
  await tick();
  assert.match(text(byTestId(panel.view, "agent-check-body")[0]), /octryx\/check\/team\/team-1\/prices-in-cents/);
  await act(async () => { byTestId(panel.view, "agent-check-switch")[0].props.onClick(); });
  await act(async () => { byTestId(panel.view, "agent-check-reason")[0].props.onChange({ target: { value: "team decided" } }); });
  await act(async () => { byTestId(panel.view, "agent-check-confirm")[0].props.onClick(); });
  assert.deepEqual(panel.posts, ["/api/v1/teams/team-1/agent-checks/atk_1/enabled"]);
});

test("a Workspace's approver switches a team's check off for this Workspace only", async () => {
  const teamCheck = { ...CHECK, id: "atk_1", team_id: "team-1", state: "approved" };
  const posts = [];
  const fetch = async (url, init) => {
    if (init?.method === "POST") { posts.push({ url: String(url), body: JSON.parse(init.body) }); return { ok: true, status: 200, json: async () => teamCheck }; }
    return { ok: true, status: 200, json: async () => ({ items: [teamCheck] }) };
  };
  const { AgentCheckPanel } = load("chat/coding/governance/AgentCheckPanel.tsx", { fetch });
  let view;
  act(() => { view = TestRenderer.create(createElement(AgentCheckPanel, { base: "/api/v1/teams/team-1/agent-checks",
    check: teamCheck, viewerId: "u-3", mayApprove: false, onClose() {}, onChanged() {},
    here: { workspaceId: "ws-1", mayApprove: true, off: false } })); });
  await tick();
  assert.equal(byTestId(view, "agent-check-switch").length, 0, "not a team manager");
  await act(async () => { byTestId(view, "agent-check-here")[0].props.onClick(); });
  await act(async () => { byTestId(view, "agent-check-reason")[0].props.onChange({ target: { value: "we use decimals" } }); });
  await act(async () => { byTestId(view, "agent-check-confirm")[0].props.onClick(); });
  assert.deepEqual(posts, [{ url: "/api/v1/workspaces/ws-1/agent-checks/team/atk_1/here", body: { enabled: false, reason: "we use decimals" } }]);
});
