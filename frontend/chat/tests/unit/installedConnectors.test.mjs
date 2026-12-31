// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/installedConnectors.test.mjs
//
// A connector that is not installed is not offered and not saved: source systems, Action steps, repository providers.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, byTestId, load, render, server, text, tick } from "./settingsRenderHarness.mjs";

const noop = () => {};
const native = (...keys) => keys.map((key) => ({ key, label: `${key} label`, knowledge: true, tools: 1 }));
const isList = (call) => call.url === "/admin/chat/api/panel/installed-connectors";
const listing = (...keys) => server((call) => ({ status: 200, body: isList(call) ? { native: native(...keys) } : {} }));
const failing = () => server(() => ({ status: 500, body: {} }));
const never = () => ({ fetch: () => new Promise(() => {}), calls: [] });
const selectOf = (view, match) => view.root.find((node) => node.type === "select" && match(node.props));
const optionsOf = (view, match) => selectOf(view, match).findAllByType("option").map((node) => node.props.value);
const requests = (srv) => srv.calls.filter(isList).length;

const FORM = "admin/components/workspaceKnowledge/KnowledgeConnectorForm.tsx";
const source = (extra = {}) => ({ editing: null, busy: false, onSave: async () => true, onCancel: noop, ...extra });
const isSystem = (props) => props["aria-label"] === "Source system";

test("a new source offers installed systems only, the same for Workspace and platform admins", async () => {
  for (const isPlatformAdmin of [false, true]) {
    const srv = listing("jira", "servicenow", "unknown_kind");
    const view = await render(FORM, "KnowledgeConnectorForm", srv, source({ isPlatformAdmin }));
    assert.deepEqual(optionsOf(view, isSystem), ["jira", "servicenow"]);
    assert.equal(selectOf(view, isSystem).props.value, "jira");
    assert.doesNotMatch(text(view.root), /Confluence/);
    assert.equal(requests(srv), 1);
  }
});

test("loading, no installed system, and a failed list with its retry show no source form", async () => {
  const loading = await render(FORM, "KnowledgeConnectorForm", never(), source());
  assert.equal(loading.root.findAllByType("form").length, 0);

  const none = await render(FORM, "KnowledgeConnectorForm", listing(), source());
  assert.equal(none.root.findAllByType("form").length, 0);
  assert.ok(byTestId(none, "source-kinds-none").length);

  let up = false;
  const srv = server(() => (up ? { status: 200, body: { native: native("jira") } } : { status: 500, body: {} }));
  const view = await render(FORM, "KnowledgeConnectorForm", srv, source());
  assert.ok(byTestId(view, "installed-connectors-unavailable").length);
  assert.equal(view.root.findAllByType("form").length, 0);
  up = true;
  await act(async () => { view.root.findByType("button").props.onClick(); });
  await tick();
  assert.deepEqual(optionsOf(view, isSystem), ["jira"]);
});

// The three forms with a selection held by their parent: [file, export, props for a selection, select matcher, nothing selected].
const STEP = ["admin/components/AdminTaskStepForm.tsx", "AdminTaskStepForm", (value, onSubmit) => ({
  taskId: "t1", editingStep: null, stepFormName: "Fetch", stepFormType: "connector_fetch", stepFormConnector: value, setStepFormConnector: noop,
  stepFormConnectorAction: "", panelAgents: [], stepFormInstructions: "", stepFormAgentId: "", stepFormContextFields: "",
  stepFormConnectorParams: "", stepFormMaxFix: 2, stepFormTimeout: 60, stepFormError: null, stepFormLoading: false,
  onSubmitStep: onSubmit, onCancel: noop,
}), (props) => props.value !== "connector_fetch", ""];
const REPOSITORY = ["admin/components/projectCodeSync/CodeRepositoryForm.tsx", "CodeRepositoryForm", (value, onSubmit) => ({
  projectCodeRepositoryProvider: value, handleSaveProjectCodeRepository: onSubmit,
}), (props) => props.id === "project-code-repo-provider", "local"];
const BOOTSTRAP = ["admin/components/projectsTab/policies/ProjectRepositoryBootstrapForm.tsx", "ProjectRepositoryBootstrapForm", (value, onSubmit) => ({
  projectRepoBootstrapProvider: value, onSubmit, onUseImplicitLocalFallback: noop,
}), (props) => props.id === "project-repo-bootstrap-provider", "local"];

async function submitted([file, name, props], srv, value) {
  let saves = 0;
  const view = await render(file, name, srv, props(value, async () => { saves += 1; }));
  const button = view.root.find((node) => node.type === "button" && node.props.type === "submit");
  await act(async () => { view.root.findByType("form").props.onSubmit({ preventDefault: noop }); });
  assert.equal(Boolean(button.props.disabled), saves === 0, "the button says what a submit does");
  return { view, saves };
}

test("forms offer the installed connectors and save an installed selection", async () => {
  for (const form of [STEP, REPOSITORY, BOOTSTRAP]) {
    const { view, saves } = await submitted(form, listing("bitbucket"), "bitbucket");
    assert.deepEqual(optionsOf(view, form[3]), [form[4], "bitbucket"]);
    assert.equal(saves, 1, form[1]);
  }
});

test("a selection that is not installed, still loading or unknown after an error is shown but never saved", async () => {
  for (const form of [STEP, REPOSITORY, BOOTSTRAP]) {
    for (const [srv, notice] of [
      [listing("bitbucket"), "installed-connectors-blocked"],
      [listing(), "installed-connectors-blocked"],
      [never(), "installed-connectors-loading"],
      [failing(), "installed-connectors-unavailable"],
    ]) {
      const { view, saves } = await submitted(form, srv, "github");
      assert.equal(saves, 0, `${form[1]}: ${notice}`);
      assert.ok(optionsOf(view, form[3]).includes("github"), "the selection stays visible");
      assert.ok(byTestId(view, notice).length, `${form[1]}: ${notice}`);
    }
  }
});

test("without a connector the forms save even when none is installed or the list failed", async () => {
  for (const form of [STEP, REPOSITORY, BOOTSTRAP]) {
    const none = await submitted(form, listing(), form[4]);
    assert.equal(none.saves, 1);
    assert.ok(byTestId(none.view, "installed-connectors-none").length);
    assert.equal((await submitted(form, failing(), form[4])).saves, 1);
  }
});

test("an Action step does not offer a connector without tools", async () => {
  const srv = server(() => ({ status: 200, body: { native: [{ key: "wiki", label: "Wiki", knowledge: true, tools: 0 }, ...native("gitlab")] } }));
  const { view } = await submitted(STEP, srv, "");
  assert.deepEqual(optionsOf(view, STEP[3]), ["", "gitlab"]);
});

test("no request or answer is shared: a reader of the next session never gets the previous session's list", async () => {
  const answers = [];
  const fetch = () => new Promise((resolve) => { answers.push((...keys) => resolve({ ok: true, json: async () => ({ native: native(...keys) }) })); });
  const { loadInstalledConnectors } = load("features/connectors/installedConnectors.ts", { fetch });
  const previous = loadInstalledConnectors();
  const next = loadInstalledConnectors();
  assert.equal(answers.length, 2);
  answers[1]("gitlab");
  answers[0]("jira");
  assert.equal((await next).native[0].key, "gitlab");
  assert.equal((await previous).native[0].key, "jira");
});
