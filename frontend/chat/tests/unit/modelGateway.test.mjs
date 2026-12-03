import assert from "node:assert/strict";
import { test } from "node:test";

import { gatewayHealthLine } from "../../src/admin/components/providerTab/modelRoutes/gatewayHealthModel.ts";
import { gatewayNotice, readGatewayState } from "../../src/chat/modelGateway/modelGatewayState.ts";
import { jobState, reasonText } from "../../src/chat/devices/deviceJobsModel.ts";

const at = (value) => value;

test("the chat reads only a known gateway state", () => {
  assert.equal(readGatewayState({ state: "down" }), "down");
  assert.equal(readGatewayState({ state: "on fire" }), "unknown");
  assert.equal(readGatewayState(null), "unknown");
});

test("only a gateway that does not answer shows the composer notice", () => {
  assert.equal(gatewayNotice("up"), null);
  assert.equal(gatewayNotice("degraded"), null);
  assert.match(gatewayNotice("down").text, /workflow runs wait/);
});

test("a turn the gateway could not serve says so instead of a raw engine code", () => {
  assert.match(reasonText("model_gateway_unavailable"), /model gateway \(LiteLLM\) could not serve it/);
  assert.match(reasonText("model_gateway_needs_configuration"), /ask your administrator/);
  const ended = { status: "idle", statusReason: "model_gateway_unavailable", events: [] };
  assert.match(jobState(ended, { status: "error" }).label, /^Ended: the model gateway/);
});

test("Admin › Models names an outage with its fixed reason and since when", () => {
  const down = gatewayHealthLine({
    state: "down", down_since: "2026-11-28T10:00:00Z", last_success_at: null, last_probe_ok_at: null,
    last_failure: { state: "gateway_unreachable", reason: "probe_unreachable", http_status: null, at: null },
  }, at);
  assert.deepEqual([down.label, down.tone], ["Down", "problem"]);
  assert.match(down.text, /since 2026-11-28T10:00:00Z: probe_unreachable \(gateway_unreachable\)/);

  const degraded = gatewayHealthLine({
    state: "degraded", down_since: null, last_success_at: "2026-11-28T10:01:00Z", last_probe_ok_at: null,
    last_failure: { state: "gateway_rate_limited", reason: "upstream_status_429", http_status: 429,
      at: "2026-11-28T10:02:00Z" },
  }, at);
  assert.deepEqual([degraded.label, degraded.tone], ["Degraded", "attention"]);
  assert.match(degraded.text, /HTTP 429/);
  assert.equal(gatewayHealthLine({ state: "unknown", down_since: null, last_success_at: null,
    last_probe_ok_at: null, last_failure: null }, at).label, "Not checked");
});
