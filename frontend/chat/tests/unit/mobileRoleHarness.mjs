// The phone app against a fake platform: the real loading, session and navigation code runs, only the network, the
// browser and the page bodies are replaced. A role is what the platform answers per route, as in production.
import { createElement } from "react";
import { act, box, load, noop, render } from "./renderGuardHarness.mjs";

export const plain = (value) => JSON.parse(JSON.stringify(value));
export const settle = () => act(async () => { for (let i = 0; i < 4; i += 1) await new Promise((done) => setImmediate(done)); });
export const REFUSED = { status: 403, body: { detail: { code: "forbidden" } } };
export const OFFLINE = { offline: true };
const ok = (body) => ({ status: 200, body });

export const phoneSession = (id = "u1") => ok({
  user: { id, name: `Person ${id}` },
  device: { id: "phone", name: "Phone", login_expires_at: "2027-01-01T00:00:00Z", this_device: true },
  access_expires_in: 300,
});

const run = (id, workspace, status) => ({ id, title: `Run ${id}`, status, project_id: workspace, updated_at: "2026-12-01T10:00:00Z" });

/** Everything a person with full access to two Workspaces gets; a role replaces some of these answers. */
export const fullAccess = () => ({
  "/api/v1/mobile/session": phoneSession(),
  "/chat/api/bootstrap": ok({
    projects: [{ id: "p1", name: "Alpha", isDefault: true }, { id: "p2", name: "Beta" }],
    activeThreadGroups: [
      { projectId: "p1", sessions: [{ id: "t1", title: "Alpha chat" }] },
      { projectId: "p2", sessions: [{ id: "t2", title: "Beta chat" }] },
    ],
  }),
  "/api/v1/attention": ok({ items: [
    { key: "gate:r1", kind: "gate", id: "r1", title: "Decide", run: { id: "r1" }, workspace: { id: "p1", name: "Alpha" } },
  ] }),
  "/api/v1/approvals/decidable": ok({ items: [
    { id: "a1", status: "pending", action: "write", session_id: "t2", workspace_id: "p2", offered_decisions: ["once", "deny"], payload: {} },
  ] }),
  "/api/v1/mobile/sessions": ok({ sessions: [] }),
  "/api/v1/mobile/local-sessions": ok({ sessions: [] }),
  "/api/v1/mobile/live": ok({ sessions: [] }),
  "/api/v1/secure-work/work-items": ok({ total: 1, items: [{ id: "w1", source_key: "KEY-1", title: "Item", project_id: "p1" }] }),
  "/api/v1/workflow-runs": ok({ runs: [run("r1", "p1", "waiting"), run("r2", "p2", "running")] }),
  "/api/v1/devices": ok({ items: [{ id: "d1", name: "Laptop", connected: true }] }),
  "/api/v1/mobile/usage": ok({}),
  "/api/v1/plugins": ok({ plugins: [
    { id: "i1", plugin: "demo", name: "Demo", scope: "workspace", status: "active", ui: { bundle: true, phone: [{ id: "page", title: "Demo page" }] } },
  ] }),
});

export function fakePlatform(answers) {
  const asked = [];
  // `held`: path → promise the next answer of that route waits for (an answer that arrives late).
  const held = new Map();
  const fetch = async (url) => {
    const path = String(url).split("?")[0];
    asked.push(String(url));
    const answer = answers[path] ?? { status: 404, body: {} };
    const gate = held.get(path);
    held.delete(path);
    if (gate) await gate;
    if (answer.offline) throw new TypeError("Failed to fetch");
    return { ok: answer.status < 400, status: answer.status, json: async () => structuredClone(answer.body) };
  };
  return { answers, asked, held, fetch };
}

export function fakeBrowser({ hash = "", choice = "" } = {}) {
  const listeners = new Map();
  const on = (name, fn) => listeners.set(name, [...(listeners.get(name) ?? []), fn]);
  const off = (name, fn) => listeners.set(name, (listeners.get(name) ?? []).filter((item) => item !== fn));
  const emit = (name, event = {}) => (listeners.get(name) ?? []).forEach((fn) => fn(event));
  const intervals = new Map();
  const entries = [null];
  let nextTimer = 1;
  const location = { hash, pathname: "/m/", href: "/m/" };
  const history = {
    get state() { return entries[entries.length - 1]; },
    replaceState(state) { entries[entries.length - 1] = state; location.hash = ""; },
    pushState(state) { entries.push(state); },
    back() { if (entries.length > 1) entries.pop(); emit("popstate", { state: this.state }); },
  };
  const badges = [];
  const window = {
    location, history, addEventListener: on, removeEventListener: off, scrollTo: noop, setTimeout, clearTimeout,
    setInterval: (fn, ms) => { intervals.set(nextTimer, { fn, ms }); return nextTimer++; },
    clearInterval: (id) => intervals.delete(id),
    localStorage: { getItem: () => choice || null, setItem: noop, removeItem: noop },
  };
  return {
    window, location, badges,
    document: { hidden: false, visibilityState: "visible", addEventListener: on, removeEventListener: off },
    navigator: { setAppBadge: async (count) => { badges.push(count); }, clearAppBadge: async () => { badges.push(0); } },
    openLink: (next) => { location.hash = next; emit("hashchange"); },
    resume: () => emit("visibilitychange"),
    // The app's 30-second refresh of the tab pages.
    poll: () => [...intervals.values()].filter((timer) => timer.ms === 30000).forEach((timer) => timer.fn()),
  };
}

/** Starts the app; `screen()` is what the tab pages get, `detail()` the open detail page (null: the tabs show). */
export async function startApp({ answers = fullAccess(), hash, choice } = {}) {
  const platform = fakePlatform(answers);
  const browser = fakeBrowser({ hash, choice });
  const seen = {};
  const page = (kind) => ({ [kind]: (props) => { seen.detail = { kind, props }; return createElement("div", { "data-testid": "detail" }); } });
  const stubs = {
    ConfirmPage: { ConfirmPage: box("confirm") }, ConnectPage: { ConnectPage: (props) => { seen.connect = props; return createElement("div", { "data-testid": "connect" }); } },
    PairPage: { PairPage: box("pair") }, OctryxMark: { OctryxMark: box("mark") }, WorkspaceSwitcher: { WorkspaceSwitcher: box("switcher") },
    MobileTabScreen: { MobileTabScreen: (props) => { seen.tabs = props; return createElement("div", { "data-testid": "tabs" }); } },
    PluginPage: page("PluginPage"),
    phoneFetch: { phoneFetch: async (path) => {
      const answer = await platform.fetch(path);
      if (!answer.ok) throw new Error("refused");
      return answer.json();
    } },
  };
  for (const name of ["ApprovalPage", "CasePage", "ChatPage", "DevicesPage", "LivePage", "LocalSessionPage", "NewChatSheet",
    "OperationsPage", "PoolPage", "RolePage", "RunPage", "SeatPage", "TerminalPage"]) stubs[name] = page(name);
  const { MobileApp } = load("mobile/MobileApp.tsx", stubs, {
    fetch: platform.fetch, window: browser.window, document: browser.document, navigator: browser.navigator,
  });
  const view = await render(MobileApp, {});
  await settle();
  const shows = (testid) => view.root.findAllByProps({ "data-testid": testid }).length > 0;
  return {
    platform, browser, seen, shows,
    screen: () => (shows("tabs") ? seen.tabs : null),
    detail: () => (shows("detail") ? seen.detail : null),
    do: async (action) => { await act(async () => { await action(); }); await settle(); },
    close: () => act(() => view.unmount()),
  };
}
