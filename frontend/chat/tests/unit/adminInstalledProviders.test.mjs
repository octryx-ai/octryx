// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/adminInstalledProviders.test.mjs
//
// Admin offers nothing of a connector that is not installed: no section, link, option, name or request. Stored data of
// one stays readable, and what could start it is gone. A list that is loading or failed offers nothing new either.
import assert from "node:assert/strict";
import { test } from "node:test";
import { load } from "./adminPartsLoader.mjs";
import { makeLoader } from "./automationTestLoader.mjs";
import { all, buttons, createAsync, noop, plain } from "./adminGuardRenderers.mjs";
import { act, byTestId, server, text, tick } from "./settingsRenderHarness.mjs";
import { createElement } from "react";

const native = (...keys) => keys.map((key) => ({ key, label: key, knowledge: true, tools: 1 }));
const ready = (...keys) => ({ status: "ready", native: native(...keys) });
const LOADING = { status: "loading", native: [] }, FAILED = { status: "unavailable", native: [] };
const isList = (call) => call.url.endsWith("/installed-connectors");
/** A server with these connectors installed (null: the list fails); other requests get `answer`. */
const serverWith = (keys, answer = () => ({ status: 200, body: {} })) => server((call) => (isList(call)
  ? (keys ? { status: 200, body: { native: native(...keys) } } : { status: 500, body: {} }) : answer(call)));
const never = () => ({ fetch: () => new Promise(() => {}), calls: [] });

async function render(relative, name, srv, props) {
  const component = relative.includes("/inboundWebhooks/")
    ? makeLoader({ "/AutomationIcon": { AutomationIcon: () => null } })(relative)
    : load(relative, { fetch: srv.fetch, performance });
  const view = await createAsync(createElement(component[name], props));
  await tick();
  return view;
}
const others = (srv) => srv.calls.filter((call) => !isList(call)).length;

const PROVIDER_NAMES = /Jira|Confluence|ServiceNow|GitHub|GitLab|Bitbucket|Azure|Jenkins/;

test("installed, absent, loading and failed are told apart", () => {
  const { isInstalled, isKnownAbsent, anyInstalled } = load("admin/config/installedProviders.ts");
  assert.deepEqual([ready("jira"), ready(), LOADING, FAILED].map((list) => [isInstalled(list, "jira"), isKnownAbsent(list, "jira")]),
    [[true, false], [false, true], [false, false], [false, false]]);
  assert.equal(anyInstalled(ready("gitlab"), ["github", "gitlab"]), true);
  assert.equal(anyInstalled(ready("jira"), ["github", "gitlab"]), false);
});

// [file, export, props, connector that brings the section]
const SECTIONS = [
  ["admin/components/projectsTab/repositories/PrReviewBotSection.tsx", "PrReviewBotSection", { workspaceId: "w1" }, "gitlab"],
  ["admin/components/workspaceSettings/WorkspaceDocumentationTargetCard.tsx", "WorkspaceDocumentationTargetCard",
    { projectId: "p1", isAdmin: true }, "confluence"],
];

test("a section that needs a connector is absent without it, asks for nothing, and says when the list failed", async () => {
  for (const [file, name, props, connector] of SECTIONS) {
    const absent = serverWith(["servicenow"]);
    assert.equal((await render(file, name, absent, props)).toJSON(), null, name);
    assert.equal(others(absent), 0, `${name}: no request for its settings`);
    assert.equal((await render(file, name, never(), props)).toJSON(), null, `${name}: nothing while loading`);
    const failed = serverWith(null);
    const view = await render(file, name, failed, props);
    assert.equal(byTestId(view, "installed-connectors-unavailable").length, 1, name);
    assert.doesNotMatch(text(view.root), PROVIDER_NAMES);
    assert.equal(others(failed), 0);
    const present = serverWith([connector], () => ({ status: 404, body: {} }));
    await render(file, name, present, props);
    assert.ok(others(present) > 0, `${name}: with its connector the settings load`);
  }
});

test("adding a repository from a connection needs a Git host and the repository source", async () => {
  const link = async (srv) => {
    const view = await render("admin/components/projectsTab/repositories/WorkspaceRepositoriesSection.tsx", "WorkspaceRepositoriesSection",
      srv, { workspaceId: "w1" });
    assert.ok(buttons(view).includes("+ Set up from a Knowledge source"));
    assert.doesNotMatch(text(view.root), PROVIDER_NAMES);
    return byTestId(view, "repository-add-from-connection").length;
  };
  const items = () => ({ status: 200, body: { items: [] } });
  assert.equal(await link(serverWith(["github", "git_repository"], items)), 1);
  for (const keys of [["github"], ["git_repository"], ["jira", "git_repository"], null]) assert.equal(await link(serverWith(keys, items)), 0);
});

test("a connection's repositories offer a new one only while its own connector is installed", async () => {
  const link = async (keys, type) => byTestId(await render("admin/components/connections/ConnectionUseTabs.tsx", "RepositoriesTab",
    serverWith(keys), { detail: { id: "c1", type, repositories: [] } }), "connection-add-repository").length;
  assert.equal(await link(["github", "git_repository"], "github"), 1);
  assert.equal(await link(["gitlab", "git_repository"], "github"), 0);
  assert.equal(await link(null, "github"), 0);
  assert.equal(await link(["jira", "git_repository"], "jira"), 0);
});

// The server lists the sources of installed connectors only, and names their hosts in the label.
const SOURCES = [
  { key: "generic", label: "Any JSON", polled: false, samples: [] },
  { key: "scm_pull_request", label: "Pull request (Example host)", polled: false, samples: [] },
];

test("a stored webhook's source is gone when the server no longer lists it", () => {
  const { sourceIsGone } = load("admin/components/inboundWebhooks/inboundWebhookModel.ts");
  assert.equal(sourceIsGone({ source_type: "scm_pull_request" }, SOURCES), false);
  assert.equal(sourceIsGone({ source_type: "old_change" }, SOURCES), true);
  assert.equal(sourceIsGone({ source_type: "old_change" }, []), false, "no source list yet");
});

test("the create form offers the server's sources and its timestamp note names no other host", async () => {
  const view = await render("admin/components/inboundWebhooks/InboundWebhookCreateDrawer.tsx", "InboundWebhookCreateDrawer", serverWith([]), {
    sources: SOURCES.slice(1), projects: [], actions: [], readJson: async () => [], onCreated: noop, onOpen: noop, onClose: noop,
  });
  assert.match(text(byTestId(view, "webhook-timestamp-fixed")[0]), /send no timestamp header/);
  assert.match(text(view.root), /Pull request \(Example host\)/);
  assert.doesNotMatch(text(view.root), PROVIDER_NAMES);
});

const WEBHOOK = {
  id: "h1", name: "Merges", project_id: "p1", workspace_name: "Ops", source_type: "scm_pull_request", source_label: SOURCES[1].label,
  polled: false, is_active: false, has_secret: true, trigger_path: "/hooks/h1", task_id: null, action: null,
  result_to: { kind: "chat", label: "Chat" }, state: "paused", setup_gap: null, setup_message: "", alert_filter: "all",
  group_window_minutes: 0, rate_limit_per_hour: 10, week: { alerts: 1, grouped: 0, started: 1 }, last_event: null,
};

test("a stored webhook of an absent host keeps its record but cannot be resumed, rotated or tested", async () => {
  const drawer = (sourceGone) => render("admin/components/inboundWebhooks/InboundWebhookDetailDrawer.tsx", "InboundWebhookDetailDrawer", serverWith([]), {
    webhook: WEBHOOK, source: SOURCES[1], actions: [], readJson: async () => [], onChanged: noop, onClose: noop, sourceGone,
  });
  const gone = await drawer(true);
  assert.equal(byTestId(gone, "inbound-source-gone").length, 1);
  assert.equal(byTestId(gone, "inbound-webhook-toggle").length, 0);
  assert.ok(!buttons(gone).includes("Rotate secret…"));
  assert.match(text(gone.root), /Recent alerts/);
  const present = await drawer(false);
  assert.equal(byTestId(present, "inbound-source-gone").length, 0);
  assert.equal(text(byTestId(present, "inbound-webhook-toggle")[0]), "Resume");
  assert.ok(buttons(present).includes("Rotate secret…"));
});

test("a stored knowledge source of an absent connector can only be removed", () => {
  const { sourceMenuItems, syncAvailability } = load("admin/components/workspaceKnowledge/sources/sourceRowModel.ts");
  const source = { connector_key: "tickets", kind: "jira", state: "active", scope: {}, running: false };
  const labels = (gone) => plain(sourceMenuItems(source, { busy: false, running: false, gone }, {}).map((item) => item.label));
  assert.deepEqual(labels(true), ["Remove"]);
  assert.deepEqual(labels(false), ["Sync now", "Pause", "Edit", "Releases", "Remove"]);
  assert.equal(syncAvailability(source, { busy: false, running: false, gone: true }), "unsupported");
  assert.equal(syncAvailability(source, { busy: false, running: false }), "ready");
});

test("private hosts show and offer installed connectors only; stored entries of others are never sent", async () => {
  const answer = () => ({ status: 200, body: { allowlistable: ["jira", "gitlab", "outbound_webhook"],
    connections: { jira: ["jira.internal:443"], gitlab: ["git.internal:443"] } } });
  const section = (srv) => render("admin/components/connectorsTab/PrivateHostAllowlistSection.tsx", "PrivateHostAllowlistSection",
    srv, { configuredConnectors: ["jira"] });
  const srv = serverWith(["gitlab"], answer);
  const some = await section(srv);
  assert.match(text(some.root), /git\.internal:443/);
  assert.match(text(some.root), / · 1 allowed/);
  assert.doesNotMatch(text(some.root), /jira/i);
  assert.deepEqual(all(some, "option").map((node) => node.props.value), ["", "outbound_webhook"]);
  assert.ok(srv.calls.every((call) => call.method === "GET"));
  const failed = await section(serverWith(null, answer));
  assert.equal(byTestId(failed, "installed-connectors-unavailable").length, 1);
  assert.doesNotMatch(text(failed.root), /jira|gitlab|git\.internal/i);
  assert.match(text((await section(serverWith(["jira", "gitlab"], answer))).root), / · 2 allowed/);
});

test("the designer offers the server's events only; a stored one it no longer lists can be unticked", async () => {
  const watch = async (conditions) => {
    const changes = [];
    const view = await render("admin/components/agentsWorkflows/canvas/designer/inspector/NodeInspectorForm.tsx", "Form", serverWith([]), {
      node: { id: "w", type: "watch", label: "", config: { conditions } }, nodes: [], edges: [], catalog: { watchConditions: ["ci.failed"] },
      editable: true, issues: [], set: (key, value) => changes.push([key, value]),
    });
    return { labels: all(view, "label").map(text), boxes: all(view, "input"), changes };
  };
  assert.deepEqual((await watch([])).labels, ["CI failed"]);
  const stored = await watch(["jira.status"]);
  assert.deepEqual(stored.labels, ["CI failed", "Jira status changed (not known any more: untick it)"]);
  act(() => stored.boxes[1].props.onChange({ target: { checked: false } }));
  assert.deepEqual(plain(stored.changes), [["conditions", []]]);
});

test("a removed webhook source cannot be submitted or silently switched", async () => {
  const { useInboundWebhookCreate } = makeLoader({})("admin/components/inboundWebhooks/useInboundWebhookCreate.ts");
  const posts = [];
  const readJson = async (_, init) => {
    if (init?.method === "POST") posts.push(init.body);
    return [];
  };
  let form;
  function Probe({ sources }) {
    form = useInboundWebhookCreate({ sources, actions: [], readJson, onCreated: noop });
    return null;
  }
  const view = await createAsync(createElement(Probe, { sources: [{ key: "generic" }, { key: "external" }] }));
  await act(async () => { form.setSource("external"); });
  await act(async () => { view.update(createElement(Probe, { sources: [{ key: "generic" }] })); });
  assert.equal(form.source, "");
  await act(async () => { await form.create(); });
  assert.deepEqual(posts, []);
  await act(async () => { view.unmount(); });
});
