// What each role sees on the phone: the platform refuses routes per role, the phone shows only what was answered.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { homeTiles } from "../../src/mobile/mobileHomeTiles.ts";
import { fullAccess, plain, REFUSED, settle, startApp } from "./mobileRoleHarness.mjs";
import { act, box, icon, load, noop, render, text } from "./renderGuardHarness.mjs";

const WORK = "/api/v1/secure-work/work-items";
const RUNS = "/api/v1/workflow-runs";
const APPROVALS = "/api/v1/approvals/decidable";
const PLUGINS = "/api/v1/plugins";
const DEVICES = "/api/v1/devices";
const ATTENTION = "/api/v1/attention";

const MATRIX = [
  { role: "full access", refused: [], tiles: ["runs", "work", "mine", "macs", "pool"], approvals: 1, needs: 1, plugins: 1 },
  { role: "member without the Work operator role", refused: [WORK], tiles: ["runs", "macs", "pool"], approvals: 1, needs: 1, plugins: 1 },
  { role: "member who may not see runs", refused: [RUNS], tiles: ["work", "mine", "macs", "pool"], approvals: 1, needs: 1, plugins: 1 },
  { role: "member who decides nothing", refused: [APPROVALS], tiles: ["runs", "work", "mine", "macs", "pool"], approvals: 0, needs: 1, plugins: 1 },
  { role: "member without devices", refused: [DEVICES], tiles: ["runs", "work", "mine", "pool"], approvals: 1, needs: 1, plugins: 1 },
  { role: "chat only", refused: [WORK, RUNS, APPROVALS, DEVICES, ATTENTION, PLUGINS], tiles: ["pool"], approvals: 0, needs: 0, plugins: 0 },
];

for (const row of MATRIX) {
  test(`role matrix: ${row.role}`, async () => {
    const answers = fullAccess();
    for (const path of row.refused) answers[path] = REFUSED;
    const app = await startApp({ answers });
    const shown = app.screen();
    assert.equal(shown.error, "", "a refused list is a normal state of a role, not an outage");
    const tiles = homeTiles({ ...shown, onlineMacs: 0, poolWaiting: 0 });
    assert.deepEqual(tiles.map((tile) => tile.key), row.tiles);
    assert.equal(shown.shownApprovals.length, row.approvals);
    assert.equal(shown.needs.length, row.needs);
    assert.equal(shown.phonePages.length, row.plugins);
    assert.equal(shown.shownThreads.length, 2);
    app.close();
  });
}

test("a stored Workspace choice narrows every list, and one without access falls back to all", async () => {
  const chosen = await startApp({ choice: "p2" });
  assert.equal(chosen.screen().workspace, "p2");
  assert.deepEqual(plain(chosen.screen().shownThreads.map((thread) => thread.id)), ["t2"]);
  assert.equal(chosen.screen().needs.length, 0);
  assert.equal(chosen.screen().shownApprovals.length, 1);
  chosen.close();
  const foreign = await startApp({ choice: "p9" });
  assert.equal(foreign.screen().workspace, "");
  assert.equal(foreign.platform.asked.some((url) => url.includes("p9")), false);
  foreign.close();
});

const pageStubs = (api) => ({
  mobileApi: api, icons: { Icon: icon }, PageHeader: { TabHeader: box("header") }, EpicCards: { EpicCards: () => null },
  TaskRow: { TaskRow: (props) => props.item.title }, StatusLabel: { StatusLabel: (props) => props.label },
});

for (const [name, file, component, props, refusal, content] of [
  ["Runs", "mobile/RunsPage.tsx", "RunsPage", { onStart: noop }, "Your role does not show workflow runs.", "Private run"],
  ["Work", "mobile/TasksPage.tsx", "TasksPage", { workspaces: {} }, "Your role does not show Work items.", "Private item"],
]) {
  test(`${name}: a role taken away removes the rows already shown`, async () => {
    let allowed = true;
    let refresh = noop;
    const answer = async (body) => {
      if (!allowed) throw Object.assign(new Error("refused"), { status: 403 });
      return body;
    };
    const runs = { runs: [{ id: "r1", title: "Private run", status: "waiting" }] };
    const module = load(file, {
      ...pageStubs({
        loadRuns: () => answer(runs), loadCaseRuns: () => answer(runs),
        loadTasks: () => answer({ total: 1, state_counts: { review: 1 }, items: [{ id: "w1", title: "Private item" }] }),
      }),
      pullToRefresh: { useRefreshEvent: (fn) => { refresh = fn; } },
    }, { window: { setInterval: () => 1, clearInterval: noop, setTimeout, clearTimeout } });
    const view = await render(module[component], { workspace: "p1", switcher: null, onOpen: noop, ...props });
    await settle();
    assert.match(text(view.root), new RegExp(content));
    allowed = false;
    await act(async () => { await refresh(); });
    await settle();
    assert.match(text(view.root), new RegExp(refusal));
    assert.doesNotMatch(text(view.root), new RegExp(content));
    act(() => view.unmount());
  });
}

test("Work: a failed load keeps the rows of the same Workspace, but never those of the previous one", async () => {
  let offline = false;
  let refresh = noop;
  const { TasksPage } = load("mobile/TasksPage.tsx", {
    ...pageStubs({
      loadCaseRuns: async () => ({ runs: [] }),
      loadTasks: async () => {
        if (offline) throw Object.assign(new Error("unavailable"), { status: 503 });
        return { total: 1, state_counts: { review: 1 }, next_offset: 20, items: [{ id: "w1", title: "Alpha item" }] };
      },
    }),
    pullToRefresh: { useRefreshEvent: (fn) => { refresh = fn; } },
  });
  const props = { workspaces: {}, switcher: null, onOpen: noop };
  const view = await render(TasksPage, { ...props, workspace: "p1" });
  await settle();
  const buttons = () => view.root.findAll((node) => node.type === "button").map(text);
  const loaded = buttons();
  assert.equal(loaded.length, 5, "whose items, two state chips and Show more");
  offline = true;
  await act(async () => { await refresh(); });
  await settle();
  assert.match(text(view.root), /The tasks could not be loaded\./);
  assert.match(text(view.root), /Alpha item/);
  assert.deepEqual(buttons(), loaded);
  await act(async () => { view.update(createElement(TasksPage, { ...props, workspace: "p2" })); });
  await settle();
  assert.match(text(view.root), /The tasks could not be loaded\./);
  assert.doesNotMatch(text(view.root), /Alpha item/);
  assert.deepEqual(buttons(), ["All", "Assigned to me", "All 0", "Retry"]);
  act(() => view.unmount());
});

test("Runs: a late answer for the previous Workspace does not replace the chosen one's rows", async () => {
  const waiting = {};
  const { RunsPage } = load("mobile/RunsPage.tsx", {
    ...pageStubs({ loadRuns: (workspace) => new Promise((done) => { waiting[workspace] = done; }) }),
    pullToRefresh: { useRefreshEvent: noop },
  }, { window: { setInterval: () => 1, clearInterval: noop } });
  const props = { switcher: null, onOpen: noop, onStart: noop };
  const view = await render(RunsPage, { ...props, workspace: "p1" });
  await act(async () => { view.update(createElement(RunsPage, { ...props, workspace: "p2" })); });
  await act(async () => { waiting.p2({ runs: [{ id: "r2", title: "Beta run", status: "waiting" }] }); });
  await act(async () => { waiting.p1({ runs: [{ id: "r1", title: "Alpha run", status: "waiting" }] }); });
  assert.match(text(view.root), /Beta run/);
  assert.doesNotMatch(text(view.root), /Alpha run/);
  act(() => view.unmount());
});

test("Work: a late run response cannot trigger a task request in the old Workspace", async () => {
  let finish;
  const delayed = new Promise((resolve) => { finish = resolve; });
  const asked = [];
  const { TasksPage } = load("mobile/TasksPage.tsx", { ...pageStubs({
    loadCaseRuns: async (id) => id === "p1" ? delayed : { runs: [] },
    loadTasks: async ({ project }) => {
      asked.push(project);
      return { total: 0, items: [] };
    },
  }), pullToRefresh: { useRefreshEvent: noop } });
  const props = { workspaces: {}, switcher: null, onOpen: noop };
  const view = await render(TasksPage, { ...props, workspace: "p1" });
  await act(async () => { view.update(createElement(TasksPage, { ...props, workspace: "p2" })); });
  await settle();
  await act(async () => { finish({ runs: [] }); });
  await settle();
  assert.deepEqual(asked, ["p2"]);
  await act(async () => view.unmount());
});
