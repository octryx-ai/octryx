import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { act, text } from "./settingsRenderHarness.mjs";
import { all, createAsync } from "./adminGuardRenderers.mjs";

async function setup(request) {
  const { SessionHandover } = loadStubbed("chat/header/SessionHandover.tsx", [], {}, {
    "/companionApi": { loadHandoverCandidates: async () => [{ id: "u2", name: "Alex" }] },
    "/adminPanelHelpers": { readJson: request },
  });
  const view = await createAsync(createElement(SessionHandover, {
    session: { id: "s", title: "Planning", projectId: "w" }, userId: "u", onClose() {},
  }));
  const set = (tag, value) => act(() => all(view, tag)[0].props.onChange({ target: { value } }));
  const review = () => act(async () => { await all(view, "form")[0].props.onSubmit({ preventDefault() {} }); });
  const submit = () => act(async () => { await all(view, "button").find((b) => text(b) === "Request handover").props.onClick(); });
  return { view, set, review, submit };
}

test("a named handover requires review, keeps refused inputs and confirms only the request", async () => {
  const sent = [];
  const { view, set, review, submit } = await setup(async (path, init) => {
    assert.equal(path, "/api/v1/session-handovers");
    sent.push(JSON.parse(init.body));
    if (sent.length === 1) throw new Error("Recipient unavailable");
  });
  await review();
  assert.equal(sent.length, 0);
  set("select", "u2");
  set("textarea", "  Please review  ");
  await review();
  assert.equal(sent.length, 0);
  await submit();
  assert.match(text(view.root), /Recipient unavailable/);
  assert.equal(all(view, "textarea")[0].props.value.trim(), "Please review");
  assert.equal(all(view, "select")[0].props.value, "u2");
  await review();
  await submit();
  assert.deepEqual(sent[1], { session_id: "s", to_user_id: "u2", reason: "Please review" });
  assert.match(text(view.root), /Waiting for acceptance/);
  act(() => view.unmount());
});

test("pool requests omit the recipient and carry the reason", async () => {
  let body;
  const { view, set, review, submit } = await setup(async (_, init) => { body = JSON.parse(init.body); });
  set("select", "pool");
  set("textarea", "Please continue");
  await review();
  await submit();
  assert.deepEqual(body, { session_id: "s", reason: "Please continue" });
  act(() => view.unmount());
});

test("a generation notice is only visible in its own conversation", () => {
  const { useScopedSendState } = loadStubbed("chat/scopedSendState.ts", []);
  let current;
  function Probe({ scope }) { current = useScopedSendState(scope); return null; }
  return (async () => {
    const first = createElement(Probe, { scope: "first" });
    const view = await createAsync(first);
    act(() => current.setGenerateTaskResult({ taskName: "First", taskUrl: "/tasks/first" }));
    act(() => view.update(createElement(Probe, { scope: "second" })));
    assert.equal(current.generateTaskResult, null);
    act(() => view.update(first));
    assert.equal(current.generateTaskResult.taskName, "First");
    act(() => view.unmount());
  })();
});
