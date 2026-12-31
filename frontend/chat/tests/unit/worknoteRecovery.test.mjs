import assert from "node:assert/strict";
import test from "node:test";

import { worknoteRefusalText } from "../../src/chat/work/incident/incidentAnalysisModel.ts";

test("a work note refusal explains how to avoid sending twice", () => {
  assert.match(worknoteRefusalText({ status: 409, code: "external_action_uncertain" }), /check the incident/i);
  assert.match(worknoteRefusalText({ status: 409, code: "external_action_in_progress" }), /pending/i);
  assert.match(worknoteRefusalText({ status: 409, code: "emergency_stop" }), /emergency stop/i);
});
