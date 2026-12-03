// The session pool on the phone: the web's entries and words, take over opens the chat as the person's, putting a
// Server chat into the pool asks once and shows the server's refusal in its own words.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";
import { readPool, refusalWords } from "../../src/chat/companion/companionPoolModel.ts";
import { homeTiles } from "../../src/mobile/mobileHomeTiles.ts";

const ENTRY = { id: "p-1", session_id: "s-pool", workspace_id: "w-1", title: "Checkout copy", state: "",
  needs: { engine: "claude_code", profile: "governed" }, summary: "Rewrite the checkout texts", can_run_now: true };
const refused = (status, detail) => Object.assign(new Error("not_holder"), { status, code: "not_holder", detail });

function phone(answers) {
  const calls = [];
  const api = async (path, init) => {
    calls.push([path, init?.method ?? "GET", init?.body ?? null]);
    const answer = answers[path];
    if (answer instanceof Error) throw answer;
    return answer ?? {};
  };
  return { calls, mobileSession: { api } };
}

test("the pool page lists the entries in the web's words and a take-over opens the chat as the person's", async () => {
  const { calls, mobileSession } = phone({ "/api/v1/session-handovers/pool": { entries: [ENTRY,
    { ...ENTRY, id: "p-2", title: "Seat work", can_run_now: false, needs: { engine: "codex", profile: "seat" } }] } });
  const { PoolPage } = load("mobile/PoolPage.tsx", { mobileSession, pullToRefresh: { useRefreshEvent: noop } });
  const opened = [];
  const view = await render(PoolPage, { onBack: noop, onOpenChat: (entry) => opened.push(entry) });
  const cards = view.root.findAllByProps({ "data-testid": "m-pool-entry" });
  assert.equal(cards.length, 2);
  assert.match(text(cards[0]), /Checkout copy.*Claude Code on the platform's models.*You can run it now/s);
  const takes = view.root.findAllByProps({ "data-testid": "m-pool-take" });
  assert.equal(takes[1].props.disabled, true, "a seat entry the person cannot run now is not offered");
  await act(async () => takes[0].props.onClick());
  await flush();
  assert.deepEqual(calls[1].slice(0, 2), ["/api/v1/session-handovers/p-1/accept", "POST"]);
  assert.deepEqual([opened[0].sessionId, opened[0].workspaceId], ["s-pool", "w-1"]);
  act(() => view.unmount());
});

test("a take-over someone else won shows the server's refusal and opens nothing", async () => {
  const { mobileSession } = phone({ "/api/v1/session-handovers/pool": { entries: [ENTRY] },
    "/api/v1/session-handovers/p-1/accept": refused(409, "Someone else took this session over first.") });
  const { PoolPage } = load("mobile/PoolPage.tsx", { mobileSession, pullToRefresh: { useRefreshEvent: noop } });
  const opened = [];
  const view = await render(PoolPage, { onBack: noop, onOpenChat: (entry) => opened.push(entry) });
  await act(async () => view.root.findByProps({ "data-testid": "m-pool-take" }).props.onClick());
  await flush();
  assert.equal(text(view.root.findByProps({ role: "alert" })), "Someone else took this session over first.");
  assert.equal(opened.length, 0);
  act(() => view.unmount());
});

test("putting a Server chat into the pool asks once, sends the web's call and shows a refusal in the server's words",
  async () => {
    const { calls, mobileSession } = phone({ "/api/v1/session-handovers": refused(403, "Only the session's holder hands it over.") });
    const { HandIntoPool } = load("mobile/HandIntoPool.tsx", { mobileSession });
    const view = await render(HandIntoPool, { sessionId: "s-1" });
    await act(async () => view.root.findByProps({ "data-testid": "m-hand-into-pool" }).props.onClick());
    assert.equal(calls.length, 0, "the first tap only asks");
    await act(async () => view.root.findByProps({ "data-testid": "m-hand-into-pool-confirm" }).props.onClick());
    await flush();
    assert.deepEqual(calls[0], ["/api/v1/session-handovers", "POST", JSON.stringify({ session_id: "s-1" })]);
    assert.equal(text(view.root.findByProps({ "data-testid": "m-hand-into-pool" })),
      "Not in the pool: Only the session's holder hands it over.");
    // After a refusal the next tap asks again and may retry.
    await act(async () => view.root.findByProps({ "data-testid": "m-hand-into-pool" }).props.onClick());
    await act(async () => view.root.findByProps({ "data-testid": "m-hand-into-pool-confirm" }).props.onClick());
    await flush();
    assert.equal(calls.length, 2);
    act(() => view.unmount());
  });

test("the pool reads its Workspace, a refusal prefers the server's words, and Home counts the waiting entries", () => {
  assert.equal(readPool({ entries: [ENTRY] })[0].workspaceId, "w-1");
  assert.equal(refusalWords({ message: "not_holder", detail: "Only the holder." }, "x"), "Only the holder.");
  assert.equal(refusalWords({ message: "Busy." }, "x"), "Busy.");
  // The web client's shape: the words in message, the raw {code, message} as detail.
  assert.equal(refusalWords(Object.assign(new Error("Only the holder."),
    { detail: { code: "not_holder", message: "Only the holder." } }), "x"), "Only the holder.");
  assert.equal(refusalWords(null, "fallback"), "fallback");
  const base = { runRows: null, workspace: "", openTasks: null, myTasks: null, devices: null, onlineMacs: 0,
    onOpenRuns: noop, onOpenWork: noop, onOpenDevices: noop, onOpenPool: noop };
  const [waiting] = homeTiles({ ...base, poolWaiting: 2 });
  assert.deepEqual([waiting.key, waiting.value, waiting.hint, waiting.tone], ["pool", 2, "waiting to be taken over", "attention"]);
  const [none] = homeTiles({ ...base, poolWaiting: 0 });
  assert.deepEqual([none.value, none.hint, none.tone], [0, "none waiting", undefined]);
});
