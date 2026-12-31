import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, button, render, text, workModules } from "./workLocaleSupport.mjs";

test("intake changes language in place and keeps workspace and connection names", async () => {
  let requests = 0;
  const source = { kind: "jira", label: "Jira", work_capable: true, connections: [{ name: "Read only" }],
    knowledge: { sources: 1, last_synced_at: null }, work: null, work_state: "no_intake" };
  const { load, speak } = workModules({}, {
    "/workIntakeApi": { loadIntakeOverview: async () => { requests++; return { sources: [source], intakes: [] }; } },
    "/ConnectorBrandIcon": { ConnectorBrandIcon: () => null },
    "/LoadingState": { LoadingState: () => null },
    "/WorkIntakeSetupDrawer": {},
    "/WorkIntakeRunHistory": {},
    "/workIntakeSetupApi": {},
  });
  const { WorkIntakePage } = load("chat/work/intake/WorkIntakePage.tsx");
  const view = render(createElement(WorkIntakePage, { workspaceId: "w1", workspaceName: "Notes" }));
  await act(async () => {});
  assert.match(text(view.root), /Sources of Notes/);
  assert.ok(button(view.root, "Set up intake"));
  speak("de");
  assert.match(text(view.root), /Quellen von Notes.*Read only/s);
  assert.ok(button(view.root, "Eingang einrichten"));
  speak("en");
  assert.ok(button(view.root, "Set up intake"));
  assert.equal(requests, 1);
  act(() => view.unmount());
});

test("a pending source disconnect changes language, retains its target and cancels without a write", () => {
  let writes = 0;
  const { load, speak } = workModules({}, {
    "/chatApiClient": { readJson: async () => { writes++; } },
  });
  const { WorkFlowSources } = load("chat/work/flows/WorkFlowSources.tsx");
  const props = { workspaceId: "w1", mayConnect: true, suggested: true, sources: [
    { key: "tickets", title: "Ticket queue", available: true, bound: true, settings: {} },
  ] };
  const view = render(createElement(WorkFlowSources, props));
  act(() => button(view.root, "Disconnect").props.onClick());
  speak("de");
  assert.match(text(view.root), /Ticket queue trennen/);
  act(() => button(view.root, "Verbunden lassen").props.onClick());
  assert.equal(writes, 0);
  act(() => view.update(createElement(WorkFlowSources, { ...props, mayConnect: false })));
  assert.equal(button(view.root, "Trennen"), undefined);
  act(() => view.unmount());
});

test("the platform's own sources have German names; other sources keep theirs", () => {
  const { load, speak } = workModules({}, { "/chatApiClient": { readJson: async () => ({}) } });
  const { WorkFlowSources } = load("chat/work/flows/WorkFlowSources.tsx");
  const source = (key, title, builtIn = false) => ({ key, title, builtIn, available: true, bound: true, settings: {} });
  const view = render(createElement(WorkFlowSources, { workspaceId: "w1", mayConnect: false, onChanged() {}, sources: [
    source("trigger", "The change that started this flow", true),
    source("octryx", "Octryx: runs, Work items, Epics, checks, handovers"), source("tickets", "Ticket queue"),
  ] }));
  assert.match(text(view.root), /The change that started this flow.*Octryx: runs, Work items/s);
  speak("de");
  assert.match(text(view.root), /Die Änderung, die diesen Flow gestartet hat.*Octryx: Läufe, Vorgänge, Epics, Prüfungen, Übergaben.*Ticket queue/s);
  assert.doesNotMatch(text(view.root), /The change that started|handovers/);
  act(() => view.unmount());
});

test("a channel cannot be removed again while the first request is pending", async () => {
  let finish;
  const pending = new Promise((resolve) => { finish = resolve; });
  const { load } = workModules({}, { "/chatApiClient": { readJson: () => pending } });
  const { WorkFlowTargets } = load("chat/work/flows/WorkFlowTargets.tsx");
  const view = render(createElement(WorkFlowTargets, { onChanged() {}, targets: [
    { id: "a", name: "Reports", mayRemove: true, own: true, ceiling: "internal" },
  ] }));
  act(() => button(view.root, "Remove").props.onClick());
  act(() => button(view.root, "Remove channel").props.onClick());
  assert.equal(button(view.root, "Remove").props["aria-disabled"], true);
  act(() => button(view.root, "Remove").props.onClick());
  assert.equal(button(view.root, "Remove channel"), undefined);
  await act(async () => finish());
  assert.equal(button(view.root, "Remove").props["aria-disabled"], undefined);
  act(() => view.unmount());
});
