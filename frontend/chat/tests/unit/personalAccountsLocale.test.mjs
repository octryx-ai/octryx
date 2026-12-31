// Linked accounts, the personal coding engine and the personal alerts in both languages: open messages follow the
// language; account names, engine names, targets and the server's own messages stay as they are.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const fail = (fields = {}) => async () => { throw Object.assign(new Error(fields.message ?? ""), fields); };
const alertText = (root) => text(root.findByProps({ role: "alert" }));
const statusText = (root) => text(root.findByProps({ role: "status" }));
const press = (root, label) => act(async () => {
  root.findAllByType("button").find((node) => text(node) === label).props.onClick();
});

function open(file, stubs = {}) {
  const store = load("i18n/index.ts");
  return { module: load(file, { index: store, ...stubs }), speak: (locale) => act(async () => { store.setLocale(locale); }) };
}

const ACCOUNTS = {
  workspaces: [{ id: "w1", name: "Linked accounts" }],
  platforms: [{ platform: "atlassian", label: "Atlassian", identifier_kind: "account_id", description: "Jira Cloud account" },
    { platform: "github", label: "GitHub", identifier_kind: "username", description: "GitHub login" }],
  accounts: [{ platform: "atlassian", label: "Atlassian", identifier: "5b10a", display_name: "Verified", verification_status: "verified" }],
};

test("linked accounts: actions, notices and refusals change language; names and descriptions do not", async () => {
  const { module, speak } = open("features/profile/LinkedAccountsPanel.tsx", { linkedAccountsApi: {
    loadLinkedAccounts: async () => ACCOUNTS,
    verifyLinkedAccount: async () => ({ account: ACCOUNTS.accounts[0] }),
    saveLinkedAccount: fail({ code: "invalid_username" }), removeLinkedAccount: noop,
  }, installedConnectors: { useInstalledConnectors: () => ({ status: "ready", retry: noop, native: ["jira", "github"]
    .map((key) => ({ key, label: key, knowledge: false, tools: 1 })) }) } });
  const view = await render(module.LinkedAccountsPanel, { userId: "me", ownAccounts: true });
  const root = view.root;
  await press(root, "Verify");
  assert.equal(statusText(root), "Atlassian account verified.");
  await speak("de");
  assert.equal(statusText(root), "Konto für Atlassian bestätigt.");
  assert.equal(root.findByType("section").props["aria-label"], "Verknüpfte Konten");
  assert.equal(text(root.findByType("option")), "Linked accounts", "a Workspace keeps its name");
  const atlassian = root.findByProps({ "data-testid": "linked-account-atlassian" });
  assert.match(text(atlassian), /5b10aVerified/);
  assert.deepEqual(atlassian.findAllByType("button").map(text), ["Prüfen", "Ändern", "Verknüpfung aufheben"]);
  assert.equal(text(root.findByProps({ className: "work-badge work-badge--active" })), "Bestätigt");
  assert.match(text(root.findByProps({ "data-testid": "linked-account-github" })), /GitHub login/);
  await press(root, "Verknüpfen");
  assert.match(text(root.findByProps({ className: "linked-accounts__edit" })), /^Benutzername/);
  await act(async () => { root.findByType("input").props.onChange({ target: { value: "a b" } }); });
  await press(root, "Speichern");
  assert.equal(alertText(root), "Ein Benutzername enthält keine Leerzeichen oder Schrägstriche.");
  await speak("en");
  assert.equal(alertText(root), "A username has no spaces or slashes.");
  act(() => view.unmount());
});

const engines = (engine, choice) => ({ project_id: "w1", engines: ["claude_code", "codex"], source: "workspace", can_edit: false,
  workspace: { allowed: ["claude_code", "codex"], default: null },
  effective: { engine, source: choice ? "person" : "workspace", allowed: ["claude_code", "codex"], workspace_default: "claude_code",
    platform_default: "claude_code", person_choice: choice } });

test("the personal engine: the saved line and a refusal follow the language; the request stays the same", async () => {
  const sent = [];
  let answer = { ok: true, status: 200, body: engines("codex", "codex") };
  const { module, speak } = open("features/engines/PersonalEngineCard.tsx", {
    engineApi: { loadWorkspaceEngines: async () => engines("claude_code", null),
      saveOwnEngine: async (project, body) => { sent.push([project, body.engine]); return answer; } },
    SettingsKit: { OptionCards: (p) => createElement("div", { role: "radiogroup", "aria-label": p.label }, p.options.map((option) =>
      createElement("button", { key: option.value, onClick: () => p.onChange(option.value) }, option.title))) },
  });
  const view = await render(module.PersonalEngineCard, { projectId: "w1", workspaceName: "Payments" });
  const root = view.root;
  assert.match(text(root), /What your coding sessions run on in Payments\./);
  await press(root, "Codex");
  assert.equal(statusText(root), "Saved. Your next session uses Codex.");
  await speak("de");
  assert.equal(statusText(root), "Gespeichert. Ihre nächste Sitzung verwendet Codex.");
  assert.equal(root.findByProps({ role: "radiogroup" }).props["aria-label"], "Ihre Coding-Engine");
  assert.deepEqual(root.findAllByType("button").map(text), ["Standard des Arbeitsbereichs (Claude Code)", "Claude Code", "Codex"]);
  assert.equal(text(root.findByProps({ "data-testid": "engine-effective" })), "Sie verwenden: Codex (Ihre Auswahl)");
  answer = { ok: false, status: 403, body: null };
  await press(root, "Standard des Arbeitsbereichs (Claude Code)");
  assert.equal(alertText(root), "Nicht gespeichert: Sie dürfen diese Einstellung nicht ändern.");
  await speak("en");
  assert.equal(alertText(root), "Not saved: you are not allowed to change this setting.");
  assert.deepEqual(sent, [["w1", "codex"], ["w1", null]]);
  act(() => view.unmount());
});

const dataTable = (p) => createElement("table", { "aria-label": p.label }, createElement("tbody", null, p.rows.map((row) =>
  createElement("tr", { key: p.rowKey(row) }, p.columns.map((column) => createElement("td", { key: column.key }, column.render(row))),
    createElement("td", { key: "menu" }, p.rowMenu(row))))));
const actionMenu = (p) => createElement("menu", { "data-name": p.row.objectName }, p.items.map((item) =>
  createElement("button", { key: item.label, onClick: item.onSelect }, item.label)));

test("my notifications: rows, menus and messages change language; a server message is shown as sent", async () => {
  const email = { id: "s1", user_id: "u1", project_id: null, event_type: "problem.raised", channel_type: "email",
    channel_config_id: null, target: "me@example.com", template_id: null, is_active: true };
  let sendTest = async () => {};
  const { module, speak } = open("chat/notifications/MyNotificationsPage.tsx", {
    problemAlertsApi: { loadSubscriptions: async () => [email], saveSubscription: noop, removeSubscription: fail(), sendTest: () => sendTest() },
    PageHeader: { PageHeader: (p) => createElement("header", null, p.eyebrow, "|", p.title) },
    DataTable: { DataTable: dataTable }, ActionMenu: { ActionMenu: actionMenu },
    StatusLabel: { StatusLabel: (p) => createElement("em", null, p.label) },
    ConfirmDialog: { ConfirmDialog: (p) => createElement("dialog", null, p.title, "|", p.children, "|", p.error,
      createElement("button", { onClick: p.onConfirm }, p.confirmLabel)) },
    ProblemAlertForm: { ProblemAlertForm: (p) => createElement("form", null, p.title, "|", p.primaryLabel) },
  });
  const view = await render(module.MyNotificationsPage, {});
  const root = view.root;
  await press(root, "Send test");
  assert.equal(statusText(root), "Test sent; it is being delivered.");
  await speak("de");
  assert.equal(statusText(root), "Test gesendet; er wird zugestellt.");
  assert.equal(text(root.findByType("header")), "Meine Einstellungen|Benachrichtigungen");
  assert.equal(root.findByType("table").props["aria-label"], "Probleme mit Läufen und Geräten");
  assert.deepEqual(root.findAllByType("tr").map((row) => text(row.findAllByType("td")[0])), ["In der App", "E-Mail", "Slack", "Microsoft Teams"]);
  assert.deepEqual(root.findAllByType("tr").map((row) => text(row.findAllByType("td")[2])),
    ["Octryx", "me@example.com", "Nicht eingerichtet", "Nicht eingerichtet"]);
  assert.deepEqual(root.findAllByProps({ role: "switch" }).map((node) => node.props["aria-label"]),
    ["Benachrichtigungen per E-Mail", "Benachrichtigungen per Slack", "Benachrichtigungen per Microsoft Teams"]);
  sendTest = fail({ message: "Channel email is disabled" });
  await press(root, "Test senden");
  assert.equal(alertText(root), "Channel email is disabled");
  await press(root, "Entfernen…");
  await press(root, "Entfernen");
  assert.equal(text(root.findByType("dialog")), "Benachrichtigungen per E-Mail entfernen?|Probleme werden nicht mehr gesendet an me@example.com.|"
    + "Das hat nicht funktioniert. Versuchen Sie es erneut.Entfernen");
  await act(async () => { root.findAllByProps({ role: "switch" })[1].props.onClick(); });
  assert.equal(text(root.findByType("form")), "Benachrichtigungen per Slack|Benachrichtigungen per Slack einschalten");
  act(() => view.unmount());
});

test("the alert form: German labels, and a refusal without a message reads in the chosen language", async () => {
  const { module, speak } = open("features/notifications/ProblemAlertForm.tsx", {
    SidePanel: { SidePanel: (p) => createElement("aside", null, p.title, "|", p.subtitle, p.children, p.footer) },
    FormSection: { FormSection: (p) => createElement("fieldset", null, p.title, p.children) },
  });
  let refusal = "";
  let closed = 0;
  const view = await render(module.ProblemAlertForm, { title: "Alerts", primaryLabel: "Go", fixedChannel: "email",
    initial: { channel_type: "email", target: "me@example.com", is_active: true }, onClose: () => { closed += 1; }, onSave: async () => refusal });
  const root = view.root;
  await press(root, "Go");
  assert.equal(alertText(root), "That did not work. Try again.");
  await speak("de");
  assert.equal(alertText(root), "Das hat nicht funktioniert. Versuchen Sie es erneut.");
  assert.equal(text(root.findByType("label")), "E-Mail-Adresse");
  assert.equal(root.findByType("input").props.value, "me@example.com");
  assert.equal(text(root.findByType("code")), "problem.raised");
  refusal = "The address is not valid.";
  await press(root, "Go");
  assert.equal(alertText(root), "The address is not valid.");
  assert.equal(closed, 0);
  refusal = null;
  await press(root, "Go");
  assert.equal(closed, 1);
  act(() => view.unmount());
});
