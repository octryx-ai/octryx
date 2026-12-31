// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/componentModuleExtraction.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";

import { act, load as loadStubbed, render } from "./renderGuardHarness.mjs";
import { load } from "./workCodingSupport.mjs";

const plain = (value) => JSON.parse(JSON.stringify(value));

test("a changed coding rule keeps its id and its file tools", () => {
  const { builtInOnly, draftOf, savedRule, EDIT_PLACES } = load("chat/coding/governance/codingRuleDraft.ts");
  const current = { id: "env-files", kind: "path_denied", tools: ["Read"], glob: "**/.env" };
  assert.deepEqual(plain(draftOf(current)), { kind: "path_denied", command: "", argument: "", glob: "**/.env" });
  assert.deepEqual(plain(savedRule({ ...draftOf(current), glob: "**/*.pem" }, current, ["env-files"])),
    { id: "env-files", kind: "path_denied", tools: ["Read"], glob: "**/*.pem" });
  assert.equal(draftOf(null).kind, "command_prefix_denied");
  assert.equal(draftOf({ id: "a", kind: "command_prefix_denied", prefix: ["git", "push"] }).command, "git push");
  assert.equal(builtInOnly({ sources: ["Built-in"] }), true);
  assert.equal(builtInOnly({ sources: ["Built-in", "Workspace"] }), false);
  assert.equal(EDIT_PLACES.pipeline, "Delivery pipeline");
});

test("paired phones are read from the payload; incomplete rows are left out", () => {
  const { readPhones } = load("chat/devices/myPhonesModel.ts");
  assert.deepEqual(plain(readPhones({ items: [{ id: "p1", name: "Phone", created_at: "2026-01-01", this_device: true }, { id: "p2" }, null] })),
    [{ id: "p1", name: "Phone", createdAt: "2026-01-01", lastSeenAt: null, expiresAt: "", current: true }]);
  assert.deepEqual(plain(readPhones(null)), []);
});

test("the remedy button and its providers share one Workspace context", () => {
  const { RemedyWorkspaceContext } = load("chat/devices/remedyWorkspace.ts");
  assert.ok(RemedyWorkspaceContext.Provider);
});

test("a transcript viewer opens and closes, and only when there are items", async () => {
  const { useTranscriptViewer } = loadStubbed("chat/transcripts/useTranscriptViewer.tsx", {
    TranscriptViewer: { TranscriptViewer: ({ onClose }) => createElement("button", { onClick: onClose }) },
  });
  let state;
  const Probe = ({ items }) => { state = useTranscriptViewer(items); return state.viewer; };
  const view = await render(Probe, { items: [{ id: "t1" }] });
  const viewers = () => view.root.findAll((node) => node.type === "button");
  assert.equal(state.available, true);
  assert.equal(viewers().length, 0);
  await act(async () => state.open());
  assert.equal(viewers().length, 1);
  await act(async () => viewers()[0].props.onClick());
  assert.equal(viewers().length, 0);
  await render(Probe, { items: [] });
  assert.equal(state.available, false);
  await act(async () => state.open());
  assert.equal(state.viewer, null);
});

test("the phone's pending writes hold only connector writes that wait", () => {
  const { pendingWrites } = load("mobile/pendingWriteApprovals.ts");
  const preview = { connection: "main", details: ["connector: tracker", "summary: Fix login"] };
  const approval = { id: "a1", title: " ", changePreview: { toolName: "tracker_create", preview } };
  const [write, ...rest] = pendingWrites([approval, { ...approval, id: "a2", status: "approved" }, { id: "a3" }, null]);
  assert.equal(rest.length, 0);
  assert.equal(write.id, "a1");
  assert.equal(write.view.title, "Tracker create");
  assert.equal(pendingWrites([{ ...approval, title: "Create task" }])[0].view.title, "Create task");
  assert.deepEqual(plain(pendingWrites(null)), []);
});

test("a decided write plan stays only when it was decided on this page", () => {
  const { pendingWritePlans } = load("mobile/pendingWriteApprovals.ts");
  const plan = (id, status) => ({ id, status, approvedBy: "u1", changePreview: { preview: { kind: "write_plan", writes: [] } } });
  const approvals = [plan("open", "PENDING"), plan("here", "approved"), plan("elsewhere", "approved")];
  const shown = pendingWritePlans(approvals, new Set(["here"]), "u1");
  assert.deepEqual(plain(shown.map(({ id, decided }) => [id, decided])), [["open", false], ["here", true]]);
  assert.deepEqual(plain(shown[1].decider), { approvedBy: "u1", approvedByName: null, currentUserId: "u1" });
});

test("the phone's plugin requests go through the phone session", async () => {
  const calls = [];
  const fetch = async (url) => { calls.push(String(url)); return { ok: true, status: 200, json: async () => ({ ok: 1 }), text: async () => '{"ok":1}' }; };
  const { phoneFetch } = load("mobile/phoneFetch.ts", { fetch });
  await phoneFetch("/api/v1/plugins");
  assert.ok(calls[0].endsWith("/api/v1/plugins"));
});
