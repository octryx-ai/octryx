import assert from "node:assert/strict";
import { test } from "node:test";
import { act, byId, mount } from "./adminDigestRenderHarness.mjs";
import { load, render, text, noop, icon } from "./renderGuardHarness.mjs";

test("REST audit rejects stale operation lists, calls and failures", async () => {
  const calls = [], definitions = [];
  const api = {
    listDefinitions: async () => ["a","b"].map(id => ({ id, name: id, key: id })),
    loadDefinition: () => new Promise(resolve => definitions.push(resolve)),
    listCalls: () => new Promise((resolve, reject) => calls.push({ resolve, reject })),
  };
  const view = await mount("admin/components/restApis/RestApiCallsPage.tsx", "RestApiCallsPage", {}, {
    globals: { window: { location: { search: "" } } },
    stubs: { "/restApisApi": api, "/AdminHeaderSlot": { AdminHeaderActions: ({ children }) => children } },
  });
  const select = (value) => act(async () => byId(view.root, "rest-calls-api")[0].props.onChange({ target: { value } }));
  await select("a");
  await select("b");
  const row = { id: "c", tool_name: "rest__current__list", status: "failed", scope: {}, user_name: "Reader", started_at: null };
  await act(async () => {
    definitions[1]({ operations: [{ id: "new", op_key: "current operation" }] });
    calls[2].resolve([row]);
  });
  await act(async () => {
    definitions[0]({ operations: [{ id: "old", op_key: "stale operation" }] });
    calls[1].resolve([]);
    calls[0].reject(new Error("stale failure"));
  });
  assert.match(text(view.root), /current operation/);
  assert.doesNotMatch(text(view.root), /stale/);
  assert.equal(view.root.findAll(n => n.props["data-row-key"] === "c" && n.type === "tr").length, 1);
  act(() => view.unmount());
});

test("after a failed phone filter change only page zero can be retried", async () => {
  const requests = [];
  const { TasksPage } = load("mobile/TasksPage.tsx", {
    icons: { Icon: icon }, pullToRefresh: { useRefreshEvent: noop }, EpicCards: { EpicCards: () => null },
    mobileApi: { loadCaseRuns: async () => ({}), loadTasks: async (args) => {
      requests.push(args);
      if (requests.length === 2) throw new Error("offline");
      return { total: 9, items: [], next_offset: 4 };
    } },
  }, { window: { setTimeout, clearTimeout } });
  const view = await render(TasksPage, { workspace: "p", workspaces: {}, switcher: null, onOpen: noop });
  const tap = label => act(async () => view.root.findAllByType("button").find(n => text(n) === label).props.onClick());
  assert.match(text(view.root), /Show more/);
  await tap("Assigned to me");
  assert.doesNotMatch(text(view.root), /Show more/);
  await tap("Retry");
  assert.equal(requests.at(-1).offset, 0);
  assert.equal(requests.at(-1).mine, true);
  act(() => view.unmount());
});
