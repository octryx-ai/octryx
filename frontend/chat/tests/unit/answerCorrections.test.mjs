// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/answerCorrections.test.mjs
//
// Corrections of a knowledge-backed answer: exact passages, readable evidence before saving, a private draft, an
// explicit confirmation, the check of another answer, and a stop when the answer changes or access is revoked.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { after, test } from "node:test";
import { createElement } from "react";
import { answerPassages, citesKnowledge, readablePassage } from "../../src/chat/corrections/answerPassages.ts";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const reactDom = createRequire(import.meta.url)("react-dom");
const portal = reactDom.createPortal;
reactDom.createPortal = (node) => node;
after(() => { reactDom.createPortal = portal; });

const LINK = "/api/v1/workspaces/w/knowledge/sources/s";
const CONTENT = `The limit is ten [1](${LINK}). It applies daily.`;
const QUOTE = "It applies daily.";
const BASE = "/chat/api/sessions/s%2F1/messages/m1/corrections";
const DRAFT = { id: "c1", quote: QUOTE, correction: "It applies weekly.", evidence_key: "k 1", state: "draft", answer_hash: "h1" };
const LIST = { items: [], answer_hash: "h1", evidence_keys: ["k 1", "k2"] };
const refusal = (status, message = "refused") => Object.assign(new Error(message), { status });

async function open(routes, { locale = "en", ...overrides } = {}) {
  const calls = [];
  const readJson = async (url, init) => {
    const path = url.replace(BASE, "");
    calls.push({ url, path, method: init?.method ?? "GET", body: init?.body ? JSON.parse(init.body) : null });
    const route = routes[`${init?.method ?? "GET"} ${path}`];
    const value = typeof route === "function" ? await route() : route;
    if (value === undefined) throw refusal(500);
    if (value instanceof Error) throw value;
    return structuredClone(value);
  };
  const { AnswerCorrectionButton } = load("chat/corrections/AnswerCorrectionButton.tsx", {
    chatApiClient: { chatApiPath: (path) => `/chat/api${path}`, readJson },
    index: {
      useLocale: () => locale, text: (value, english, german) => (value === "de" ? german : english),
      formatLocaleDate: (_locale, value) => value.slice(0, 10), localTimeZone: () => "UTC",
    },
  }, { document: { body: {}, activeElement: null, addEventListener: noop, removeEventListener: noop } });
  const props = { sessionId: "s/1", messageId: "m1", content: CONTENT, disabled: false, ...overrides };
  const view = await render(AnswerCorrectionButton, props);
  const { root } = view;
  const button = (label) => root.findAllByType("button").find((node) => text(node) === label);
  const press = async (label) => {
    await act(async () => { button(label).props.onClick(); });
    await flush();
  };
  const submit = async () => {
    await act(async () => { root.findByType("form").props.onSubmit({ preventDefault: noop }); });
    await flush();
  };
  const choose = async (value) => {
    await act(async () => { root.findAllByType("input").find((node) => node.props.value === value).props.onChange(); });
    await flush();
  };
  const type = (value) => act(async () => { root.findByType("textarea").props.onChange({ target: { value } }); });
  const update = async (next) => {
    await act(async () => { view.update(createElement(AnswerCorrectionButton, { ...props, ...next })); });
    await flush();
  };
  const alerts = () => root.findAll((node) => node.type !== undefined && typeof node.type === "string" && node.props.role === "alert").map(text);
  const shows = (testId) => root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === testId);
  return { calls, view, root, button, press, submit, choose, type, update, alerts, shows };
}

// The panel is a lazy chunk; its import settles over a few turns of the event loop.
async function settle() {
  for (let i = 0; i < 3; i += 1) {
    await act(async () => { await new Promise((resolve) => setImmediate(resolve)); });
  }
}

async function showPanel(page) {
  await act(async () => { page.root.findByType("button").props.onClick(); });
  await settle();
}

async function closePanel(page) {
  await act(async () => { page.shows("answer-correction-panel-close")[0].props.onClick(); });
  await settle();
}

async function openPanel(routes, options) {
  const page = await open(routes, options);
  await showPanel(page);
  return page;
}

async function fill(page) {
  await page.choose(QUOTE);
  await page.choose("k 1");
  await page.type("  It applies weekly. ");
}

test("passages are exact parts of the stored answer; markers, fences and bare links are not offered", () => {
  const content = `# Limits\n\n- The **limit** is ten, e.g. per user. It applies daily.\n1. See [the guide. Part 2](${LINK}) first.\n\`\`\`text\n---\n[1](${LINK})`;
  const passages = answerPassages(content);
  assert.deepEqual(passages, [
    "Limits", "The **limit** is ten, e.g. per user.", "It applies daily.", `See [the guide. Part 2](${LINK}) first.`,
  ]);
  assert.ok(passages.every((passage) => content.includes(passage)));
  assert.equal(readablePassage(passages[1]), "The limit is ten, e.g. per user.");
  assert.equal(readablePassage(passages[3]), "See the guide. Part 2 first.");
  assert.deepEqual(answerPassages("Same line.\nSame line."), ["Same line."]);
});

test("only an answer that links to workspace knowledge in a stored chat offers a correction, on demand", async () => {
  assert.equal(citesKnowledge(CONTENT), true);
  assert.equal(citesKnowledge("See https://example.com/knowledge/"), false);
  for (const overrides of [{ sessionId: null }, { content: "No source." }]) {
    const page = await open({}, overrides);
    assert.equal(page.view.toJSON(), null);
    act(() => page.view.unmount());
  }
  const page = await open({ "GET ": LIST });
  assert.equal(page.calls.length, 0, "nothing is requested before the panel is opened");
  act(() => page.view.unmount());
});

test("passage, evidence and correction make a private draft; confirming and checking are separate steps", async () => {
  const page = await openPanel({
    "GET ": LIST, "GET /evidence?key=k%201": { text: "Applies per week." }, "POST ": DRAFT,
    "POST /c1/confirm": { ...DRAFT, state: "confirmed" }, "POST /c1/check": { state: "contradicted" },
  });
  assert.equal(page.calls[0].url, BASE);
  assert.equal(page.button("Save private draft").props.disabled, true);
  await fill(page);
  assert.equal(text(page.shows("correction-evidence")[0]), "Applies per week.");
  assert.equal(page.button("Save private draft").props.disabled, false);
  await page.submit();
  const posts = () => page.calls.filter((call) => call.method === "POST").map(({ path, body }) => [path, body]);
  assert.deepEqual(posts(), [["", { quote: QUOTE, correction: "It applies weekly.", evidence_key: "k 1", answer_hash: "h1" }]]);
  await page.press("Confirm for Workspace");
  assert.deepEqual(posts()[1], ["/c1/confirm", {}]);
  assert.equal(page.button("Confirm for Workspace"), undefined);
  await page.type("It applies daily.");
  await page.submit();
  assert.deepEqual(posts()[2], ["/c1/check", { answer: "It applies daily." }]);
  assert.equal(text(page.shows("correction-check")[0]), "Contradicts the correction");
  await page.type("Another answer");
  assert.equal(page.shows("correction-check").length, 0, "a result never stands beside another answer");
  act(() => page.view.unmount());
});

test("a bare evidence key counts as a citation, but not inside a code block or a longer word", () => {
  const key = `${"a1".repeat(16)}:3`;
  for (const content of [key, `The limit is ten [${key}].`, `\`\`\`\ncode\n\`\`\`\nSee ${key}`]) {
    assert.equal(citesKnowledge(content), true, content);
  }
  for (const content of [`\`\`\`\n${key}\n\`\`\``, `~~~\n${key}`, `f${key}`, `${key}x`, `${"a1".repeat(16)}:0`, "a1:3"]) {
    assert.equal(citesKnowledge(content), false, content);
  }
});

test("the chosen category is saved with the draft and shown on it; without a choice none is sent", async () => {
  const page = await openPanel({
    "GET ": LIST, "GET /evidence?key=k%201": { text: "Snippet" }, "POST ": { ...DRAFT, category: "value" },
  });
  const chosen = () => page.root.findAllByType("input").filter((node) => node.props.checked).map((node) => node.props.value);
  assert.deepEqual(chosen(), ["other"]);
  await fill(page);
  await page.choose("value");
  await page.submit();
  const saves = () => page.calls.filter((call) => call.method === "POST").map(({ body }) => body.category);
  assert.deepEqual(saves(), ["value"]);
  assert.match(text(page.root), /Wrong value/);
  await page.press("Back");
  assert.deepEqual(chosen(), ["other"], "a saved draft leaves no category behind");
  await fill(page);
  await page.submit();
  assert.deepEqual(saves(), ["value", undefined]);
  act(() => page.view.unmount());
});

test("the preview shows the source's date and scope only when the source states them", async () => {
  const scope = { source_changed_at: "2026-03-04T12:00:00+00:00", products: ["alpha", "beta"], version: "2.1" };
  for (const [stated, expected] of [
    [scope, ["Source changed 2026-03-04 · Applies to alpha, beta · Version 2.1"]],
    [{ source_changed_at: null, products: [], version: "2.1" }, ["Version 2.1"]],
    [{ source_changed_at: null, products: [], version: null }, []],
    [{}, []],
  ]) {
    const page = await openPanel({ "GET ": LIST, "GET /evidence?key=k%201": { text: "Snippet", ...stated } });
    await page.choose("k 1");
    assert.deepEqual(page.shows("correction-evidence-source").map(text), expected);
    act(() => page.view.unmount());
  }
});

test("evidence that cannot be read blocks saving and can be tried again", async () => {
  let evidence = refusal(403);
  const page = await openPanel({ "GET ": LIST, "GET /evidence?key=k%201": () => evidence });
  await fill(page);
  assert.match(page.alerts()[0], /no longer available/);
  assert.equal(page.button("Save private draft").props.disabled, true);
  await page.submit();
  assert.equal(page.calls.some((call) => call.method === "POST"), false);
  evidence = { text: "Readable again." };
  await page.press("Try again");
  assert.equal(page.button("Save private draft").props.disabled, false);
  act(() => page.view.unmount());
});

test("a conflict or a revocation hides the evidence until a reload; the typed correction stays", async () => {
  for (const [status, words] of [[409, /changed\. Reload/], [403, /no longer available/]]) {
    const page = await openPanel({ "GET ": LIST, "GET /evidence?key=k%201": { text: "Snippet" }, "POST ": refusal(status) });
    await fill(page);
    await page.submit();
    assert.match(page.alerts()[0], words);
    assert.equal(page.shows("correction-evidence").length, 0);
    await page.press("Reload");
    assert.equal(page.root.findByType("textarea").props.value, "  It applies weekly. ");
    act(() => page.view.unmount());
  }
});

test("another failure keeps the form, shows a refusal's reason and allows a new attempt", async () => {
  const page = await openPanel({ "GET ": LIST, "GET /evidence?key=k%201": { text: "Snippet" }, "POST ": refusal(422, "Too long") });
  await fill(page);
  await page.submit();
  assert.deepEqual(page.alerts(), ["Too long"]);
  assert.equal(page.button("Save private draft").props.disabled, false);
  act(() => page.view.unmount());
});

test("an answer that changes while the panel is open stops the flow; its old draft cannot be confirmed", async () => {
  let list = { ...LIST, items: [DRAFT] };
  const page = await openPanel({ "GET ": () => list, "GET /evidence?key=k%201": { text: "Snippet" } });
  await page.update({ content: `${CONTENT} More.` });
  assert.match(page.alerts()[0], /changed\. Reload/);
  list = { ...list, answer_hash: "h2" };
  await page.press("Reload");
  await page.press("It applies daily.Private draft");
  assert.equal(page.button("Confirm for Workspace").props.disabled, true);
  assert.match(text(page.root), /earlier version of the answer/);
  act(() => page.view.unmount());
});

test("a response for a chat that is no longer shown changes nothing", async () => {
  let answer;
  const page = await openPanel({
    "GET ": LIST, "GET /evidence?key=k%201": { text: "Snippet" }, "POST ": () => new Promise((resolve) => { answer = resolve; }),
  });
  await fill(page);
  await page.submit();
  await page.submit();
  assert.equal(page.calls.filter((call) => call.method === "POST").length, 1, "one request for a double submit");
  await page.update({ sessionId: "s2" });
  await act(async () => { answer(DRAFT); });
  await flush();
  assert.equal(page.shows("answer-correction-panel").length, 0);
  assert.equal(page.button("Confirm for Workspace"), undefined);
  act(() => page.view.unmount());
});

async function closeDuringSave() {
  const saved = {};
  const server = { list: LIST };
  const page = await openPanel({
    "GET ": () => server.list, "GET /evidence?key=k%201": { text: "Snippet" },
    "POST ": () => new Promise((resolve) => { saved.answer = resolve; }),
  });
  await fill(page);
  await page.submit();
  await closePanel(page);
  const finish = async (value) => {
    await act(async () => { saved.answer(value); });
    await settle();
  };
  return { page, server, finish, posts: () => page.calls.filter((call) => call.method === "POST").length };
}

test("a save that ends after the panel was closed leaves no draft to send again", async () => {
  const { page, server, finish, posts } = await closeDuringSave();
  server.list = { ...LIST, items: [DRAFT] };
  await finish(DRAFT);
  await showPanel(page);
  assert.equal(page.root.findByType("textarea").props.value, "");
  assert.ok(page.button("It applies daily.Private draft"), "the saved correction is listed");
  assert.equal(posts(), 1);
  act(() => page.view.unmount());
});

test("a panel reopened during a save cannot send it again and lists the result once it is saved", async () => {
  const { page, server, finish, posts } = await closeDuringSave();
  await showPanel(page);
  assert.equal(page.button("Save private draft").props.disabled, true);
  assert.match(text(page.root), /Saving correction…/);
  await page.submit();
  assert.equal(posts(), 1);
  server.list = { ...LIST, items: [DRAFT] };
  await finish(DRAFT);
  assert.equal(page.root.findByType("textarea").props.value, "");
  assert.ok(page.button("It applies daily.Private draft"));
  assert.doesNotMatch(text(page.root), /Saving correction…/);
  act(() => page.view.unmount());
});

test("a save that fails after the panel was closed keeps the draft and allows a new attempt", async () => {
  const { page, finish, posts } = await closeDuringSave();
  await finish(refusal(500));
  await showPanel(page);
  assert.equal(page.root.findByType("textarea").props.value, "  It applies weekly. ");
  assert.equal(page.button("Save private draft").props.disabled, false);
  await page.submit();
  assert.equal(posts(), 2);
  act(() => page.view.unmount());
});

test("no accessible evidence is said plainly, in German too", async () => {
  const page = await openPanel({ "GET ": { ...LIST, evidence_keys: [] } }, { locale: "de" });
  assert.ok(page.button("Korrektur vorschlagen"));
  assert.match(text(page.root), /zitiert keine Workspace-Quelle/);
  assert.equal(page.root.findAllByType("form").length, 0);
  act(() => page.view.unmount());
});
