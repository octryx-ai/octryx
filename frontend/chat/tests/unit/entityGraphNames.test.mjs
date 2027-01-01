// Same-name configured settings are told apart by a short file and line hint, never by their value.
import assert from "node:assert/strict";
import { test } from "node:test";
import { entityTitle, sourceHints } from "../../src/admin/components/entityGraph/entityGraphNames.ts";
import { hintedLabel, labelBox, placeLabels } from "../../src/admin/components/entityGraph/entityGraphLabels.ts";
import { rankEntities } from "../../src/admin/components/entityGraph/entityGraphReading.ts";
import { entityFlowNodes, entityLabels } from "../../src/admin/components/entityGraph/kgCanvasModel.ts";

const setting = (id, description, extra = {}) => ({
  id, node_type: "ConfiguredSetting", display_name: "[server] timeout", description, degree: 1,
  trust_level: "deterministic", layer: "configuration", ...extra,
});
const hints = (...descriptions) => {
  const found = sourceHints(descriptions.map((description, index) => setting(`s${index}`, description)));
  return descriptions.map((_, index) => found.get(`s${index}`) ?? "");
};

test("repeated names get the file and line; the value never shows", () => {
  assert.deepEqual(hints("conf/app.properties line 12: hunter2", "conf/web.properties line 7: hunter3"),
    ["app.properties:12", "web.properties:7"]);
  assert.deepEqual(hints("app.ini line 3: a", "app.ini line 9: other.ini line 4: b"), ["app.ini:3", "app.ini:9"]);
});

test("folders are added only as far as the locations need them", () => {
  assert.deepEqual(hints("prod/app.ini line 3: a", "test/app.ini line 3: a"), ["prod/app.ini:3", "test/app.ini:3"]);
  assert.deepEqual(hints("a/x/y/app.ini line 3: a", "b/x/y/app.ini line 3: a"), ["a/…/app.ini:3", "b/…/app.ini:3"]);
  const [long] = hints(`${"d".repeat(90)}/${"f".repeat(90)}.ini line 3: a`, "app.ini line 3: a");
  assert.ok(long.length <= 32 && long.endsWith(".ini:3"), long);
});

test("a single name, one shared location and other entity types stay as they are", () => {
  assert.deepEqual(hints("app.ini line 3: a"), [""]);
  assert.deepEqual(hints("app.ini line 3: a", "app.ini line 3: b"), ["", ""]);
  assert.equal(sourceHints([setting("a", "a.ini line 1: x"), setting("b", "b.ini line 1: x", { display_name: "other" })]).size, 0);
  assert.equal(sourceHints([setting("a", "a.ini line 1: x", { node_type: "Parameter" }),
    setting("b", "b.ini line 1: x", { node_type: "Parameter" })]).size, 0);
  assert.equal(sourceHints([setting("a", "a.ini line 1: x", { layer: "extracted" }),
    setting("b", "b.ini line 1: x", { layer: "extracted" })]).size, 0);
});

test("missing or malformed locations give no hint and leak nothing", () => {
  const malformed = [undefined, null, 7, "", "secret", "None line None: secret line 5: x", "app.ini line None: secret",
    "app.ini line 0: x", "app.ini line -1: x", "app.ini line 3", "app.ini line 12345678: x", "set the secret on line 5: x",
    "../app.ini line 5: x", "a//app.ini line 5: x", "conf/ line 5: x", "a\u202Eb.ini line 5: x", "a\nb.ini line 5: x",
    "https://host/app.ini line 5: x", `${"a/".repeat(600)}app.ini line 5: x`];
  for (const description of malformed) {
    assert.deepEqual(hints(description, "one.ini line 1: x", "two.ini line 2: x"), ["", "one.ini:1", "two.ini:2"], String(description));
    assert.deepEqual(hints(description, "one.ini line 1: x"), ["", ""], String(description));
  }
});

test("ranking keeps ids, names, counts and order; only the hint is added", () => {
  const nodes = [setting("b", "b.ini line 2: x"), setting("a", "a.ini line 1: x"), setting("c", "c.ini line 1: x", { display_name: "solo" })];
  const before = JSON.stringify(nodes);
  const ranked = rankEntities(nodes, [], new Set());
  assert.deepEqual(ranked.map((entity) => [entity.id, entity.name, entity.hint ?? ""]),
    [["a", "[server] timeout", "a.ini:1"], ["b", "[server] timeout", "b.ini:2"], ["c", "solo", ""]]);
  assert.equal(JSON.stringify(nodes), before);
});

test("a canvas label shortens the name, never the hint", () => {
  assert.equal(hintedLabel("timeout", "app.ini:3", 24), "timeout · app.ini:3");
  const text = hintedLabel("[server] a very long setting name", "app.ini:3", 24);
  assert.ok(text.length <= 24 && text.endsWith("… · app.ini:3"), text);
  const node = (id, x, hint) => ({ id, x, y: 0, radius: 10, display_name: "[server] a very long setting name", hint });
  const nodes = [node("a", 0, "app.ini:3"), node("b", 400, "app.ini:9")];
  const placed = placeLabels(nodes, ["a", "b"], 12);
  assert.match(placed.get("a").text, /app\.ini:3$/);
  assert.match(placed.get("b").text, /app\.ini:9$/);
  assert.ok(labelBox(nodes[0], placed.get("a").text, 12).right < labelBox(nodes[1], placed.get("b").text, 12).left);
});

test("canvas nodes carry the hint in label, tooltip name and accessible name", () => {
  const nodes = [setting("a", "a.ini line 1: hunter2"), setting("b", "b.ini line 2: hunter3")];
  const positions = new Map([["a", { x: 0, y: 0, r: 10 }], ["b", { x: 500, y: 0, r: 10 }]]);
  const common = { nodes, positions, selectedId: "", focus: new Set(), matches: new Set(), hints: sourceHints(nodes) };
  const labels = entityLabels({ ...common, labelPool: undefined, hoverId: "", zoomStep: 1, size: { w: 0, h: 0 },
    view: { x: 0, y: 0, zoom: 1 }, shownClusters: { spots: [], boxes: [] } });
  const flow = entityFlowNodes({ ...common, slots: new Map(), fresh: undefined, labels });
  assert.deepEqual(flow.map((node) => node.id), ["a", "b"]);
  assert.equal(flow[0].data.name, entityTitle("[server] timeout", "a.ini:1"));
  assert.equal(flow[1].ariaLabel, "[server] timeout · b.ini:2, ConfiguredSetting, 1 relationship");
  assert.notEqual(flow[0].data.label, flow[1].data.label);
  assert.doesNotMatch(JSON.stringify(flow), /hunter/);
});
