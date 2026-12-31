// Deep links and access that changes while the phone app is open: nothing of a lost role or another person stays.
import assert from "node:assert/strict";
import { test } from "node:test";
import { fullAccess, OFFLINE, phoneSession, plain, REFUSED, startApp } from "./mobileRoleHarness.mjs";

const SESSION = "/api/v1/mobile/session";
const BOOTSTRAP = "/chat/api/bootstrap";
const SIGNED_OUT = { status: 401, body: { reason: "not_paired" } };

for (const [name, hash, page, id] of [
  ["a run's gate opens the run", "#item=gate%3Ar1", "RunPage", (props) => props.runId === "r1"],
  ["an approval opens the approval", "#item=tool_approval%3Aa1", "ApprovalPage", (props) => props.approval.id === "a1"],
]) {
  test(`deep link: ${name}, at the start and while open`, async () => {
    const cold = await startApp({ hash });
    assert.equal(cold.detail()?.kind, page);
    assert.ok(id(cold.detail().props));
    cold.close();
    const warm = await startApp();
    await warm.do(() => warm.screen().setTab("more"));
    await warm.do(() => warm.browser.openLink(hash));
    assert.equal(warm.detail()?.kind, page);
    warm.close();
  });
}

test("deep link: an item the role no longer allows says so instead of doing nothing", async () => {
  const answers = fullAccess();
  answers["/api/v1/approvals/decidable"] = REFUSED;
  const app = await startApp({ answers, hash: "#item=tool_approval%3Aa1" });
  assert.equal(app.detail(), null);
  assert.equal(app.screen().tab, "home");
  assert.match(app.screen().error, /no longer waiting for you|access/);
  app.close();
});

test("an attention link never leaves the platform's origin", async () => {
  const app = await startApp();
  const item = (href) => ({ key: "k", kind: "problem", id: "x", runId: null, sessionId: null, link: { href, label: "Open" } });
  for (const href of ["//other.example/x", "/\\other.example/x", "/\t/other.example/x", "https://other.example"]) {
    app.screen().openItem(item(href));
    assert.equal(app.browser.location.href, "/m/", JSON.stringify(href));
  }
  app.screen().openItem(item("/work?item=1"));
  assert.equal(app.browser.location.href, "/work?item=1");
  app.close();
});

test("a Workspace taken away disappears with its chats and the choice falls back to all", async () => {
  const app = await startApp({ choice: "p2" });
  app.platform.answers[BOOTSTRAP] = { status: 200, body: {
    projects: [{ id: "p1", name: "Alpha" }], activeThreadGroups: [{ projectId: "p1", sessions: [{ id: "t1", title: "Alpha chat" }] }],
  } };
  await app.do(() => app.browser.poll());
  assert.equal(app.screen().workspace, "");
  assert.deepEqual(plain(app.screen().shownThreads.map((thread) => thread.id)), ["t1"]);
  app.close();
});

test("lost access to the platform clears the lists and is not reported as a network problem", async () => {
  const app = await startApp();
  app.platform.answers[BOOTSTRAP] = REFUSED;
  await app.do(() => app.browser.poll());
  const shown = app.screen();
  assert.deepEqual([shown.shownThreads.length, shown.shownApprovals.length, shown.needs.length, shown.shownCases.length], [0, 0, 0, 0]);
  assert.equal(shown.runRows, null);
  assert.match(shown.error, /access/i);
  assert.doesNotMatch(shown.error, /VPN/);
  assert.equal(app.browser.badges.at(-1), 0);
  app.close();
});

test("an outage keeps the lists and names the connection", async () => {
  const app = await startApp();
  app.platform.answers[BOOTSTRAP] = OFFLINE;
  await app.do(() => app.browser.poll());
  assert.equal(app.screen().shownThreads.length, 2);
  assert.match(app.screen().error, /VPN/);
  app.close();
});

test("a slow answer from before a role change does not bring the old lists back", async () => {
  const app = await startApp();
  let release;
  app.platform.held.set(BOOTSTRAP, new Promise((done) => { release = done; }));
  await app.do(() => app.browser.poll());
  app.platform.answers[BOOTSTRAP] = { status: 200, body: { projects: [{ id: "p1", name: "Alpha" }], activeThreadGroups: [] } };
  await app.do(() => app.browser.poll());
  assert.equal(app.screen().shownThreads.length, 0);
  await app.do(() => release());
  assert.equal(app.screen().shownThreads.length, 0);
  assert.equal(app.screen().loading, false);
  app.close();
});

test("a plugin page taken away returns to the tabs, which keep refreshing", async () => {
  const app = await startApp();
  await app.do(() => app.screen().openPage({ kind: "plugin", key: app.screen().phonePages[0].key }));
  assert.equal(app.detail()?.kind, "PluginPage");
  app.platform.answers["/api/v1/plugins"] = REFUSED;
  await app.do(() => app.browser.resume());
  assert.equal(app.detail(), null);
  const before = app.platform.asked.length;
  await app.do(() => app.browser.poll());
  assert.ok(app.platform.asked.length > before, "the tabs poll again");
  app.close();
});

test("a signed-out phone keeps nothing for the next person", async () => {
  const app = await startApp();
  await app.do(() => app.screen().openPage({ kind: "run", runId: "r1", title: "Run" }));
  app.platform.answers[SESSION] = SIGNED_OUT;
  await app.do(() => app.browser.resume());
  assert.ok(app.shows("connect"));
  assert.equal(app.browser.badges.at(-1), 0);
  app.platform.answers[SESSION] = phoneSession("u2");
  app.platform.answers[BOOTSTRAP] = OFFLINE;
  await app.do(() => app.seen.connect.onClaim());
  assert.equal(app.detail(), null);
  assert.equal(app.screen().session.user.id, "u2");
  assert.equal(app.screen().shownThreads.length, 0);
  assert.equal(app.screen().shownApprovals.length, 0);
  app.close();
});

test("a connection lost during renewal does not sign the phone out", async () => {
  const app = await startApp();
  app.platform.answers[SESSION] = OFFLINE;
  await app.do(() => app.browser.resume());
  assert.equal(app.shows("connect"), false);
  assert.equal(app.screen().shownThreads.length, 2);
  // The same when a request finds its access cookie expired and the renewal cannot reach the platform.
  app.platform.answers[BOOTSTRAP] = SIGNED_OUT;
  await app.do(() => app.browser.poll());
  assert.equal(app.shows("connect"), false);
  app.close();
});
