// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/foundryReview.test.mjs
// The open review findings are one contribution for desktop and phone; both OpenFindings exports only mount its slot.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, load, render, text } from "./renderGuardHarness.mjs";
import { contribution } from "../../src/modules/review/findings.contribution.ts";

const context = (surface) => ({ workspaceId: "w1", capabilities: [], surface });
const show = (value, surface = "desktop") => render(contribution.View, { value, context: context(surface) });
const finding = (n, extra = {}) => ({ severity: "low", file: `src/deep/f${n}.ts`, line: n, summary: `Problem-${n}.`, fix: `Repair-${n}.`, ...extra });
const many = (count) => Array.from({ length: count }, (_, index) => finding(index + 1));
const byTestId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const showAll = (root) => root.findAll((node) => node.type === "button" && /^Show all/.test(text(node)));
const search = (root) => root.findAll((node) => node.type === "input");
const shown = (root, count) => Array.from({ length: count }, (_, index) => index + 1)
  .filter((n) => text(root).includes(`Problem-${n}.`));

test("the contribution declares its slot, both scopes and no extra capability", () => {
  assert.equal(contribution.id, "review.findings");
  assert.equal(contribution.version, 1);
  assert.equal(contribution.slot, "run.findings");
  assert.equal(contribution.scope, "both");
  assert.deepEqual([...contribution.requires], []);
});

test("without findings nothing is rendered on either surface", async () => {
  for (const surface of ["desktop", "phone"]) {
    for (const value of [undefined, null, [], "x", {}]) {
      const view = await show(value, surface);
      assert.equal(view.toJSON(), null);
      act(() => view.unmount());
    }
  }
});

test("each surface keeps its test id; only the phone explains where to decide", async () => {
  const desktop = await show(many(1));
  assert.equal(byTestId(desktop.root, "workflow-run-open-findings").length, 1);
  assert.equal(byTestId(desktop.root, "m-run-open-findings").length, 0);
  assert.doesNotMatch(text(desktop.root), /Decide them on the pull request/);
  const phone = await show(many(1), "phone");
  assert.equal(byTestId(phone.root, "m-run-open-findings").length, 1);
  assert.equal(byTestId(phone.root, "workflow-run-open-findings").length, 0);
  assert.match(text(phone.root), /The run went on with these\. Decide them on the pull request\./);
  for (const view of [desktop, phone]) {
    assert.match(text(view.root), /Open review findings \(1\)/);
    act(() => view.unmount());
  }
});

test("a row shows severity, place, problem and fix, high first, on both surfaces", async () => {
  for (const surface of ["desktop", "phone"]) {
    const view = await show([finding(1), finding(2, { severity: "high" }), { fix: "Only a fix." }], surface);
    const tones = view.root.findAll((node) => node.type === "span" && node.props["data-tone"]);
    assert.deepEqual(tones.map((node) => [text(node), node.props["data-tone"]]),
      [["High", "problem"], ["Low", "neutral"], ["Finding", "neutral"]]);
    const places = view.root.findAllByType("code");
    assert.deepEqual(places.map((node) => [text(node), node.props.title]),
      [["f2.ts:2", "src/deep/f2.ts"], ["f1.ts:1", "src/deep/f1.ts"]]);
    for (const part of ["Problem-1.", "Repair-1.", "Problem-2.", "Repair-2.", "Only a fix."]) {
      assert.ok(text(view.root).includes(part), part);
    }
    assert.equal(showAll(view.root).length, 0);
    act(() => view.unmount());
  }
});

test("five rows come first; Show all reveals the rest and a search over every row", async () => {
  for (const surface of ["desktop", "phone"]) {
    const view = await show(many(7), surface);
    assert.deepEqual(shown(view.root, 7), [1, 2, 3, 4, 5]);
    assert.equal(search(view.root).length, 0, "a search over five of seven rows would mislead");
    assert.equal(text(showAll(view.root)[0]), "Show all 7");
    await act(async () => showAll(view.root)[0].props.onClick());
    assert.deepEqual(shown(view.root, 7), [1, 2, 3, 4, 5, 6, 7]);
    assert.equal(showAll(view.root).length, 0);
    for (const query of ["Problem-7", "Repair-7", "src/deep/f7.ts", "f7.ts:7"]) {
      const target = { value: query };
      await act(async () => search(view.root)[0].props.onChange({ target, currentTarget: target }));
      assert.deepEqual(shown(view.root, 7), [7], query);
    }
    act(() => view.unmount());
  }
});

test("identical findings stay separate rows with unique keys", async () => {
  const errors = [];
  const original = console.error;
  console.error = (...args) => errors.push(args.join(" "));
  try {
    const view = await show([finding(1), finding(1)]);
    assert.equal(view.root.findAllByType("code").length, 2);
    act(() => view.unmount());
  } finally {
    console.error = original;
  }
  assert.deepEqual(errors.filter((line) => /key/i.test(line)), []);
});

test("both OpenFindings exports pass the value to the slot with their surface", async () => {
  const RunFindingsSlot = (props) => createElement("i", props);
  const value = many(1);
  for (const [file, surface] of [["chat/workflowRun/OpenFindings.tsx", "desktop"], ["mobile/OpenFindings.tsx", "phone"]]) {
    const { OpenFindings } = load(file, { RunFindingsSlot: { RunFindingsSlot } });
    const view = await render(OpenFindings, { value });
    const slot = view.root.findByType("i");
    assert.equal(slot.props.surface, surface);
    assert.equal(slot.props.value, value);
    assert.equal(slot.props.workspaceId, null, "undefined would make the slot resolve no view");
    act(() => view.unmount());
    const scoped = await render(OpenFindings, { value, workspaceId: "w1" });
    assert.equal(scoped.root.findByType("i").props.workspaceId, "w1");
    act(() => scoped.unmount());
  }
});
