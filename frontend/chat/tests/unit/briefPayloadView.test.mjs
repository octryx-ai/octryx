// The brief's approval card shows exactly what the post will carry: the brief and its who-does-what section.
import assert from "node:assert/strict";
import { test } from "node:test";

import { payloadView } from "../../src/features/workflowRun/workflowRunPayloadView.ts";

const waiting = (output) => ({ kind: "awaiting_confirmation", payload: { shows: "composed_brief", output } });

test("the approver sees the brief and the section that is posted with it", () => {
  assert.equal(payloadView(waiting({ brief: "Today: OPS-1." })).markdown, "Today: OPS-1.");
  assert.equal(payloadView(waiting({ brief: "Today: OPS-1.", posted_section: "**Who does what**\n- Ann: 1" })).markdown,
    "Today: OPS-1.\n\n**Who does what**\n- Ann: 1");
  assert.equal(payloadView(waiting({})).markdown, null);
});
