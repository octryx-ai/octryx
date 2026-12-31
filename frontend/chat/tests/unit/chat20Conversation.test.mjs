// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20Conversation.test.mjs
//
// The conversation puts the answer before its technical steps, keeps every pending decision reachable above the
// composer without a second set of decision buttons, and sends one decision per approval on a double click.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import { createElement } from "react";
import { act, box, flush, load, noop, render, text } from "./renderGuardHarness.mjs";
import { pendingDecisions } from "../../src/chat/approvalQueueModel.ts";

const read = (relative) => fs.readFileSync(new URL(`../../src/${relative}`, import.meta.url), "utf8");
const testIds = (view) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"])
  .map((node) => node.props["data-testid"]);

// ---- the answer first ---------------------------------------------------------------------------

async function bubble(overrides, inspect = noop) {
  const { MessageBubbleContent } = load("chat/messageBubbleContent.tsx", {
    MessageBubbleHeader: { MessageBubbleHeader: box("header"), MessageBubbleAvatar: box("avatar") },
    MessageBubbleActions: { MessageBubbleActions: box("actions") },
    messageBubblePanels: { MessageThinkingPanel: box("thinking"), MessagePerformancePanel: box("performance") },
    ToolStepFold: { ToolStepFold: box("steps") },
    traceToolEventList: { ToolEventList: () => null },
    TurnPlanSummary: { TurnPlanSummary: box("plan") },
    turnDiffSummary: { TurnDiffSummary: box("diff") },
    traceTurnTraceModal: { TurnTraceModal: () => null },
    MarkdownRenderer: { MarkdownRenderer: box("answer") },
    WorkflowProposalOptions: { WorkflowProposalOptions: box("proposal") },
    ContentObligationNotices: { ContentObligationNotices: box("notices") },
    TurnExecutionStatusCard: { TurnExecutionStatusCard: box("status") },
    installedChat: { providerChat: [] },
    DiagramViewer: { DiagramViewer: box("diagram") },
    messageBubbleToolArtifacts: { ToolArtifacts: () => null },
    messageBubbleFeedback: { MessageFeedbackBar: () => null },
    AnswerSourcesButton: { AnswerSourcesButton: () => null },
  });
  const view = await render(MessageBubbleContent, {
    message: { id: "a1", role: "assistant", content: "Answer", toolEvents: [] }, displayContent: "Answer",
    isUser: false, isThinking: false, toolOnlyAssistant: false, theme: "light", actionsDisabled: false,
    executionSummary: { status: "ready", summary: { workflowProposal: {}, contentObligations: [] } },
    ...overrides,
  });
  await flush();
  await flush();
  inspect(view.root);
  const shown = testIds(view).filter((id) => ["proposal", "answer", "steps", "plan", "diff", "status"].includes(id));
  act(() => view.unmount());
  return shown;
}

test("an answer stands before its steps, plan and diff; a workflow decision stays above it", async () => {
  assert.deepEqual(await bubble({}), ["proposal", "answer", "steps", "plan", "diff", "status"]);
});

test("a turn without an answer yet keeps its steps on top; a user message has none", async () => {
  const empty = { message: { id: "a1", role: "assistant", content: "", toolEvents: [] }, displayContent: "" };
  assert.deepEqual(await bubble({ ...empty, toolOnlyAssistant: true }), ["steps", "plan", "diff", "proposal", "status"]);
  assert.deepEqual(await bubble({ isUser: true }), ["answer", "status"]);
});

test("a historical tool without its pack keeps the generic bubble and execution steps", async () => {
  const toolEvents = ["list_confluence_page_updates", "sync_confluence_knowledge_map"].map((toolName, id) =>
    ({ id: String(id), toolName, status: "completed", result: { project_name: "private result" } }));
  const message = { id: "a1", role: "assistant", content: "", toolEvents };
  const shown = await bubble({ message, displayContent: "", toolOnlyAssistant: true }, (root) => {
    assert.equal(text(root.findByProps({ className: "message-bubble__empty" })), "Tool execution");
    assert.equal(root.findAllByProps({ className: "tool-inline-list" }).length, 0);
    assert.doesNotMatch(text(root), /private result/);
  });
  assert.ok(shown.includes("steps"));
});

// ---- which decisions wait -----------------------------------------------------------------------

const message = (id, role, createdAt, turnTraceId = null) =>
  ({ kind: "message", id: `message-${id}`, message: { id, role, createdAt, turnTraceId } });
const approval = (id, fields = {}) => ({
  id, status: "pending", action: "run_tool", requestedBy: "u1", title: `Decision ${id}`, createdAt: "2026-01-01T10:05:00Z", ...fields,
});
const card = (record) => ({ kind: "approval", id: `approval-${record.id}`, approval: record });
const held = approval("w", { action: "workflow_proposal.confirm:x", createdAt: "2026-01-01T10:01:00Z" });
const proposal = { proposalId: "p", status: "needs_confirmation", decision: null, workflowTitle: "Review", workflowKey: "review" };

test("only pending decisions are listed, oldest first, each once", () => {
  const timeline = [
    message("u1", "user", "2026-01-01T10:00:00Z"), message("a1", "assistant", "2026-01-01T10:02:00Z", "t1"),
    message("u2", "user", "2026-01-01T10:04:00Z"), message("a2", "assistant", "2026-01-01T10:04:30Z", "t2"),
    card(approval("1")), card(approval("2", { status: "approved" })),
  ];
  const found = pendingDecisions({ timeline, approvals: [held, approval("1")], proposal });
  assert.deepEqual(found.map(({ id, targetId, title }) => [id, targetId, title]), [
    ["w", "message-a1", 'Run the workflow "Review"?'],
    ["1", "approval-1", "Decision 1"],
  ]);
});

test("a decided proposal is not listed; one whose message is not loaded has no target", () => {
  const timeline = [message("u9", "user", "2026-01-01T11:00:00Z"), message("a9", "assistant", "2026-01-01T11:01:00Z", "t9")];
  assert.deepEqual(pendingDecisions({ timeline, approvals: [held], proposal: { ...proposal, decision: "apply" } }), []);
  assert.deepEqual(pendingDecisions({ timeline, approvals: [{ ...held, status: "approved" }], proposal }), []);
  assert.equal(pendingDecisions({ timeline, approvals: [held], proposal })[0].targetId, null);
  assert.deepEqual(pendingDecisions({ timeline: undefined, approvals: undefined, proposal: null }), []);
});

// ---- the bar above the composer -----------------------------------------------------------------

const jumpModule = load("chat/messageTimelineJump.ts");

async function composer(displayTimeline, approvals = []) {
  const jumps = [];
  const { renderWorkspaceComposer } = load("chat/workspaceComposer.tsx", {
    ComposerShell: { ComposerShell: box("composer") }, messageTimelineJump: jumpModule,
  });
  const Timeline = () => {
    jumpModule.useTimelineJumpTarget((id) => { jumps.push(id); return true; });
    return null;
  };
  const Host = (props) => createElement(jumpModule.TimelineJumpScope, null, createElement(Timeline),
    renderWorkspaceComposer(props, null, null));
  const props = { selectedSession: { id: "s1", workflowProposal: approvals.length ? proposal : null },
    chatState: { selectedApprovals: approvals }, displayTimeline };
  return { view: await render(Host, props), jumps };
}

test("the bar above the composer walks through the waiting decisions and never decides one", async () => {
  const { view, jumps } = await composer([card(approval("1")), card(approval("2"))]);
  assert.deepEqual(testIds(view).filter((id) => /^(pending-decisions|composer)$/.test(id)), ["pending-decisions", "composer"]);
  const bar = view.root.findByProps({ "data-testid": "pending-decisions" });
  assert.match(text(bar), /2 decisions waiting/);
  assert.match(text(bar), /Decision 1/);
  const buttons = () => bar.findAllByType("button");
  assert.deepEqual(buttons().map(text), ["Review next"], "the decision buttons stay on the card");
  for (let i = 0; i < 3; i += 1) act(() => buttons()[0].props.onClick());
  assert.deepEqual(jumps, ["approval-1", "approval-2", "approval-1"]);
  act(() => view.unmount());
});

test("no waiting decision shows no bar; a decision that is not loaded says how to reach it", async () => {
  const none = await composer([message("u1", "user", "2026-01-01T10:00:00Z")]);
  assert.equal(none.view.root.findAllByProps({ "data-testid": "pending-decisions" }).length, 0);
  act(() => none.view.unmount());
  const far = await composer([message("u9", "user", "2026-01-01T11:00:00Z")], [held]);
  const bar = far.view.root.findByProps({ "data-testid": "pending-decisions" });
  assert.match(text(bar), /1 decision waiting/);
  assert.match(text(bar), /Load older messages to decide/);
  assert.equal(bar.findAllByType("button").length, 0);
  act(() => far.view.unmount());
});

test("the timeline takes the jump and moves the focus to the decision", () => {
  const focused = [];
  const node = (id) => ({ dataset: { timelineId: id }, focus: (options) => focused.push([id, options.preventScroll]) });
  const nodes = [node("approval-1"), node("approval-2")];
  jumpModule.focusTimelineItem({ querySelectorAll: () => nodes }, "approval-2");
  assert.deepEqual(focused, [["approval-2", true]]);
  assert.equal(nodes[1].tabIndex, -1);
  assert.match(read("chat/MessageTimeline.tsx"), /useTimelineJumpTarget\(/);
  assert.match(read("chat/MessageTimeline.tsx"), /data-timeline-id=/);
  assert.match(read("chat/workspacePrimaryContentRender.tsx"), /<TimelineJumpScope>/);
});

// ---- one decision per approval ------------------------------------------------------------------

test("a double click sends one decision; a later retry and another approval still go through", async () => {
  let now = 10_000;
  class Clock extends Date { static now() { return now; } }
  const { ApprovalBubble } = load("chat/ApprovalBubble.tsx", { ApprovalPreview: { ApprovalPreview: () => null } }, { Date: Clock });
  const sent = [];
  const props = (id) => ({ approval: approval(id), onDecision: (record, kind) => sent.push(`${record.id}:${kind}`), onRetryFromApproval: noop });
  const view = await render(ApprovalBubble, props("1"));
  const click = (label) => act(() => view.root.findAllByType("button").find((button) => text(button) === label).props.onClick());
  click("Allow once");
  click("Allow once");
  click("Deny");
  assert.deepEqual(sent, ["1:approve"]);
  now += 1_500;
  click("Allow once");
  assert.deepEqual(sent, ["1:approve", "1:approve"], "a refused request can be sent again");
  act(() => view.update(createElement(ApprovalBubble, props("2"))));
  click("Deny");
  assert.equal(sent.at(-1), "2:reject");
  act(() => view.unmount());
});
