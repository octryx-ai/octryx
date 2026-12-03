// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/sessionLessons.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import { LESSONS_ACTION, lessonsWords, useSessionLessons } from "../../src/chat/header/useSessionLessons.ts";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

function mount(sessionId, workspaceId, request) {
  const seen = { item: null };
  function Probe() { seen.item = useSessionLessons(sessionId, workspaceId, request); return null; }
  act(() => { TestRenderer.create(createElement(Probe)); });
  return seen;
}

test("the header entry asks once for the session's lessons and says what came of it", async () => {
  const calls = [];
  const seen = mount("ses-1", "ws-1", async (path, init) => { calls.push([path, init.method]); return { state: "proposed", proposal_ids: ["chp_1", "chp_2"] }; });
  assert.equal(seen.item.label, LESSONS_ACTION);
  await act(async () => { seen.item.onSelect(); });
  assert.deepEqual(calls, [["/api/v1/workspaces/ws-1/check-proposals/from-session/ses-1", "POST"]]);
  assert.equal(seen.item.label, "2 lessons proposed: see Lessons and checks");
  assert.equal(seen.item.disabled, true);
  assert.equal(lessonsWords({ state: "nothing_to_propose", proposal_ids: [] }), "No new lesson in this session");
  assert.equal(lessonsWords({ state: "already_known", proposal_ids: [], already_known: [{ id: "chp_1", state: "approved" }] }),
    "No new lesson: it is known already, see Lessons and checks");
});

test("a refusal shows in its own words and the entry stays usable; no Workspace, no entry", async () => {
  const seen = mount("ses-1", "ws-1", async () => { throw Object.assign(new Error("Proposing lessons from a session needs the right to approve them."), { status: 403 }); });
  await act(async () => { seen.item.onSelect(); });
  assert.equal(seen.item.label, "No lessons: Proposing lessons from a session needs the right to approve them.");
  assert.equal(seen.item.disabled, false);
  assert.equal(mount("ses-1", null, async () => ({})).item, null);
});
