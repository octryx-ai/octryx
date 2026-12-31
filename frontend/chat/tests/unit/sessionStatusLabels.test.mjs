// A session that ended must not read as Active; "unconfirmed" means nobody reported how it ended.
import assert from "node:assert/strict";
import * as formatters from "../../src/features/format/formatters.ts";
import { test } from "node:test";
import { getThreadLifecycleLabel } from "../../src/chat/sessionStatusLabels.ts";
import { runStatusText } from "../../src/features/header/runDetailsFacts.ts";

const label = (status, extra = {}) => getThreadLifecycleLabel({ status, ...extra });

test("ended gateway sessions name their outcome", () => {
  assert.equal(label("unconfirmed"), "Ended (outcome unconfirmed)");
  assert.equal(label("failed"), "Failed");
  assert.equal(label("cancelled"), "Cancelled");
  assert.equal(label(" Failed "), "Failed");
});

test("the run details show the outcome when no run status is known", () => {
  assert.equal(runStatusText(label("unconfirmed"), "Ready"), "Ended (outcome unconfirmed)");
  assert.equal(runStatusText(label("failed"), "Failed"), "Failed");
});

test("other states keep their label", () => {
  assert.equal(label("active"), "Active");
  assert.equal(label("completed"), "Completed");
  assert.equal(label("error"), "Error");
  assert.equal(label("cancelled", { stopReason: "user_cancelled" }), "Stopped");
  assert.equal(getThreadLifecycleLabel(null), "Ready");
});

test("the status labels have one owner", () => {
  assert.equal("getSessionStatusLabel" in formatters || "getThreadLifecycleLabel" in formatters, false);
});
