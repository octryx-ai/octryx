// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20Runtime.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, box, load, noop, render, text } from "./renderGuardHarness.mjs";

const { describeModelSelection, modelOptionText } = load("chat/composer/modelSelection.ts");
const describe = (selectedId, options, pillLabel = "Auto") => describeModelSelection({ selectedId, options, pillLabel });
const hasClass = (root, name) => root.findAll((node) => typeof node.type === "string"
  && String(node.props.className ?? "").split(" ").includes(name));

test("Automatic names its model only when the server's option names it", () => {
  const labelled = describe("", [{ value: "", label: "Automatic · Model A" }], "Automatic · Model A");
  assert.equal(labelled.label, "Automatic · Model A");
  assert.match(labelled.explanation, /currently uses Model A/);

  const identified = describe("", [{ value: "", label: "Automatic", modelId: "model-b" }], "Automatic");
  assert.equal(identified.label, "Automatic · model-b");
  assert.match(identified.explanation, /currently uses model-b/);

  for (const options of [[], [{ value: "", label: "Automatic" }], [{ value: "", label: "Auto" }, { value: "t1", label: "Model C" }]]) {
    const unknown = describe("", options, options[0]?.label ?? "Auto");
    assert.equal(unknown.label, options[0]?.label ?? "Auto");
    assert.match(unknown.explanation, /not known before sending/);
    assert.doesNotMatch(unknown.explanation, /currently uses|Model C/);
  }
});

test("an explicit model is not described as automatic; a missing or blocked one says so", () => {
  const options = [{ value: "", label: "Automatic" }, { value: "t1", label: "Model C" },
    { value: "t2", label: "Model D", disabled_reason: "Not allowed" }];
  assert.equal(describe("t1", options, "Model C").explanation, "Model C is selected for the next message.");
  assert.match(describe("t2", options, "Model D").explanation, /Model D is unavailable: Not allowed/);
  const missing = describe("gone", options);
  assert.equal(missing.missing, true);
  assert.equal(missing.label, "Unavailable model");
  assert.equal(describe("gone", [], "Auto").missing, false, "options that are not loaded prove nothing");
  assert.equal(modelOptionText(options[2]), "Model D · Not allowed");
  assert.equal(modelOptionText(options[1]), "Model C");
});

test("German translates the platform's automatic labels and no model name", () => {
  assert.equal(modelOptionText({ value: "", label: "Automatic · Model A" }, "de"), "Automatisch · Model A");
  assert.equal(modelOptionText({ value: "", label: "Automatic fallback chain" }, "de"), "Automatische Fallback-Kette");
  assert.equal(modelOptionText({ value: "", label: "Automatic fallback chain" }, "en"), "Automatic fallback chain");
  assert.equal(modelOptionText({ value: "t1", label: "Automatic fallback chain" }, "de"), "Automatic fallback chain");
});

function pillProps({ runtimePillLabel = "Automatic", ...overrides } = {}) {
  const runtimeOptions = [{ value: "", label: "Automatic" }, { value: "t2", label: "Model D", disabled_reason: "Not allowed" }];
  return {
    runOn: createElement("span", { "data-testid": "run-on" }, "target"), composerDisabled: false,
    model: describe(overrides.selectedRuntimeTargetId ?? "", runtimeOptions, runtimePillLabel),
    selectedRuntimeTargetId: "", setSelectedRuntimeTargetId: noop, runtimeOptions, selectedThinkingLevel: "light", setSelectedThinkingLevel: noop, workflowOptions: [], selectedWorkflowKey: "",
    setSelectedWorkflowKey: noop, workflowPillLabel: "Automatic", selectedWorkflowCapability: "", ...overrides,
  };
}

const routingPills = () => load("chat/composer/ComposerRoutingPills.tsx", {
  ChatShellIcons: { BrainIcon: () => null }, ModeOfWorkPill: { ModeOfWorkPill: box("workflow") },
}).ComposerRoutingPills;

test("the routing controls caption the reasoning switch, show the location and describe the model", async () => {
  const view = await render(routingPills(), pillProps());
  const { root } = view;
  assert.equal(text(hasClass(root, "composer-switch__caption")[0]), "Thinking");
  const select = root.findByProps({ "aria-label": "Model" });
  const note = root.findByProps({ id: select.props["aria-describedby"] });
  assert.match(text(note), /not known before sending/);
  assert.equal(note.props.className, "composer-route-note", "the explanation is readable next to the choice");
  assert.equal(select.findAllByType("option")[1].props.disabled, true);
  assert.equal(root.findAllByProps({ "data-testid": "run-on" }).length, 1, "the run location needs no second disclosure");
  assert.equal(root.findAll((node) => node.props["aria-expanded"] !== undefined).length, 0);
  act(() => view.unmount());
});

test("a selected model that is no longer offered stays selected as an unavailable entry", async () => {
  const view = await render(routingPills(), pillProps({ selectedRuntimeTargetId: "gone", runtimePillLabel: "Auto" }));
  const select = view.root.findByProps({ "aria-label": "Model" });
  const entry = select.findAllByType("option").find((option) => option.props.value === "gone");
  assert.equal(entry.props.disabled, true);
  assert.match(text(view.root.findByProps({ "data-testid": "composer-model-pill" })), /^ModelUnavailable model/);
  act(() => view.unmount());
});

test("a device target shows neither the Server location nor the Server's model explanation", async () => {
  const view = await render(routingPills(), pillProps({ hideServerOnly: true }));
  assert.equal(view.root.findAllByProps({ "data-testid": "composer-model-pill" }).length, 0);
  assert.equal(hasClass(view.root, "composer-route-note").length, 0);
  assert.equal(view.root.findAllByProps({ "data-testid": "run-on" }).length, 1);
  act(() => view.unmount());
});

function submitButton(overrides) {
  const { useComposerFooterParts } = load("chat/composerFooterParts.tsx", {
    ComposerRoutingPills: { ComposerRoutingPills: box("pills") }, RunOnControls: { RunOnControls: box("run-on") },
    ComposerUtilityActions: { ComposerUtilityActions: box("utility") },
  });
  const Host = (props) => useComposerFooterParts(props).submitButton;
  return render(Host, { selectedSession: null, composerValue: "", draftAttachments: [], sending: false,
    runtimeOptions: [], runtimePillLabel: "Automatic", selectedRuntimeTargetId: "", workflowOptions: [],
    selectedWorkflowKey: "", workflowPillLabel: "Automatic", selectedThinkingLevel: "light",
    uploadingAttachments: false, selectedSessionIsRunning: false, handleSend: noop, handleStop: noop, ...overrides });
}

test("the submit button keeps its name and says why it cannot send", async () => {
  const cases = [
    [{}, true, "Write a message or attach a file to send"],
    [{ uploadingAttachments: true }, true, "Wait for the upload to finish"],
    [{ composerValue: "hi", selectedSessionIsArchived: true }, true, "Restore this thread to send a message"],
    [{ composerValue: "hi", sending: true }, true, "Sending…"],
    [{ composerValue: "hi" }, false, "Send message"],
    [{ draftAttachments: [{ id: "f1" }] }, false, "Send message"],
  ];
  for (const [props, disabled, title] of cases) {
    const view = await submitButton(props);
    const button = view.root.findByProps({ "aria-label": "Send message" });
    assert.equal(button.props.disabled, disabled);
    assert.equal(button.props.title, title);
    assert.equal(button.props["aria-busy"], Boolean(props.sending));
    act(() => view.unmount());
  }
  const running = await submitButton({ selectedSessionIsRunning: true });
  const stop = running.root.findByProps({ "aria-label": "Stop run" });
  assert.deepEqual([stop.props.disabled, stop.props.title], [false, "Stop run"]);
  act(() => running.unmount());
});

test("agent and files form one message context, and the file input survives its changes", async () => {
  const { ComposerShell } = load("chat/ComposerShell.tsx", {
    ComposerNotices: { ComposerNotices: () => null }, ModelGatewayNotice: { ModelGatewayNotice: () => null },
    useChatLayoutMode: { useChatLayoutMode: () => "desktop" }, useMyRole: { useMyRole: () => null },
    myRoleModel: { roleChatNotice: () => null }, writePlanView: { writePlanNotice: () => null },
    ComposerFooterControls: { ComposerFooterControls: box("footer") },
  });
  // A stable callback ref runs once per mount and once per unmount.
  let fileInputRefCalls = 0;
  const countFileInput = () => { fileInputRefCalls += 1; };
  const props = (overrides = {}) => ({
    selectedSession: null, agentIdentity: null, chatAgentOptions: [], slashCommands: [], draftAttachments: [],
    uploadingAttachments: false, slashCommand: { open: false, query: "" }, atMention: { open: false, query: "" },
    fileInputRef: countFileInput, textareaRef: { current: null }, composerValue: "", projectPillLabel: "Workspace",
    ...overrides,
  });
  const view = await render(ComposerShell, props());
  const { root } = view;
  assert.equal(fileInputRefCalls, 1);
  assert.equal(root.findAllByProps({ "aria-label": "Message context" }).length, 0);
  assert.equal(root.findByType("textarea").props["aria-label"], "Message Octryx");

  act(() => view.update(createElement(ComposerShell, props({
    agentIdentity: { role: "selected", label: "Agent A", clearable: true },
    draftAttachments: [{ id: "f1", name: "notes.txt", sizeBytes: 12, url: "/f1" }],
  }))));
  const context = root.findByProps({ role: "group", "aria-label": "Message context" });
  assert.match(text(context), /Agent A.*notes\.txt/);
  assert.equal(context.findAllByProps({ "aria-label": "Remove notes.txt" }).length, 1);
  assert.equal(fileInputRefCalls, 1, "the file input is not remounted");
  assert.equal(context.findAllByProps({ type: "file" }).length, 1);
  act(() => view.unmount());
});
