// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/absentConnectors.test.mjs
//
// Work, Knowledge, Coding and Profile offer nothing of a connector that is not installed: no option, no action and no
// request. Not known (still loading, or failed) counts as not installed; stored values and records stay as they are.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { hasAnyConnector, hasConnector, installedKeys, lacksConnector } from "../../src/features/connectors/connectorPresence.ts";
import { act, byTestId, change, click, load, render, server, text, tick } from "./settingsRenderHarness.mjs";

const connector = (key, knowledge = true) => ({ key, label: key, knowledge, tools: 1 });
const listing = (...keys) => ({ status: 200, body: { native: keys.map((key) => connector(key)) } });
const FAILED = { status: 503, body: {} };
const isList = (call) => call.url.endsWith("/installed-connectors");
const withInstalled = (list, answer) => server((call) => (isList(call) ? list : answer(call)));
const writes = (srv) => srv.calls.filter((call) => call.method !== "GET");
const buttons = (node) => node.findAll((entry) => entry.type === "button").map(text);

async function shown(view, check) {
  try { await check(view); } finally { act(() => view.unmount()); }
}

test("a connector counts as installed only when the server's list names it", () => {
  const ready = { status: "ready", native: [connector("jira")] };
  assert.deepEqual([hasConnector(ready, "jira"), hasConnector(ready, "github"), lacksConnector(ready, "github")], [true, false, true]);
  assert.deepEqual([hasAnyConnector(ready, ["github", "jira"]), hasAnyConnector(ready, ["github"]), hasAnyConnector(ready, [])], [true, false, false]);
  for (const status of ["loading", "unavailable"]) {
    const unknown = { status, native: [connector("jira")] };
    assert.deepEqual([...installedKeys(unknown)], [], status);
    assert.equal(hasConnector(unknown, "jira"), false, status);
    assert.equal(lacksConnector(unknown, "jira"), false, `${status}: not known is not "absent" either`);
  }
});

test("Knowledge's first step names only installed systems and offers no connection without one", async () => {
  const cases = [
    [listing("confluence", "jira"), "First step: connect Confluence or Jira", true],
    [listing("jira"), "First step: connect Jira", true],
    [listing("gitlab"), "First step: connect a source", true],
    [{ status: 200, body: { native: [connector("jenkins", false)] } }, "First step: upload a document", false],
    [listing(), "First step: upload a document", false],
    [FAILED, "First step: upload a document", false],
  ];
  for (const [list, title, connects] of cases) {
    const view = await render("features/knowledge/KnowledgeFirstStep.tsx", "KnowledgeFirstStep", withInstalled(list, () => FAILED),
      { mayAuthor: true, onConnect: () => {} });
    await shown(view, () => {
      const step = byTestId(view, "knowledge-first-step")[0];
      assert.equal(text(step.findByType("strong")), title);
      assert.deepEqual(buttons(step), connects ? ["Connect a source"] : [], title);
    });
  }
});

const CONNECTIONS = { items: [
  { id: "c-1", name: "Code A", connector: "github", bound_scopes: [] },
  { id: "c-2", name: "Code B", connector: "gitlab", bound_scopes: [] },
] };

async function repositoryPanel(list) {
  const srv = withInstalled(list, (call) => ({ status: 200, body: call.method === "GET" ? CONNECTIONS : { id: "r-1", name: "demo-org/demo-shop" } }));
  const view = await render("chat/coding/repository/AddRunRepositoryPanel.tsx", "AddRunRepositoryPanel", srv,
    { workspaceId: "ws-1", onClose: () => {}, onAdded: () => {}, knowledgeHref: "/chat?area=knowledge" });
  await change(view, "run-repository-name", "demo-org/demo-shop");
  const submit = async () => {
    await act(async () => { view.root.findByType("form").props.onSubmit({ preventDefault: () => {} }); });
    await tick();
  };
  const options = () => byTestId(view, "run-repository-connection")[0].findAllByType("option").map(text);
  return { srv, view, submit, options };
}

test("a repository for runs is added only through a connection whose connector is installed", async () => {
  const { srv, view, submit, options } = await repositoryPanel(listing("gitlab"));
  await shown(view, async () => {
    assert.deepEqual(options(), ["Code B (GitLab)"]);
    await submit();
    assert.deepEqual(writes(srv).map((call) => call.body.connection_id), ["c-2"], "not the first stored connection");
  });
});

test("without an installed connector a stored connection adds nothing", async () => {
  for (const [list, notice] of [[listing(), "run-repository-no-connection"], [FAILED, "installed-connectors-unavailable"]]) {
    const { srv, view, submit, options } = await repositoryPanel(list);
    await shown(view, async () => {
      assert.deepEqual(options(), []);
      assert.equal(byTestId(view, "run-repository-add")[0].props.disabled, true);
      assert.ok(byTestId(view, notice).length, notice);
      await submit();
      assert.deepEqual(writes(srv), []);
    });
  }
});

const SETTINGS = {
  project_id: "ws-1", model_policy: "analysis@1", cost_cap_usd: 2.5, ask_reporter: true, runner: "governed", max_output_tokens: 8192,
  auto_analyze: { servicenow_new_incidents: true, jira_label: "triage" }, can_edit: true,
};

test("the analysis settings show the options of installed connectors and save the others unchanged", async () => {
  const OPTIONS = { servicenow: ["auto-servicenow"], jira: ["auto-jira", "auto-jira-label", "ask-reporter"] };
  for (const keys of [["servicenow", "jira"], ["servicenow"], ["jira"], [], null]) {
    const srv = withInstalled(keys ? listing(...keys) : FAILED, () => ({ status: 200, body: SETTINGS }));
    const view = await render("chat/work/incident/IncidentAnalysisSettingsCard.tsx", "IncidentAnalysisSettingsCard", srv, { projectId: "ws-1" });
    await tick();
    await shown(view, async () => {
      for (const [key, ids] of Object.entries(OPTIONS)) {
        for (const id of ids) assert.equal(byTestId(view, id).length > 0, Boolean(keys?.includes(key)), `${id} with ${keys}`);
      }
      if (!keys?.length) assert.doesNotMatch(text(view.root), /ServiceNow|Jira/);
      await click(view, "analysis-settings-save");
      const { body } = writes(srv)[0];
      assert.deepEqual([body.auto_analyze, body.ask_reporter], [SETTINGS.auto_analyze, true], `stored values stay with ${keys}`);
    });
  }
});

const INCIDENT = {
  id: "wi-1", project_id: "ws-1", source_type: "servicenow", source_instance: "source.test", source_key: "INC0000001",
  source_url: "https://source.test/r", title: "Login fails", description: "", source_status: "New", source_fields: {},
};
const ANALYSIS = {
  id: "an-1", work_item_id: "wi-1", status: "succeeded", error_code: null, error_detail: null, runner: "governed", model: null,
  reused: false, created_at: "2026-10-06T09:00:00Z", finished_at: "2026-10-06T09:01:00Z", analysis: { summary: "Stored summary", evidence: [] },
};

test("a stored incident analysis stays readable; its work note is prepared only with the connector", async () => {
  for (const [list, offered] of [[listing("servicenow"), true], [listing("jira"), false], [FAILED, false]]) {
    const srv = withInstalled(list, (call) => {
      if (call.url.includes("/work-item-analysis-settings/")) return { status: 200, body: SETTINGS };
      return call.url.endsWith("/analysis") ? { status: 200, body: ANALYSIS } : { status: 409, body: { detail: "off" } };
    });
    const view = await render("chat/work/incident/WorkItemAnalysis.tsx", "WorkItemAnalysis", srv, { item: INCIDENT, pollMs: 1000 });
    await tick();
    await shown(view, () => {
      assert.match(text(view.root), /Stored summary/);
      assert.equal(byTestId(view, "worknote-send").length > 0, offered);
      assert.equal(srv.calls.some((call) => call.url.endsWith("/servicenow-worknote")), offered);
    });
  }
});

test("reporter questions stay readable but cannot be sent without the connector", async () => {
  const srv = server(() => FAILED);
  const view = await render("chat/work/incident/ReporterQuestions.tsx", "ReporterQuestions", srv,
    { workItemId: "wi-1", analysisId: "an-1", questions: ["Which browser?"], initial: { state: "proposed", questions: 1 }, installed: false });
  await shown(view, () => {
    assert.match(text(view.root), /Which browser\?/);
    assert.deepEqual(buttons(view.root), []);
    assert.deepEqual(srv.calls, []);
  });
});

const ACCOUNTS = {
  user: { id: "u1", username: "dev", display_name: "Dev" }, workspaces: [{ id: "w1", name: "Demo" }],
  accounts: [{ platform: "atlassian", label: "Atlassian Cloud", identifier: "557058:abc", display_name: "Dev", verification_status: "verified" }],
  platforms: [
    { platform: "atlassian", label: "Atlassian Cloud", identifier_kind: "account_id", description: "Account" },
    { platform: "github", label: "GitHub", identifier_kind: "username", description: "Login" },
    { platform: "gitlab", label: "GitLab", identifier_kind: "username", description: "Login" },
  ],
};

test("linked accounts: an absent platform is not offered; an account already linked can only be removed", async () => {
  const cases = [
    [listing("jira", "github"), { atlassian: ["Verify", "Change", "Unlink"], github: ["Link"], gitlab: null }],
    [listing("github"), { atlassian: ["Unlink"], github: ["Link"], gitlab: null }],
    [FAILED, { atlassian: ["Unlink"], github: null, gitlab: null }],
  ];
  for (const [list, expected] of cases) {
    const view = await render("features/profile/LinkedAccountsPanel.tsx", "LinkedAccountsPanel",
      withInstalled(list, () => ({ status: 200, body: ACCOUNTS })), { userId: "me", ownAccounts: true });
    await shown(view, () => {
      for (const [platform, actions] of Object.entries(expected)) {
        const [row] = byTestId(view, `linked-account-${platform}`);
        assert.deepEqual(row ? buttons(row) : null, actions, platform);
      }
    });
  }
});

/** The Work area's navigation opened at the write-back address, with the address it leaves behind. */
async function openWriteback(fetch) {
  const location = { origin: "http://localhost", pathname: "/chat", search: "?work_view=writeback", href: "http://localhost/chat?work_view=writeback" };
  const window = {
    location, history: { state: null, replaceState: (_state, _title, href) => { location.href = String(href); } },
    localStorage: { getItem: () => null, setItem: () => {} }, addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => {},
  };
  const { useWorkAreaNavigation } = load("chat/work/useWorkAreaState.ts", { fetch, window, Event, AbortController });
  let nav;
  function Probe() {
    nav = useWorkAreaNavigation("ws-1", true, undefined);
    return null;
  }
  let view;
  await act(async () => { view = TestRenderer.create(createElement(Probe)); });
  await tick();
  const opened = { page: nav.activeNav, address: new URL(location.href).searchParams.get("work_view") };
  act(() => view.unmount());
  return opened;
}

test("the write-back address opens Work items once the connector is known to be absent", async () => {
  const opened = (list) => openWriteback(withInstalled(list, () => FAILED).fetch);
  assert.deepEqual(await opened(listing("jira")), { page: "writeback", address: "writeback" });
  assert.deepEqual(await opened(listing("servicenow")), { page: "board", address: "board" });
  assert.deepEqual(await opened(FAILED), { page: "writeback", address: "writeback" }, "not known: the page stays and says so");
});
