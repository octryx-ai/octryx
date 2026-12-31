// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/composerSettings.test.mjs
//
// The composer shows the message actions and one settings summary; every choice is behind it, and folding never hides
// where a message runs or a selection that cannot be used. The entry follows a language change.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, box, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const byTestId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const freshI18n = () => load("i18n/index.ts");
const WORKFLOWS = [{ key: "fix", title: "Fix", capability_class: "change" }, { key: "none", title: "No workflow", selection: "no_workflow" }];

function footer({ target = { kind: "server" }, devices = [], i18n = freshI18n() } = {}) {
  const { ComposerFooterControls } = load("chat/ComposerFooterControls.tsx", {
    index: i18n,
    RunOnControls: { RunOnControls: box("run-on") },
    executionTarget: {
      useExecutionTarget: () => target,
      runsOnOwnDevice: (value) => value.kind === "device" && value.deviceId !== "pool",
    },
    devicesApi: { loadMyDevices: async () => { if (!devices) throw new Error("offline"); return { items: devices }; } },
  });
  return ComposerFooterControls;
}

const footerProps = (overrides = {}) => ({
  layoutMode: "desktop", composerDisabled: false, uploadingAttachments: false, fileInputRef: { current: null },
  runtimePillLabel: "Automatic · Model A", selectedRuntimeTargetId: "", setSelectedRuntimeTargetId: noop,
  runtimeOptions: [{ value: "", label: "Automatic · Model A" }, { value: "t2", label: "Model B", disabled_reason: "Not allowed" }],
  projectPillLabel: "Workspace", selectedProjectId: "p1", selectedThinkingLevel: "light", setSelectedThinkingLevel: noop,
  workflowOptions: WORKFLOWS, selectedWorkflowKey: "", setSelectedWorkflowKey: noop, workflowPillLabel: "Automatic",
  selectedWorkflowCapability: "", sttAvailable: true, sttListening: false, startSTT: noop, selectedSession: null,
  ttsEnabled: false, selectedSessionIsRunning: false, selectedSessionIsArchived: false, sending: false, composerValue: "",
  draftAttachments: [], textareaRef: { current: null }, handleComposerChange: noop, handleStop: noop, handleSend: noop,
  ...overrides,
});

const summaryOf = (view) => text(byTestId(view.root, "composer-settings-summary")[0]);
const attentionOf = (view) => byTestId(view.root, "composer-settings-attention").map(text);
const panelOf = (view) => view.root.findByProps({ id: "composer-settings-panel" });

test("folded, the composer shows attach, mention, voice, one summary and send", async () => {
  for (const layoutMode of ["desktop", "phone"]) {
    const view = await render(footer(), footerProps({ layoutMode }));
    const names = view.root.findAllByType("button").map((button) => button.props["aria-label"] ?? "summary");
    assert.deepEqual([...names].sort(), ["Attach files", "Mention agent or file", "Send message", "Voice input", "summary"]);
    assert.equal(view.root.findAllByType("select").length, 0);
    assert.equal(summaryOf(view), "Message settings: Server· Automatic · Model A · Thinking: Quick");
    act(() => view.unmount());
  }
});

test("opening the summary gives every choice and the command entry; Escape folds it unless a list is open", async () => {
  const typed = [];
  const view = await render(footer(), footerProps({ composerValue: "hi ", handleComposerChange: (value) => typed.push(value) }));
  const trigger = () => byTestId(view.root, "composer-settings-summary")[0];
  act(() => trigger().props.onClick());
  assert.equal(trigger().props["aria-expanded"], true);
  assert.deepEqual(panelOf(view).findAllByType("select").map((select) => select.props["aria-label"]), ["Workflow", "Model"]);
  assert.equal(panelOf(view).findAllByProps({ "aria-label": "Thinking" }).length, 1);
  assert.equal(byTestId(panelOf(view), "run-on").length, 1);

  const press = (key, openList) => act(() => panelOf(view).props.onKeyDown({
    key, stopPropagation: noop, currentTarget: { querySelector: () => openList },
  }));
  press("Escape", {});
  assert.equal(panelOf(view).props.hidden, false, "an open list closes first");
  press("Escape", null);
  assert.equal(panelOf(view).props.hidden, true);

  act(() => trigger().props.onClick());
  const command = panelOf(view).findAllByType("button").find((button) => text(button) === "Insert slash command");
  act(() => command.props.onClick());
  assert.deepEqual(typed, ["hi /"], "the draft is kept");
  assert.equal(panelOf(view).props.hidden, true);
  act(() => view.unmount());
});

test("an explicit workflow shows with its class; a selection that cannot be used is said while folded", async () => {
  const Footer = footer();
  const view = await render(Footer, footerProps({ selectedWorkflowKey: "fix" }));
  assert.match(summaryOf(view), /Server· Fix \(Change\) · Automatic · Model A/);
  assert.deepEqual(attentionOf(view), []);

  const update = (overrides) => act(() => view.update(createElement(Footer, footerProps(overrides))));
  update({ selectedWorkflowKey: "gone" });
  assert.match(attentionOf(view)[0], /workflow is not available in this Workspace/);
  update({ selectedWorkflowKey: "gone", workflowOptions: [] });
  assert.deepEqual(attentionOf(view), [], "options that are not loaded prove nothing");
  update({ selectedRuntimeTargetId: "t2", runtimePillLabel: "Model B" });
  assert.match(attentionOf(view)[0], /Model B is unavailable: Not allowed/);
  update({ selectedRuntimeTargetId: "gone", runtimePillLabel: "Auto" });
  assert.match(summaryOf(view), /Unavailable model/);
  assert.match(attentionOf(view)[0], /no longer offered/);
  act(() => view.unmount());
});

test("a device target names the device, folder and profile, and warns when it is not one of the person's devices", async () => {
  const target = { kind: "device", deviceId: "d1", folder: "/src", profile: "seat" };
  const listed = await render(footer({ target, devices: [{ id: "d1", name: "Laptop", profiles: [], folders: [] }] }), footerProps());
  await flush();
  assert.equal(summaryOf(listed), "Message settings: Laptop· /src · Profile: seat · Thinking: Quick");
  assert.deepEqual(attentionOf(listed), []);
  assert.equal(byTestId(panelOf(listed), "run-on").length, 1, "mounted while folded");
  act(() => listed.unmount());

  const removed = await render(footer({ target, devices: [] }), footerProps());
  await flush();
  assert.match(attentionOf(removed)[0], /not one of your devices/);
  act(() => removed.unmount());

  const failed = await render(footer({ target, devices: null }), footerProps());
  await flush();
  assert.match(summaryOf(failed), /Your device/);
  assert.deepEqual(attentionOf(failed), [], "a failed read is no proof");
  act(() => failed.unmount());
});

test("the footer follows a language change and leaves names as they are", async () => {
  const i18n = freshI18n();
  const proposal = { status: "needs_confirmation", workflowKey: "k", workflowTitle: "Knowledge request", reason: "Asked.", decision: null };
  const view = await render(footer({ i18n }), footerProps({
    workflowPillLabel: "Suggested: Knowledge request: Asked.", selectedSession: { id: "s1", workflowProposal: proposal },
  }));
  assert.match(summaryOf(view), /Suggested: Knowledge request: Asked\./);
  await act(async () => i18n.setLocale("de"));
  assert.equal(summaryOf(view),
    "Nachrichteneinstellungen: Server· Vorgeschlagen: Knowledge request: Asked. · Automatisch · Model A · Denken: Kurz");
  assert.equal(view.root.findAllByProps({ "aria-label": "Nachricht senden" }).length, 1);
  act(() => byTestId(view.root, "composer-settings-summary")[0].props.onClick());
  const options = panelOf(view).findAllByType("option").map(text);
  assert.deepEqual(options, ["Automatisch", "Fix · Änderung", "Kein Workflow", "Automatisch · Model A", "Model B · Not allowed"]);
  await act(async () => i18n.setLocale("en"));
  assert.match(summaryOf(view), /^Message settings: Server/);
  act(() => view.unmount());
});

test("the empty chat and the notices follow the language; server text is shown as received", async () => {
  const i18n = freshI18n();
  const { EmptyState } = load("chat/EmptyState.tsx", { index: i18n });
  const { ComposerNotices } = load("chat/ComposerNotices.tsx", { index: i18n, StatusLabel: { StatusLabel: (p) => createElement("b", null, p.label) } });
  const empty = await render(EmptyState, { projectName: "Cedar", projectId: "ws" });
  const notices = await render(ComposerNotices, {
    editingMessage: null, resumeComposerCopy: null, generateTaskResult: null, planNotice: "Write plan confirmed · 2 writes · scope Repo A",
    roleNotice: { kind: "trusted", text: "Trusted role (Lead): x", roles: "Lead" },
  });
  assert.equal(empty.toJSON(), null);
  assert.match(text(notices.root), /Trusted role \(Lead\): xWrite planconfirmed · 2 writes · scope Repo A/);

  await act(async () => i18n.setLocale("de"));
  assert.equal(empty.toJSON(), null);
  assert.match(text(notices.root), /Vertrauenswürdige Rolle \(Lead\).*ohne Planbestätigung/);
  assert.match(text(notices.root), /bestätigt · 2 Schreibvorgänge · Umfang Repo A/);

  act(() => notices.update(createElement(ComposerNotices, {
    editingMessage: null, resumeComposerCopy: null, generateTaskResult: null,
    roleNotice: { kind: "empty", text: "Reason from the server.", workspace: "Cedar", hint: "x" },
  })));
  assert.match(text(notices.root), /Keine Tools in CedarReason from the server\./);
  act(() => empty.unmount());
  act(() => notices.unmount());
});
