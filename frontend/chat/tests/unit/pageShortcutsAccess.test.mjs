// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/pageShortcutsAccess.test.mjs
// Which Workspace admin right the shortcut host hands to the page finder, and when it hands over none.
import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";
import { createElement, useContext } from "react";
import * as shortcutContext from "../../src/chat/shortcutContext.ts";
import * as pageFinder from "../../src/features/extensions/pageFinder.ts";
import * as activeWorkspace from "../../src/features/workspace/activeWorkspace.ts";
import { act, flush, load, noop, render } from "./renderGuardHarness.mjs";

const PROJECTS = [{ id: "w1", name: "One" }, { id: "w2", name: "Two", isDefault: true }];
const FINDER = { find: () => [], rejected: [] };
const workspaceUrl = (id) => `/api/v1/admin/operations/emergency-stop/history?workspace_id=${id}`;
const ANY_URL = "/api/v1/admin/compliance-audit/kinds";

beforeEach(() => activeWorkspace.setActiveWorkspaceUser("u1"));

function harness(answer, { finder = FINDER } = {}) {
  const calls = [];
  const seen = [];
  const opened = [];
  let host;
  const { ShortcutHost } = load("chat/PageShortcuts.tsx", {
    // One instance of each context and of the signed-in user for the host and this test.
    shortcutContext, pageFinder, activeWorkspace, personalSettingsTab: { openPersonalTab: noop },
  }, {
    window: { addEventListener: noop, removeEventListener: noop },
    fetch: (url) => { calls.push(url); return answer(url); },
  });
  const Probe = () => {
    host = useContext(shortcutContext.Host);
    seen.push(host && `${host.workspaceId}:${host.workspaceAdmin}`);
    return null;
  };
  const App = (over) => createElement(pageFinder.PageFinderContext.Provider, { value: finder },
    createElement(ShortcutHost, {
      isAdmin: false, canReadWork: true, canManageWork: false, projects: PROJECTS, fallbackWorkspaceId: "w1",
      navigate: noop, openTab: (...args) => opened.push(args), ...over,
    }, createElement(Probe)));
  return {
    App, calls, seen, opened, host: () => host,
    show: async (view, props) => { await act(async () => view.update(createElement(App, props))); await flush(); },
  };
}

const allow = (...urls) => async (url) => ({ ok: urls.includes(url) });

test("the right belongs to the workspace shown, not to the default one", async () => {
  const { App, calls, host } = harness(allow(workspaceUrl("w1"), ANY_URL));
  const view = await render(App, {});
  assert.equal(host().workspaceId, "w1");
  assert.equal(host().workspaceAdmin, "active");
  assert.deepEqual([...calls].sort(), [ANY_URL, workspaceUrl("w1")]);
  act(() => view.unmount());
});

test("an admin of another workspace keeps only the general right, also right after a switch", async () => {
  const { App, seen, host, show } = harness(allow(workspaceUrl("w1"), ANY_URL));
  const view = await render(App, {});
  await show(view, { fallbackWorkspaceId: "w2" });
  assert.equal(host().workspaceId, "w2");
  assert.equal(host().workspaceAdmin, "any");
  assert.ok(!seen.includes("w2:active"), "the old answer is not shown for one render either");
  act(() => view.unmount());
});

test("a refused, failed or pending answer is no right", async () => {
  const answers = [async () => ({ ok: false }), async () => { throw new Error("offline"); }, () => new Promise(noop)];
  for (const answer of answers) {
    const { App, host } = harness(answer);
    const view = await render(App, {});
    assert.equal(host().workspaceAdmin, "none");
    act(() => view.unmount());
  }
});

test("nothing is asked or assumed without a known user", async () => {
  activeWorkspace.setActiveWorkspaceUser("");
  const { App, calls, host } = harness(async () => ({ ok: true }));
  const view = await render(App, {});
  assert.equal(host().workspaceAdmin, "none");
  assert.deepEqual(calls, []);
  act(() => view.unmount());
});

test("another user never inherits the previous user's right", async () => {
  let ok = true;
  const { App, seen, host, show } = harness(async () => ({ ok }));
  const view = await render(App, {});
  assert.equal(host().workspaceAdmin, "active");
  ok = false;
  seen.length = 0;
  activeWorkspace.setActiveWorkspaceUser("u2");
  await show(view, {});
  assert.ok(seen.length > 0);
  assert.deepEqual([...new Set(seen)], ["w1:none"]);
  act(() => view.unmount());
});

test("without a workspace only the general right is asked for", async () => {
  const { App, calls, host } = harness(async () => ({ ok: true }));
  const view = await render(App, { projects: [], fallbackWorkspaceId: null });
  assert.equal(host().workspaceId, null);
  assert.equal(host().workspaceAdmin, "any");
  assert.deepEqual(calls, [ANY_URL]);
  act(() => view.unmount());
});

test("a platform admin needs no request, and without a page finder there is no host", async () => {
  const admin = harness(allow());
  const adminView = await render(admin.App, { isAdmin: true });
  assert.equal(admin.host().isAdmin, true);
  assert.deepEqual(admin.calls, []);
  act(() => adminView.unmount());

  const bare = harness(allow(), { finder: null });
  const bareView = await render(bare.App, {});
  assert.equal(bare.host(), null);
  assert.deepEqual(bare.calls, []);
  act(() => bareView.unmount());
});

test("a found Agents page opens by its kind: a member page through the areas, a builder page through the admin tabs", async () => {
  const { App, opened, host } = harness(allow());
  const visited = [];
  const view = await render(App, { isAdmin: true, navigate: (...args) => visited.push(args) });
  host().open({ id: "agents.policy", label: "Agent policy", area: "agents", params: { agents_view: "policy" } });
  assert.deepEqual(visited, [["agents", { agents_view: "policy" }]]);
  assert.deepEqual(opened, []);
  host().open({ id: "agents.skills", label: "Skills", area: "agents", params: { tab: "skills" } });
  assert.deepEqual(opened, [["skills", "agents"]]);
  assert.equal(visited.length, 1);
  act(() => view.unmount());
});

test("a found Workspace admin page opens through the admin tab controller", async () => {
  const { App, opened, host } = harness(allow(workspaceUrl("w1")));
  const view = await render(App, {});
  host().open({ id: "operations.costs", label: "Run costs", area: "operations", params: { tab: "operationsCosts" } });
  assert.deepEqual(opened, [["operationsCosts", "operations"]]);
  act(() => view.unmount());
});
