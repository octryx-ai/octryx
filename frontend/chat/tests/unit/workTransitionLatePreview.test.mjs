// A preview that answers after the form changed: it belongs to a move the author no longer asks for.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const STATES = ["intake", "development", "review"].map((key) => ({ key, label: key }));
const workflow = (id, isDefault) => ({ id, name: id, project_id: "ws-1", is_default: isDefault, is_active: true, states: STATES,
  mappings: {}, sync_policy: { sync_mode: "execute" } });
const ITEM = { id: "wi-1", project_id: "ws-1", source_type: "jira", source_key: "KEY-1", title: "Item", work_state: "intake", sync_state: "updated" };
const GLOBALS = { window: { location: { origin: "http://localhost" }, localStorage: { getItem: () => null }, addEventListener: noop, removeEventListener: noop } };

const answerTo = (request) => ({ preview: { valid: true, from_state: "intake", to_state: request.toState, conflict: { has_conflict: false },
  source_sync_preview: { will_mutate_source: true, target_status: request.toState, effects: [{ kind: "status", value: request.toState }] } } });

async function openForm() {
  const previews = [];
  const applied = [];
  const { WorkItemTransition } = load("chat/work/WorkItemTransition.tsx", { workTransitionApi: {
    previewWorkTransition: (request) => new Promise((resolve, reject) => {
      previews.push({ request, answer: () => resolve(answerTo(request)), refuse: () => reject(new Error("Late refusal")),
        invalid: () => resolve({ preview: { valid: false, error: "Late refusal" } }) });
    }),
    applyWorkTransition: async (request) => { applied.push(request); return { work_state: request.toState, preview: null }; },
  } }, GLOBALS);
  const view = await render(WorkItemTransition, { item: ITEM, workflows: [workflow("wf-1", true), workflow("wf-2", false)] });
  const field = (type, label) => view.root.find((node) => node.type === type && node.props["aria-label"] === label);
  const change = (node, value) => act(async () => { node.props.onChange({ target: { value } }); });
  const button = (label) => view.root.findAll((node) => node.type === "button" && text(node) === label)[0] ?? null;
  return {
    view, previews, applied, button,
    target: (value) => change(field("select", "Target state"), value),
    reason: (value) => change(field("input", "Transition reason"), value),
    workflow: (value) => change(view.root.findAllByType("select")[0], value),
    press: async (label) => { await act(async () => { button(label).props.onClick(); }); await flush(); },
    settle: async (action) => { await act(async () => { action(); }); await flush(); },
    shown: (id) => view.root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id),
  };
}

const CHANGES = {
  target: (form) => form.target("review"),
  workflow: (form) => form.workflow("wf-2"),
  reason: (form) => form.reason("Another reason"),
};
for (const [name, change] of Object.entries(CHANGES)) {
  for (const outcome of ["answer", "refuse", "invalid"]) {
    test(`a late preview (${outcome}) is dropped after a ${name} change`, async () => {
      const form = await openForm();
      await form.target("development");
      await form.press("Preview");
      assert.equal(form.previews.length, 1);
      await change(form);
      await form.settle(form.previews[0][outcome]);
      assert.equal(form.shown("transition-confirmation").length, 0, "nothing to confirm");
      assert.equal(form.shown("transition-refusal").length, 0, "no refusal of a move that is not on screen");
      assert.equal(form.button("Apply and write to Jira"), null);
      assert.equal(form.applied.length, 0);
      act(() => form.view.unmount());
    });
  }
}

test("the changed move can be previewed at once; the older answer neither replaces it nor ends its wait", async () => {
  const form = await openForm();
  await form.target("development");
  await form.press("Preview");
  await form.target("review");
  assert.equal(form.button("Preview").props.disabled, false, "the dropped preview does not block the next one");
  await form.press("Preview");
  await form.settle(form.previews[0].answer);
  assert.ok(form.button("Previewing…"), "still waiting for the newer answer");
  assert.equal(form.shown("transition-confirmation").length, 0);
  await form.settle(form.previews[1].answer);
  assert.equal(text(form.shown("transition-heading")[0]), "intake → review");
  await form.press("Apply and write to Jira");
  assert.deepEqual(form.applied.map((request) => request.toState), ["review"]);
  act(() => form.view.unmount());
});
