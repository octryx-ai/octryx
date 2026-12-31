// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/chat20fixconversation.test.mjs
//
// One decision per approval while its request runs, a fresh timeline per chat, and no jump to another turn's answer.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement, useState } from "react";
import { act, box, load, noop, render, text } from "./renderGuardHarness.mjs";
import { pendingDecisions } from "../../src/chat/approvalQueueModel.ts";

// ---- one decision per approval ------------------------------------------------------------------

const approval = (id) => ({
  id, status: "pending", action: "run_tool", requestedBy: "u1", title: `Decision ${id}`, createdAt: "2026-01-01T10:05:00Z",
});

function timelineRows() {
  const clock = { now: 10_000 };
  class Clock extends Date { static now() { return clock.now; } }
  const { renderWorkspaceTimelineItem } = load("chat/workspaceTimelineItem.tsx", {
    MessageBubble: { MessageBubble: () => null }, ApprovalPreview: { ApprovalPreview: () => null },
  }, { Date: Clock });
  const requests = [];
  const handleApprovalDecision = (record, kind) =>
    new Promise((resolve) => { requests.push({ sent: `${record.id}:${kind}`, settle: resolve }); });
  const Row = ({ id }) => renderWorkspaceTimelineItem({ kind: "approval", id: `approval-${id}`, approval: approval(id) }, {
    approvalRetryPromptById: new Map(), referencedArtifactsByMessageId: new Map(), composerDisabled: false,
    handleApprovalDecision, handleRetryFromApproval: noop, handleRetryFromChangePreview: noop,
  }, new Set(), new Set());
  return { Row, clock, requests, sent: () => requests.map((request) => request.sent) };
}

const button = (view, label) => view.root.findAllByType("button").find((node) => text(node) === label);
const click = (view, label) => act(() => { button(view, label).props.onClick(); });
const settle = (request) => act(async () => { request.settle(); });

test("a slow decision locks both buttons until it settles; a refused one can then be sent again", async () => {
  const { Row, clock, requests, sent } = timelineRows();
  const view = await render(Row, { id: "1" });
  click(view, "Allow once");
  clock.now += 5_000;
  click(view, "Allow once");
  click(view, "Deny");
  assert.deepEqual(sent(), ["1:approve"]);
  assert.equal(button(view, "Allow once").props.disabled, true);
  assert.equal(button(view, "Deny").props.disabled, true);
  await settle(requests[0]);
  assert.equal(button(view, "Deny").props.disabled, false);
  click(view, "Deny");
  assert.deepEqual(sent(), ["1:approve", "1:reject"]);
  await settle(requests[1]);
  act(() => view.unmount());
});

test("the lock outlives a card that scrolls out of the list and leaves other approvals free", async () => {
  const { Row, clock, requests, sent } = timelineRows();
  const first = await render(Row, { id: "1" });
  click(first, "Allow once");
  act(() => first.unmount());
  clock.now += 5_000;
  const again = await render(Row, { id: "1" });
  const other = await render(Row, { id: "2" });
  assert.equal(button(again, "Deny").props.disabled, true);
  click(again, "Deny");
  assert.equal(button(other, "Deny").props.disabled, false);
  click(other, "Deny");
  assert.deepEqual(sent(), ["1:approve", "2:reject"]);
  await settle(requests[0]);
  assert.equal(button(again, "Deny").props.disabled, false);
  await settle(requests[1]);
  act(() => { again.unmount(); other.unmount(); });
});

// ---- a fresh timeline per chat ------------------------------------------------------------------

test("another chat mounts a fresh timeline; an update of the same chat keeps it", async () => {
  let mounts = 0;
  const MessageTimeline = () => {
    const [mount] = useState(() => { mounts += 1; return mounts; });
    return createElement("div", { "data-testid": "timeline", "data-mount": mount });
  };
  const { WorkspacePrimaryContent } = load("chat/WorkspacePrimaryContent.tsx", {
    MessageTimeline: { MessageTimeline },
    DeviceJobPanel: { DeviceJobPanel: box("job") },
    EmptyState: { EmptyState: box("empty") },
    WorkflowRunBanner: { WorkflowRunBanner: () => null },
    ChildSessionsPanel: { ChildSessionsPanel: () => null },
    ResumeNotice: { ResumeNotice: () => null },
    workspaceComposer: { renderWorkspaceComposer: () => null },
    workspaceTimelineItem: { renderWorkspaceTimelineItem: () => null },
    workflowRunModel: { runRefreshKey: () => "" },
    chatNotFound: { chatNotFoundNotice: () => null },
    chatAgentGuidance: {
      currentChatAgentGuidance: () => null,
      deriveChatAgentPresentation: () => ({ identity: null, toolSurface: "unknown", unusedLaunchAgent: null }),
    },
  });
  const props = (id, title = "Chat") => ({ selectedSession: id ? { id, title } : null, chatState: {}, displayTimeline: [] });
  const view = await render(WorkspacePrimaryContent, props("a"));
  const show = (next) => {
    act(() => view.update(createElement(WorkspacePrimaryContent, next)));
    return view.root.findByProps({ "data-testid": "timeline" }).props["data-mount"];
  };
  assert.equal(show(props("a", "Renamed")), 1);
  assert.equal(show(props("b")), 2);
  assert.equal(show(props(null)), 3);
  act(() => view.unmount());
});

// ---- the held turn's own answer -----------------------------------------------------------------

const message = (id, role, createdAt, turnTraceId = null) =>
  ({ kind: "message", id: `message-${id}`, message: { id, role, createdAt, turnTraceId } });
const held = { ...approval("w"), action: "workflow_proposal.confirm:x", createdAt: "2026-01-01T10:01:00Z" };
const proposal = { proposalId: "p", status: "needs_confirmation", decision: null, workflowTitle: "Review", workflowKey: "review" };
const targetOf = (timeline) => pendingDecisions({ timeline, approvals: [held], proposal })[0].targetId;

test("a later answer is no target while the held turn's request is not loaded", () => {
  const later = message("a9", "assistant", "2026-01-01T11:01:00Z", "t9");
  assert.equal(targetOf([later]), null);
  assert.equal(targetOf([later, message("u10", "user", "2026-01-01T11:02:00Z")]), null);
  assert.equal(targetOf([message("u9", "user", null), later]), null, "a request without a time proves nothing");
});

test("the held turn's answer is the target once its request is loaded", () => {
  const request = (createdAt) => message("u1", "user", createdAt);
  const answer = message("a1", "assistant", "2026-01-01T10:02:00Z", "t1");
  const next = [message("u2", "user", "2026-01-01T10:04:00Z"), message("a2", "assistant", "2026-01-01T10:05:00Z", "t2")];
  assert.equal(targetOf([request("2026-01-01T10:00:00Z"), answer, ...next]), "message-a1");
  assert.equal(targetOf([request(held.createdAt), answer, ...next]), "message-a1", "a request at the held time counts");
  assert.equal(targetOf([request("2026-01-01T10:00:00Z"), ...next]), null, "the held turn has no answer yet");
});
