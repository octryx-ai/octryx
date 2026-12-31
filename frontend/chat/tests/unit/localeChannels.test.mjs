// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/localeChannels.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import * as i18n from "../../src/i18n/index.ts";
import { act, text } from "./settingsRenderHarness.mjs";
import { createAsync, noop } from "./adminGuardRenderers.mjs";
import { loadStubbed, stubs } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const localized = (file, omitted = [], extra = {}) =>
  loadStubbed(`admin/components/${file}`, omitted, extra, { "/i18n/index": i18n });
const speak = (locale) => act(() => i18n.setLocale(locale));
const dispose = (view) => { act(() => view.unmount()); speak("en"); };
const hosts = (view, type) => view.root.findAll((node) => node.type === type);

const CHANNEL = {
  id: 7, plugin_id: "slack", name: "Support Room", description: "Sent by the server", project_id: null, project_name: null,
  enabled: true, config: {}, status: "running", updated_at: null, webhook_url: "https://hooks.example/7",
  secret_fields: { bot_token: { has_value: true } },
  config_fields: [
    { name: "bot_token", type: "string", secret: true, required: true, description: "Server help" },
    { name: "dm_policy", type: "select", options: ["open", "allowlist", "future_mode"] },
    { name: "allow_from", type: "list" },
    { name: "custom_field", type: "string" },
  ],
};

const formProps = (overrides = {}) => ({
  channel: CHANNEL, onClose: noop, projects: [{ id: "p1", name: "Channel" }], channelFormName: "Support Room", setChannelFormName: noop,
  channelFormProjectId: "", setChannelFormProjectId: noop, channelFormEnabled: true, setChannelFormEnabled: noop,
  channelShowRawJson: false, setChannelShowRawJson: noop, channelConfigJson: "{}", setChannelConfigJson: noop,
  channelFormValues: { dm_policy: "allowlist", allow_from: [] }, setChannelFormValues: noop, channelFormError: null,
  channelFormLoading: false, onSave: noop, ...overrides,
});

test("the config form changes its words with the language and keeps option values, names and server help", async () => {
  const { AdminChannelConfigModal } = localized("AdminChannelConfigModal.tsx", ["/SidePanel"]);
  const edits = [];
  const view = await createAsync(createElement(AdminChannelConfigModal, formProps({ setChannelFormValues: (next) => edits.push(next) })));
  const panel = () => stubs(view, "SidePanel")[0].props;
  const policy = () => hosts(view, "select")[1];
  const options = () => hosts(view, "option").slice(2).map((node) => [node.props.value, text(node)]);
  try {
    assert.deepEqual([panel().title, panel().subtitle], ["Configure Support Room", "Channel"]);
    assert.match(text(view.root), /Bot Token \*.*Dm Policy.*Allow From.*Custom Field/s);
    assert.deepEqual(options(), [["open", "open"], ["allowlist", "allowlist"], ["future_mode", "future_mode"]]);
    speak("de");
    assert.deepEqual([panel().title, panel().subtitle], ["Support Room konfigurieren", "Kanal"]);
    assert.match(text(view.root), /Kanalname.*Webhook-URL.*Kanal aktivieren.*Bot-Token \*.*Server help.*Custom Field/s);
    assert.deepEqual(options(), [["open", "Offen"], ["allowlist", "Nur zugelassene Absender"], ["future_mode", "future_mode"]]);
    assert.equal(policy().props.value, "allowlist");
    assert.equal(text(hosts(view, "option")[1]), "Channel", "a Workspace keeps its own name");
    const placeholders = hosts(view, "input").map((node) => node.props.placeholder).filter(Boolean);
    assert.deepEqual(placeholders, ["Gespeichert. Leer lassen, um den Wert beizubehalten.", "Werte, durch Kommas getrennt"]);
    assert.ok(button(view, "Speichern und anwenden") && button(view, "Abbrechen") && button(view, "JSON anzeigen"));
    assert.equal(edits.length, 0, "changing the language edits nothing");
    act(() => policy().props.onChange({ target: { value: "open" } }));
    assert.equal(edits[0]({}).dm_policy, "open");
  } finally { dispose(view); }
});

test("the catalog's search and both empty states read in German; a template keeps its server text", async () => {
  const { AdminChannelCatalogModal } = localized("AdminChannelCatalogModal.tsx", ["/SidePanel"]);
  const props = (all, found) => ({ open: true, close: noop, availableChannels: all, filteredAvailableChannels: found, search: "",
    setSearch: noop, getChannelIconColor: () => "inherit", renderChannelIcon: () => null, onSelect: noop });
  const view = await createAsync(createElement(AdminChannelCatalogModal, props([CHANNEL], [CHANNEL])));
  const show = (all, found) => act(() => view.update(createElement(AdminChannelCatalogModal, props(all, found))));
  try {
    assert.equal(hosts(view, "input")[0].props["aria-label"], "Search channels");
    speak("de");
    assert.equal(stubs(view, "SidePanel")[0].props.title, "Kanal hinzufügen");
    assert.equal(hosts(view, "input")[0].props["aria-label"], "Kanäle durchsuchen");
    assert.match(text(view.root), /Support Room.*Sent by the server/s);
    show([CHANNEL], []);
    assert.match(text(view.root), /Keine Kanäle entsprechen Ihrer Suche\./);
    show([], []);
    assert.match(text(view.root), /Es sind keine Kanalvorlagen verfügbar\./);
  } finally { dispose(view); }
});

test("actions word their own messages in the current language, pass server errors through and send the same request", async () => {
  const alerts = [];
  const questions = [];
  const errors = [];
  const requests = [];
  let failure = "offline";
  const { adminChannelActions } = localized("adminChannelActions.ts", [], {
    alert: (message) => alerts.push(message), confirm: (message) => { questions.push(message); return false; },
  });
  const actions = (overrides = {}) => adminChannelActions(new Proxy({
    configuringChannel: CHANNEL, channelShowRawJson: false, channelFormValues: { dm_policy: "open" }, channelConfigJson: "{",
    channelFormName: "Support Room", channelFormProjectId: "", channelFormEnabled: true,
    readJson: async (url, init) => { requests.push([url, init.method, init.body]); throw failure; },
    setChannelFormError: (message) => { if (message) errors.push(message); }, ...overrides,
  }, { get: (target, key) => (key in target ? target[key] : noop) }));
  try {
    await actions().reloadChannel(CHANNEL);
    await actions().removeChannel(CHANNEL);
    await actions().saveChannel();
    speak("de");
    await actions().reloadChannel(CHANNEL);
    await actions().removeChannel(CHANNEL);
    await actions().saveChannel();
    assert.deepEqual(alerts, ["Reload failed", "Neuladen fehlgeschlagen"]);
    assert.deepEqual(questions, ['Remove channel "Support Room"?', "Kanal „Support Room“ entfernen?"]);
    assert.deepEqual(errors, ["Failed to save", "Speichern fehlgeschlagen"]);
    assert.deepEqual(requests.slice(2), requests.slice(0, 2));
    failure = new Error("Token rejected");
    await actions().saveChannel();
    assert.equal(errors.at(-1), "Token rejected");
    const sent = requests.length;
    await actions({ channelShowRawJson: true }).saveChannel();
    assert.equal(errors.at(-1), "Die Konfiguration ist kein gültiges JSON.");
    assert.equal(requests.length, sent, "invalid JSON is never sent");
  } finally { speak("en"); }
});

test("known session states are translated and unknown ones stay as sent", async () => {
  const { AdminChannelSessionsTable } = localized("AdminChannelSessionsTable.tsx", ["/DataTable", "/StatusLabel", "/appHelpers"]);
  const view = await createAsync(createElement(AdminChannelSessionsTable,
    { sessions: [], formatRelativeTime: () => "", hasChannels: true, onSetUpChannel: noop }));
  const label = (status) => stubs(view, "DataTable")[0].props.columns.find((column) => column.key === "status").render({ status }).props.label;
  try {
    assert.deepEqual(["active", "new_state", ""].map(label), ["Active", "New state", "Unknown"]);
    speak("de");
    assert.deepEqual(["active", "new_state", ""].map(label), ["Aktiv", "New state", "Unbekannt"]);
  } finally { dispose(view); }
});

test("a channel with no form saves the edited JSON and offers no toggle that can discard it", async () => {
  const { AdminChannelConfigModal } = localized("AdminChannelConfigModal.tsx", ["/SidePanel"]);
  const { adminChannelActions } = localized("adminChannelActions.ts");
  const channel = { ...CHANNEL, config_fields: [] };
  const saved = [];
  const props = formProps({
    channel, configuringChannel: channel, channelConfigJson: '{"mode":"direct"}',
    setChannelFormLoading: noop, setConfiguringChannel: noop, reloadChannelsTab: noop, setChannelFormError: noop,
    readJson: async (_, options) => saved.push(JSON.parse(options.body).config),
  });
  const view = await createAsync(createElement(AdminChannelConfigModal, props));
  try {
    assert.doesNotMatch(text(view.root), /Show raw JSON/);
    await adminChannelActions(props).saveChannel();
    assert.deepEqual(saved, [{ mode: "direct" }]);
  } finally { dispose(view); }
});

test("invalid JSON stays in the editor with a German error when returning to the form", async () => {
  const { AdminChannelConfigModal } = localized("AdminChannelConfigModal.tsx", ["/SidePanel"]);
  const errors = [], edits = [];
  speak("de");
  const props = formProps({
    channelShowRawJson: true, channelConfigJson: '{"unfinished":',
    setChannelFormError: (msg) => errors.push(msg), setChannelShowRawJson: () => edits.push("toggle"),
    setChannelFormValues: () => edits.push("values"),
  });
  const view = await createAsync(createElement(AdminChannelConfigModal, props));
  try {
    act(() => hosts(view, "button").find(node => text(node) === "Formular anzeigen").props.onClick());
    assert.match(errors[0], /kein gültiges JSON/);
    assert.deepEqual(edits, []);
    assert.equal(hosts(view, "textarea")[0].props.value, props.channelConfigJson);
  } finally { dispose(view); }
});

test("built-in channel help follows the selected language and custom descriptions stay intact", () => {
  const { channelHelp } = localized("channelHelp.ts");
  const description = "Only respond to messages that mention the bot";
  assert.equal(channelHelp("en", description), description);
  assert.equal(channelHelp("de", description), "Nur auf Nachrichten antworten, die den Bot erwähnen.");
  assert.equal(channelHelp("de", description + " (custom)"), description + " (custom)");
});

test("preset field labels change without changing field keys or guessing custom names", () => {
  const { fieldLabel } = localized("connectorsTab/connectorFieldGroupsModel.ts");
  assert.equal(fieldLabel("ansible", "ansible_inventory_path"), "Inventory path");
  assert.equal(fieldLabel("ansible", "ansible_inventory_path", "de"), "Inventarpfad");
  assert.equal(fieldLabel("ansible", "ansible_allowed_playbooks", "de"), "Zugelassene Playbooks");
  assert.equal(fieldLabel("custom", "custom_new_key", "de"), fieldLabel("custom", "custom_new_key", "en"));
});
