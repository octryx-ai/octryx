import { test } from "node:test";
import assert from "node:assert/strict";
import { offerCursor } from "../../src/chat/devices/offerCursor.ts";

test("a reconnect resumes only this session and tolerates replay interleaved with live offers", () => {
  const stream = offerCursor();
  const live = { cursor: "000000000012", eventId: "live" };
  assert.equal(stream.after(), "0");
  assert.equal(stream.accept(live), true);
  assert.equal(stream.accept({ cursor: "000000000011", eventId: "replayed" }), true);
  assert.equal(stream.accept(live), false);
  assert.equal(stream.after(), "0");
  stream.synced("000000000011");
  assert.equal(stream.after(), "000000000011");
  assert.equal(stream.accept({ eventType: "turn_finished" }), true);
  assert.equal(stream.accept({ cursor: "not-an-index", eventId: "invalid" }), false);
  assert.equal(stream.after(), "000000000011");
  assert.equal(offerCursor().accept(live), true);
});

test("a restored log can acknowledge a lower cursor without forgetting live events", () => {
  const stream = offerCursor();
  stream.synced("000000000050");
  const retained = { cursor: "000000000002", eventId: "retained" };
  assert.equal(stream.accept(retained), true);
  assert.equal(stream.after(), "000000000050");
  stream.synced("000000000002");
  assert.equal(stream.after(), "000000000002");
  assert.equal(stream.accept(retained), false);
  for (const invalid of [undefined, null, -1, "", "0x1", "1".repeat(13)]) stream.synced(invalid);
  assert.equal(stream.after(), "000000000002");
  stream.synced("000000000000");
  assert.equal(stream.after(), "0");
  assert.equal(stream.accept({ ...retained, eventId: "replacement" }), true);
});

test("a reconnect identifies the confirmed event even when the same index is reused", () => {
  const stream = offerCursor();
  stream.accept({ cursor: "000000000008", eventId: "original" });
  stream.accept({ cursor: "000000000011", eventId: "live" });
  stream.synced("000000000008");
  assert.equal(stream.afterEventId(), "original");
  stream.accept({ cursor: "000000000008", eventId: "restored" });
  assert.equal(stream.afterEventId(), "original");
  stream.synced("000000000008");
  assert.equal(stream.afterEventId(), "restored");
  stream.synced("000000000000");
  assert.equal(stream.afterEventId(), undefined);
});
