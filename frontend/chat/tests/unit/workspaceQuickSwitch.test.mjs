// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workspaceQuickSwitch.test.mjs
//
// The quick switch shows the chosen Workspace's own newest conversations, reachable by keyboard after the choice, and
// follows a language change while it is open.
import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import * as i18n from "../../src/i18n/index.ts";
import { act, load, text } from "./renderGuardHarness.mjs";

afterEach(() => act(() => i18n.setLocale("en")));

const PROJECTS = [{ id: "ws-a", name: "Alpha" }, { id: "ws-b", name: "Beta" }];
const THREADS = {
  "ws-a": [{ id: "other", title: "Other workspace", status: "idle", startedAt: "2026-01-09" }],
  "ws-b": [
    { id: "new", title: "Newest", status: "idle", startedAt: "2026-01-08" },
    { id: "run", title: "Build report", status: "idle", runStatus: "in_progress", startedAt: "2026-01-02" },
    { id: "ask", title: "", status: "idle", runStatus: "awaiting_approval", startedAt: "2026-01-01" },
  ],
};

function mount(threads = THREADS) {
  const target = new EventTarget();
  const document = { activeElement: null, documentElement: {} };
  const window = {
    location: { href: "https://octryx.test/chat?workspace_id=ws-b", search: "?workspace_id=ws-b" },
    history: { state: null, replaceState() {} },
    localStorage: { getItem: () => null, setItem() {} },
    addEventListener: (...args) => target.addEventListener(...args),
    removeEventListener: (...args) => target.removeEventListener(...args),
    dispatchEvent: (event) => target.dispatchEvent(event),
  };
  const node = (name, more = {}) => {
    const element = { name, getAttribute: () => null, focus: () => { document.activeElement = element; }, ...more };
    return element;
  };
  const items = PROJECTS.map(({ id }) => node(id, { getAttribute: () => String(id === "ws-b") }));
  const links = ["first", "second", "third"].map((name) => node(name));
  const button = node("button");
  const recents = load("chat/workspace/recentConversations.ts", { index: i18n });
  const { GlobalWorkspaceSwitch } = load("chat/workspace/GlobalWorkspaceSwitch.tsx",
    { index: i18n, recentConversations: recents }, { window, document, CustomEvent });
  const read = threads ? (id) => threads[id] ?? [] : null;
  let view;
  act(() => {
    view = TestRenderer.create(createElement(recents.WorkspaceConversations.Provider, { value: read },
      createElement(GlobalWorkspaceSwitch, { projects: PROJECTS })), {
      createNodeMock: ({ type, props }) => (type === "button" ? button
        : props.role === "menu" ? node("menu", { querySelectorAll: () => items })
          : props.role === "group" ? node("group", { querySelectorAll: () => links }) : { contains: () => true }),
    });
  });
  const all = (match) => view.root.findAll((entry) => typeof entry.type === "string" && match(entry));
  const press = (role, key, shiftKey = false) => {
    let prevented = false;
    act(() => all((entry) => entry.props.role === role)[0].props.onKeyDown({ key, shiftKey, preventDefault: () => { prevented = true; } }));
    return prevented;
  };
  act(() => all((entry) => entry.props["aria-haspopup"] === "menu")[0].props.onClick());
  return {
    all, press, button,
    trigger: () => all((entry) => entry.props["aria-haspopup"] === "menu")[0],
    links: () => all((entry) => entry.type === "a"),
    recent: () => all((entry) => entry.props["data-testid"] === "global-workspace-recent")[0],
    focused: () => document.activeElement?.name,
    unmount: () => act(() => view.unmount()),
  };
}

test("waiting and running conversations of the chosen Workspace come first, with direct links into it", () => {
  const page = mount();
  assert.deepEqual(page.links().map((link) => text(link)),
    ["Untitled conversationNeeds approval","Build reportRunning", "Newest"]);
  for (const link of page.links()) assert.match(link.props.href, /^\/chat\?area=chat&session_id=\w+&workspace_id=ws-b$/);
  assert.match(text(page.recent()), /^Recent in Beta/);
  page.unmount();
});

test("a conversation carries the sidebar's status word: approval apart from an open question, quiet ones unmarked", () => {
  const { conversationState, groupConversations } = load("chat/workspace/recentConversations.ts");
  const { threadRowStatus } = load("chat/threadRowSummary.ts");
  const row = (id, extra) => ({ id, title: id, status: "active", startedAt: "2026-01-01", ...extra });
  const approval = row("approval", { runStatus: "awaiting_approval" });
  const question = row("question", { runCompletionReason: "human_input_required" });
  const failed = row("failed", { runStatus: "failed" });
  for (const [locale, words] of [["en", ["Needs approval", "Needs you", "Failed"]],
    ["de", ["Freigabe nötig", "Eingabe nötig", "Fehlgeschlagen"]]]) {
    assert.deepEqual([approval, question, failed].map((item) => conversationState(item, locale)), words);
    assert.deepEqual([approval, question, failed].map((item) => threadRowStatus(item, locale).label), words);
  }
  for (const quiet of [{}, { status: "idle" }, { runStatus: "completed" }, { runStatus: "stopped" }]) {
    assert.equal(conversationState(row("quiet", quiet), "en"), "");
  }
  assert.equal(groupConversations([failed, approval, question]).attention.length, 2, "both still wait for the person");
});

test("an empty list says so; a list that is not loaded claims nothing", () => {
  const empty = mount({});
  assert.match(text(empty.recent()), /No recent conversations in this workspace\./);
  empty.unmount();
  const unknown = mount(null);
  assert.equal(unknown.recent(), undefined);
  unknown.unmount();
});

test("Tab goes from the choice through the conversations and then closes at the button", () => {
  const page = mount();
  assert.equal(page.focused(), "ws-b");
  assert.equal(page.press("menu", "Tab"), true);
  assert.equal(page.focused(), "first");
  assert.equal(page.press("group", "Tab", true), true);
  assert.equal(page.focused(), "ws-b", "Shift+Tab returns to the current Workspace");
  page.press("menu", "Tab");
  page.press("group", "ArrowDown");
  page.press("group", "Tab");
  assert.equal(page.focused(), "third");
  assert.equal(page.press("group", "Tab"), false, "the browser moves on from the button");
  assert.equal(page.recent(), undefined);
  assert.equal(page.focused(), "button");
  page.unmount();
});

test("an open switch follows the language; names stay as written", () => {
  const page = mount();
  act(() => i18n.setLocale("de"));
  assert.equal(page.trigger().props["aria-label"], "Arbeitsbereich: BE Beta · wechseln");
  assert.deepEqual(page.links().map((link) => text(link)),
    ["Unterhaltung ohne TitelFreigabe nötig","Build reportLäuft", "Newest"]);
  assert.match(text(page.recent()), /^Zuletzt in Beta/);
  page.unmount();
});
