// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeVerification.test.mjs
//
// The verification queue of confirmed corrections: nothing loads while it is folded, due cases come first, and a
// confirmation is only renewed by a person for the current passage they were shown. Every API call is a stub.
import { afterEach } from "node:test";
import { assert, test, createElement, act, byTestId, text, tick, all, createAsync, includesAll, plain, loadStubbed, button, PANELS, alerts, press, submit, type } from "./phase20sourcesSupport.mjs";
import { server } from "./settingsRenderHarness.mjs";
import { earliestValidUntil, isFutureDay, mayVerify, mergeVerifications } from "../../src/admin/components/workspaceKnowledge/verification/verificationModel.ts";

const i18n = loadStubbed("i18n/index.ts", []);
const views = [];
const FUTURE = "2999-01-01";

const entry = (id, patch = {}) => ({ id, quote: `Statement ${id}`, correction: `Correction ${id}`, evidence_key: `${id}-old`, current_key: `${id}-new`,
  reason: "changed", reviewer: null, valid_until: null, version: "v1", ...patch });
const passages = (patch = {}) => ({ previous: "Old passage", current: "New passage", current_key: "new", version: "v1", ...patch });
const deferred = () => {
  const result = {};
  result.promise = new Promise((resolve, reject) => { Object.assign(result, { resolve, reject }); });
  return result;
};

async function mount(patch = {}) {
  const real = loadStubbed(`${PANELS}/feedbackApi.ts`, []);
  const feedbackApi = { list: async () => ({ items: [] }), summary: async () => ({ total: 0, good: 0, bad: 0, by_workflow: [], by_aspect: [] }) };
  const verificationApi = { list: async () => ({ items: [entry("a")], next_cursor: null }), evidence: async () => passages(), ...patch };
  const { KnowledgeFeedbackPanel } = loadStubbed(`${PANELS}/KnowledgeFeedbackPanel.tsx`, [], {},
    { "/i18n/index": i18n, "./feedbackApi": { ...real, feedbackApi }, "./verificationApi": { verificationApi } });
  const view = await createAsync(createElement(KnowledgeFeedbackPanel, { workspaceId: "w1" }));
  views.push(view);
  return { view, KnowledgeFeedbackPanel };
}

const fold = async (view, open) => {
  await act(async () => { byTestId(view, "verification-queue")[0].props.onToggle({ currentTarget: { open } }); });
  await tick();
};
const review = async (view, id) => {
  await act(async () => { all(view, "button").find((node) => node.props["aria-label"] === `Review: Statement ${id}`).props.onClick(); });
  await tick();
};
const panel = (view) => byTestId(view, "verification-review")[0];
const renewForm = (view) => byTestId(view, "verification-renew")[0];
const field = (form, kind) => form.find((node) => node.type === "input" && node.props.type === kind);
const tickBox = (form) => act(() => { field(form, "checkbox").props.onChange({ target: { checked: true } }); });

afterEach(() => {
  act(() => { views.splice(0).forEach((view) => view.unmount()); });
  act(() => { i18n.setLocale("en"); });
});

test("due cases come first in server order; a case seen again is updated, not repeated", () => {
  const known = mergeVerifications([], [entry("r", { reason: "retired" }), entry("c", { reason: "current" }), entry("e", { reason: "expired" }), entry("a")]);
  assert.deepEqual(known.map((item) => item.id), ["e", "a", "c", "r"]);
  const next = mergeVerifications(known, [entry("e", { reason: "current", version: "v2" }), entry("b")]);
  assert.deepEqual(next.map((item) => `${item.id}:${item.version}`), ["a:v1", "b:v1", "e:v2", "c:v1", "r:v1"]);
});

test("a validity date is a real day in the future", () => {
  const now = new Date(2026, 1, 27, 12);
  assert.equal(earliestValidUntil(now), "2026-02-28");
  assert.equal(isFutureDay("2026-02-28", now), true);
  for (const value of ["", "2026-02-27", "2026-02-30", "28.02.2027", "2027-2-1"]) assert.equal(isFutureDay(value, now), false, value);
});

test("only a current passage of the same version can be confirmed", () => {
  assert.equal(mayVerify(entry("a"), passages()), true);
  for (const [item, evidence] of [
    [entry("a"), null], [entry("a", { current_key: null }), passages()], [entry("a", { reason: "retired" }), passages()],
    [entry("a"), passages({ current_key: null })], [entry("a"), passages({ current: null })], [entry("a"), passages({ version: "v2" })],
  ]) assert.equal(mayVerify(item, evidence), false);
});

test("requests go to the workspace's verifications with encoded ids and cursor", async () => {
  const srv = server(() => ({ status: 200, body: {} }));
  const { verificationApi } = loadStubbed(`${PANELS}/verification/verificationApi.ts`, [], { fetch: srv.fetch, FormData });
  await verificationApi.list("w 1", null);
  await verificationApi.list("w1", "a&b");
  await verificationApi.evidence("w1", "x/y");
  await verificationApi.review("w1", "x", { version: "v1", action: "claim" });
  await verificationApi.check("w1", "x", "Answer");
  const base = "/api/v1/workspaces/w1/knowledge/verifications";
  assert.deepEqual(plain(srv.calls), [
    { url: "/api/v1/workspaces/w%201/knowledge/verifications", method: "GET", body: null },
    { url: `${base}?cursor=a%26b`, method: "GET", body: null },
    { url: `${base}/x%2Fy/evidence`, method: "GET", body: null },
    { url: `${base}/x/review`, method: "POST", body: { version: "v1", action: "claim" } },
    { url: `${base}/x/check`, method: "POST", body: { answer: "Answer" } },
  ]);
});

test("a folded queue requests nothing; opened it pages, and evidence waits for the review", async () => {
  const asked = [];
  let evidence = 0;
  const { view, KnowledgeFeedbackPanel } = await mount({
    list: async (workspaceId, cursor) => {
      asked.push([workspaceId, cursor]);
      return cursor ? { items: [entry("b", { reason: "expired" })], next_cursor: null } : { items: [entry("c", { reason: "current" })], next_cursor: "next" };
    },
    evidence: async () => { evidence += 1; return passages(); },
  });
  assert.deepEqual(asked, []);
  await fold(view, true);
  await press(view, "Load more");
  assert.deepEqual(asked, [["w1", null], ["w1", "next"]]);
  const page = text(view.root);
  assert.ok(page.indexOf("Correction b") < page.indexOf("Correction c"), "due first");
  assert.equal(button(view, "Load more"), undefined);
  assert.equal(evidence, 0);
  await fold(view, false);
  await act(async () => { view.update(createElement(KnowledgeFeedbackPanel, { workspaceId: "w2" })); });
  await tick();
  assert.equal(asked.length, 2, "another workspace starts folded");
});

test("renewing needs the shown current passage, the person's confirmation and a future date", async () => {
  const sent = [];
  const { view } = await mount({ review: async (_, id, body) => {
    sent.push([id, plain(body)]);
    return entry("a", { reason: "current", version: "v2", valid_until: body.valid_until });
  }, evidence: async () => passages({ version: sent.length ? "v2" : "v1" }) });
  await fold(view, true);
  await review(view, "a");
  includesAll(text(byTestId(view, "verification-compare")[0]), ["Old passage", "New passage"]);
  assert.equal(byTestId(view, "verification-check").length, 0, "only a current case is checked");
  assert.equal(field(renewForm(view), "checkbox").props.checked, false);
  type(field(renewForm(view), "date"), FUTURE);
  assert.equal(button(view, "Renew").props.disabled, true);
  await submit(renewForm(view));
  assert.deepEqual(sent, [], "not without the confirmation");
  tickBox(renewForm(view));
  type(field(renewForm(view), "date"), "2020-01-01");
  assert.equal(button(view, "Renew").props.disabled, true);
  type(field(renewForm(view), "date"), FUTURE);
  assert.equal(button(view, "Renew").props.disabled, false);
  await submit(renewForm(view));
  assert.deepEqual(sent, [["a", { version: "v1", action: "verify", valid_until: FUTURE }]]);
  includesAll(text(panel(view)), ["Confirmation renewed.", "Current"]);
  assert.equal(field(renewForm(view), "checkbox").props.checked, false, "a new version needs a new confirmation");
  assert.equal(byTestId(view, "verification-check").length, 1);
});

test("without a current passage a case can be claimed and, once confirmed, retired, but not renewed", async () => {
  const sent = [];
  let state = entry("a", { current_key: null });
  const { view } = await mount({ list: async () => ({ items: [state], next_cursor: null }),
    evidence: async () => passages({ current: null, current_key: null, version: state.version }),
    review: async (_, id, body) => {
      sent.push(plain(body));
      state = { ...state, version: `v${sent.length + 1}`, ...(body.action === "claim" ? { reviewer: "Reviewer" } : { reason: "retired" }) };
      return state;
    } });
  await fold(view, true);
  await review(view, "a");
  assert.equal(byTestId(view, "verification-blocked").length, 1);
  assert.equal(renewForm(view), undefined);
  await press(view, "Claim for myself");
  includesAll(text(panel(view)), ["You are now the reviewer.", "Reviewer"]);
  await press(view, "Retire");
  assert.equal(sent.length, 1, "retiring asks first");
  await press(view, "Retire correction");
  assert.deepEqual(sent, [{ version: "v1", action: "claim" }, { version: "v2", action: "retire" }]);
  assert.equal(button(view, "Retire"), undefined);
  includesAll(text(panel(view)), ["Correction retired."]);
});

test("passages that arrive late are never shown for another case", async () => {
  const answers = { a: deferred(), b: deferred() };
  const { view } = await mount({ list: async () => ({ items: [entry("a"), entry("b")], next_cursor: null }), evidence: (_, id) => answers[id].promise });
  await fold(view, true);
  await review(view, "a");
  act(() => { byTestId(view, "verification-review-close")[0].props.onClick(); });
  await review(view, "b");
  await act(async () => { answers.b.resolve(passages({ current: "Passage b" })); });
  await act(async () => { answers.a.resolve(passages({ current: "Passage a" })); });
  await tick();
  includesAll(text(panel(view)), ["Correction b", "Passage b"]);
  assert.doesNotMatch(text(panel(view)), /Passage a/);
});

test("a list that arrives after a newer one, or after folding, is dropped", async () => {
  const lists = [];
  const { view } = await mount({ list: () => { lists.push(deferred()); return lists.at(-1).promise; } });
  await fold(view, true);
  await fold(view, false);
  await fold(view, true);
  await act(async () => { lists[1].resolve({ items: [entry("new")], next_cursor: null }); });
  await act(async () => { lists[0].resolve({ items: [entry("old")], next_cursor: null }); });
  await tick();
  assert.match(text(view.root), /Correction new/);
  assert.doesNotMatch(text(view.root), /Correction old/);
});

test("a case that has moved on is locked until the list is refreshed", async () => {
  let lists = 0;
  let version = "v2";
  const { view } = await mount({ list: async () => { lists += 1; return { items: [entry("a")], next_cursor: null }; },
    evidence: async () => passages({ version }), review: async () => { throw Object.assign(new Error("Changed meanwhile."), { status: 409 }); } });
  await fold(view, true);
  await review(view, "a");
  assert.equal(byTestId(view, "verification-outdated").length, 1);
  assert.equal(renewForm(view), undefined);
  assert.deepEqual([button(view, "Retire").props.disabled, button(view, "Claim for myself").props.disabled], [true, true]);
  await press(view, "Close and refresh list");
  assert.deepEqual([lists, panel(view)], [2, undefined]);
  version = "v1";
  await review(view, "a");
  await press(view, "Claim for myself");
  assert.deepEqual(alerts(view), ["Changed meanwhile."]);
  assert.equal(byTestId(view, "verification-outdated").length, 1);
});

test("the regression check repeats, and an edited answer drops the pending result", async () => {
  const checks = [];
  const { view } = await mount({ list: async () => ({ items: [entry("a", { reason: "current" })], next_cursor: null }),
    check: (_, id, answer) => { checks.push({ id, answer, ...deferred() }); return checks.at(-1).promise; } });
  await fold(view, true);
  await review(view, "a");
  const form = () => byTestId(view, "verification-check")[0];
  const answer = () => form().find((node) => node.type === "textarea");
  assert.equal(button(view, "Check answer").props.disabled, true);
  type(answer(), "First");
  await submit(form());
  type(answer(), "Second");
  await act(async () => { checks[0].resolve({ state: "matched" }); });
  assert.doesNotMatch(text(form()), /matches the correction/);
  for (const [index, state, shown] of [[1, "matched", /matches the correction/], [2, "inconclusive", /Inconclusive/]]) {
    await submit(form());
    await act(async () => { checks[index].resolve({ state }); });
    assert.match(text(form()), shown);
  }
  assert.deepEqual(checks.map((item) => [item.id, item.answer]), [["a", "First"], ["a", "Second"], ["a", "Second"]]);
});

const refusal = (status, message) => Object.assign(new Error(message), { status });
const closeReview = (view) => act(() => { byTestId(view, "verification-review-close")[0].props.onClick(); });
const refreshList = async (view) => {
  await act(async () => { byTestId(view, "verification-refresh")[0].props.onClick(); });
  await tick();
};

test("a review refused for lost access closes the case and hides everything read before", async () => {
  for (const status of [401, 403, 404]) {
    let lists = 0;
    const { view } = await mount({ list: async () => {
      lists += 1;
      if (lists > 1) throw refusal(status, "No access.");
      return { items: [entry("a"), entry("b")], next_cursor: "next" };
    }, review: async () => { throw refusal(status, "No access."); } });
    await fold(view, true);
    await review(view, "a");
    await press(view, "Claim for myself");
    assert.equal(panel(view), undefined, String(status));
    assert.doesNotMatch(text(view.root), /Statement [ab]|Correction [ab]|New passage/);
    assert.equal(button(view, "Load more"), undefined);
    assert.deepEqual(alerts(view), ["The correction was not claimed. No access.", "No access."]);
    assert.equal(lists, 2);
  }
});

test("a case that is gone leaves the list; the others stay after it was read again", async () => {
  let listed = [entry("a"), entry("b")];
  const { view } = await mount({ list: async () => ({ items: listed, next_cursor: null }),
    review: async () => { listed = [entry("b")]; throw refusal(404, "Not found."); } });
  await fold(view, true);
  await review(view, "a");
  await press(view, "Claim for myself");
  assert.equal(panel(view), undefined);
  assert.match(text(view.root), /Correction b/);
  assert.doesNotMatch(text(view.root), /Correction a/);
  assert.deepEqual(alerts(view), ["The correction was not claimed. Not found."]);
});

test("a regression check refused for lost access closes the case too", async () => {
  const { view } = await mount({ list: async () => ({ items: [entry("a", { reason: "current" })], next_cursor: null }),
    check: async () => { throw refusal(403, "No access."); } });
  await fold(view, true);
  await review(view, "a");
  const form = byTestId(view, "verification-check")[0];
  type(form.find((node) => node.type === "textarea"), "Answer");
  await submit(byTestId(view, "verification-check")[0]);
  assert.equal(panel(view), undefined);
  assert.deepEqual(alerts(view), ["The answer was not checked. No access."]);
});

test("a refused list refresh hides the old rows; another failure keeps them beside the error", async () => {
  for (const [status, kept] of [[403, false], [500, true]]) {
    let lists = 0;
    const { view } = await mount({ list: async () => {
      lists += 1;
      if (lists > 1) throw refusal(status, "Refused.");
      return { items: [entry("a")], next_cursor: null };
    } });
    await fold(view, true);
    await refreshList(view);
    assert.deepEqual(alerts(view), ["Refused."]);
    assert.equal(/Correction a/.test(text(view.root)), kept, String(status));
  }
});

test("a review that fails after its panel was closed is reported in the queue until the next review", async () => {
  const answer = deferred();
  const { view } = await mount({ review: () => answer.promise });
  await fold(view, true);
  await review(view, "a");
  await press(view, "Retire");
  await press(view, "Retire correction");
  closeReview(view);
  assert.deepEqual(alerts(view), []);
  await act(async () => { answer.reject(refusal(500, "Server error.")); });
  await tick();
  assert.deepEqual(alerts(view), ["Statement a: The correction was not retired. Server error."]);
  assert.match(text(view.root), /Correction a/);
  await review(view, "a");
  assert.deepEqual(alerts(view), []);
});

test("a refusal that arrives after the queue was folded requests nothing", async () => {
  const answer = deferred();
  let lists = 0;
  const { view } = await mount({ list: async () => { lists += 1; return { items: [entry("a")], next_cursor: null }; }, review: () => answer.promise });
  await fold(view, true);
  await review(view, "a");
  await press(view, "Claim for myself");
  await fold(view, false);
  await act(async () => { answer.reject(refusal(403, "No access.")); });
  await tick();
  assert.equal(lists, 1);
});

test("the open queue and review follow the language; statements stay", async () => {
  const { view } = await mount();
  await fold(view, true);
  await review(view, "a");
  act(() => { i18n.setLocale("de"); });
  includesAll(text(view.root), ["Bestätigte Korrekturen prüfen", "Quelle geändert", "Statement a", "Aktuelle Stelle an derselben Position", "Bestätigung erneuern", "Selbst übernehmen"]);
  assert.doesNotMatch(text(view.root), /Source changed|Claim for myself/);
});
