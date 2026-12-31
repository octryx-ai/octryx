import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { load } from "./adminPartsLoader.mjs";
import { act, text } from "./settingsRenderHarness.mjs";
import { all, createAsync } from "./adminGuardRenderers.mjs";

test("a stale home link never shows the user's fallback workspace or its shortcuts", async () => {
  const { WorkspaceHome } = load("chat/workspace/WorkspaceHome.tsx", {
    window: { location: { search: "?workspace_id=removed&workspace_home=1" }, addEventListener() {}, removeEventListener() {} },
  });
  const state = {
    projects: [{ id: "other", name: "Other workspace" }],
    activeThreadGroups: [{ projectId: "other", sessions: [{ id: "other", title: "Private conversation" }] }],
  };
  const home = await createAsync(createElement(WorkspaceHome, { state, admin: true, canReadWork: true }));
  assert.match(text(home.root), /Workspace unavailable/);
  assert.doesNotMatch(text(home.root), /Other workspace|Private conversation/);
  assert.equal(all(home, "a").length, 0);
  act(() => home.unmount());
});

test("the home shortcuts follow the person's rights and stay in the shown workspace", async () => {
  const { WorkspaceHome } = load("chat/workspace/WorkspaceHome.tsx", {
    window: { location: { search: "?workspace_id=shown&workspace_home=1" }, addEventListener() {}, removeEventListener() {} },
  });
  const links = async (access, workspace = {}) => {
    const state = { projects: [{ id: "shown", name: "Shown workspace", ...workspace }], activeThreadGroups: [] };
    const home = await createAsync(createElement(WorkspaceHome, { state, ...access }));
    const found = all(home, "a");
    for (const link of found) assert.match(link.props.href, /workspace_id=shown/);
    const names = found.map((link) => text(link));
    act(() => home.unmount());
    return names;
  };
  assert.deepEqual(await links({ admin: false, canReadWork: false }), ["Knowledge", "Agents"]);
  assert.deepEqual(await links({ admin: true, canReadWork: true }), ["Knowledge", "Work items", "Agents", "Settings"]);
  assert.deepEqual(await links({ admin: true, canReadWork: true }, { private: true }), ["Knowledge", "Work items", "Agents"]);
});

test("input and approval requests remain visible even outside the recent five", async () => {
  const { RecentConversations } = load("modules/chat/RecentConversations.tsx");
  const conversations = Array.from({ length: 8 }, (_, i) => ({
    id: String(i), title: "Thread " + i, status: "idle", startedAt: "2026-01-0" + (i + 1),
    runStatus: i ? "completed" : "awaiting_approval",
  }));
  const home = await createAsync(createElement(RecentConversations, { conversations, context: { workspaceId: "a b" } }));
  assert.match(text(home.root), /Needs attention/);
  const links = all(home, "a");
  assert.equal(links.length, 6);
  assert.deepEqual(links.map((link) => text(link)), ["Thread 0", "Thread 7", "Thread 6", "Thread 5", "Thread 4", "Thread 3"]);
  for (const link of links) assert.match(link.props.href, /workspace_id=a\+b/);
  act(() => home.unmount());
});
