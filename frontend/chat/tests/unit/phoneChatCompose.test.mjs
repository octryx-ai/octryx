// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phoneChatCompose.test.mjs
//
// The phone's message field stays compact: the secondary choices are folded into one line that names them, stay
// mounted while folded, and never hide the Bypass warning. The active Workspace is named on the switch and in a chat.
import assert from "node:assert/strict";
import { test } from "node:test";
import { jobStateText, knownText } from "../../src/mobile/knownChatText.ts";
import { act, box, icon, load, noop, render, text } from "./renderGuardHarness.mjs";

const byId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
const selectLabels = (root) => root.findAll((node) => node.type === "select").map((node) => node.props["aria-label"]);
const TURN = { model: "co-opus", effort: "high", permissionMode: "" };

function turnBar({ policy = {}, stubs = {} } = {}) {
  return load("mobile/TurnOptionsBar.tsx", {
    icons: { Icon: icon },
    mobileApi: { loadPolicy: async () => policy, loadDeviceModels: async () => ({ profile: "seat", models: [{ id: "co-opus", display_name: "Co Opus" }] }) },
    ...stubs,
  }).TurnOptionsBar;
}
const turnProps = { onChange: noop, projectId: "p1", profile: "seat", deviceId: "dev_a" };

test("a Mac chat's options are folded, name the current choice and keep every field", async () => {
  const view = await render(turnBar(), { ...turnProps, options: TURN, summaryLead: "Own subscription" });
  const fold = view.root.findByType("details");
  assert.ok(!fold.props.open);
  assert.equal(text(byId(view.root, "m-turn-summary")[0]), "Own subscription · Co Opus · High effort · Ask first");
  assert.deepEqual(selectLabels(fold), ["Model", "Effort", "Permission mode"]);
  act(() => view.unmount());
});

test("Bypass is warned about outside the fold", async () => {
  const view = await render(turnBar(), { ...turnProps, options: { ...TURN, permissionMode: "bypassPermissions" } });
  assert.match(text(byId(view.root, "m-turn-summary")[0]), /Bypass$/);
  assert.doesNotMatch(text(view.root.findByType("details")), /without the sandbox/);
  assert.match(text(view.root), /without the sandbox/);
  act(() => view.unmount());
});

test("a mode the role does not allow is corrected while the options are folded", async () => {
  const changes = [];
  const view = await render(turnBar({ policy: { session_modes: ["plan"] } }),
    { ...turnProps, options: TURN, onChange: (patch) => changes.push(patch) });
  assert.equal(JSON.stringify(changes[0]), JSON.stringify({ permissionMode: "plan" }));
  act(() => view.unmount());
});

test("a Server chat's options are folded the same way and follow the language", async () => {
  const store = load("i18n/localeStore.ts");
  const { ServerOptionsBar } = load("mobile/ServerOptionsBar.tsx", {
    icons: { Icon: icon }, localeStore: store,
    mobileApi: { loadWorkspaceChoices: async () => ({ runtimeOptions: [{ value: "m1", label: "Model one" }] }) },
  });
  const view = await render(ServerOptionsBar, { projectId: "p1", options: { runtimeTargetId: "m1", thinkingLevel: "deep" }, onChange: noop });
  assert.equal(text(byId(view.root, "m-turn-summary")[0]), "Model one · Think thoroughly");
  act(() => store.setLocale("de"));
  assert.equal(text(byId(view.root, "m-turn-summary")[0]), "Model one · Gründlich nachdenken");
  assert.deepEqual(selectLabels(view.root), ["Modell", "Nachdenken"]);
  act(() => view.unmount());
});

test("the Server's automatic model follows the language; a model's own label does not", async () => {
  for (const [label, german] of [["Automatic · Model one", "Automatisch · Model one"],
    ["Automatic fallback chain", "Automatische Fallback-Kette"]]) {
    const store = load("i18n/localeStore.ts");
    const { ServerOptionsBar } = load("mobile/ServerOptionsBar.tsx", {
      icons: { Icon: icon }, localeStore: store,
      mobileApi: { loadWorkspaceChoices: async () => ({ runtimeOptions: [{ value: "", label }, { value: "m1", label: "Automatic · named" }] }) },
    });
    const view = await render(ServerOptionsBar, { projectId: "p1", options: { runtimeTargetId: "", thinkingLevel: "deep" }, onChange: noop });
    const models = () => view.root.findAllByType("select")[0].findAllByType("option").map((option) => [option.props.value, text(option)]);
    assert.equal(text(byId(view.root, "m-turn-summary")[0]), `${label} · Think thoroughly`);
    act(() => store.setLocale("de"));
    assert.equal(text(byId(view.root, "m-turn-summary")[0]), `${german} · Gründlich nachdenken`);
    assert.deepEqual(models(), [["", german], ["m1", "Automatic · named"]]);
    act(() => view.unmount());
  }
});

test("a new chat keeps billing among the folded options and says why it cannot start in the chosen language", async () => {
  const store = load("i18n/localeStore.ts");
  const { NewChatSheet } = load("mobile/NewChatSheet.tsx", {
    icons: { Icon: icon }, localeStore: store,
    mobileApi: {
      loadDevices: async () => ({ items: [{ id: "d1", name: "Laptop", connected: false, folders: ["/work/app"], profiles: ["governed"] }] }),
      loadPolicy: async () => ({}), send: noop,
    },
    TurnOptionsBar: { TurnOptionsBar: box("turn-options") },
    useTurnOptions: { useTurnOptions: () => [{ model: "", permissionMode: "", effort: "" }, noop] },
  });
  const view = await render(NewChatSheet, { projects: [{ id: "p1", name: "Alpha" }], initialProjectId: "p1", onClose: noop, onStarted: noop });
  assert.equal(byId(view.root, "turn-options")[0].findAll((node) => node.props.id === "m-billing").length, 1);
  assert.match(text(view.root), /Laptop is offline\./);
  act(() => store.setLocale("de"));
  assert.match(text(view.root), /Laptop ist offline\.[\s\S]*Auf Laptop starten/);
  act(() => view.unmount());
});

test("a chat's head names its Workspace, and nothing when it is not known", async () => {
  const { ChatPageHeader } = load("mobile/ChatPageHeader.tsx", { icons: { Icon: icon } });
  const props = { title: "Fix login", job: null, context: null, compacted: { count: 0, freed: 0 }, route: null, messages: [], onBack: noop };
  const known = await render(ChatPageHeader, { ...props, workspace: "Claims" });
  assert.equal(text(byId(known.root, "m-chat-workspace")[0]), "Workspace: Claims");
  act(() => known.unmount());
  const unknown = await render(ChatPageHeader, props);
  assert.equal(byId(unknown.root, "m-chat-workspace").length, 0);
  act(() => unknown.unmount());
});

test("the Workspace switch names the active Workspace and follows the language", async () => {
  const store = load("i18n/localeStore.ts");
  const { WorkspaceSwitcher } = load("mobile/WorkspaceSwitcher.tsx", {
    BottomSheet: { BottomSheet: box("sheet") }, icons: { Icon: icon }, localeStore: store,
  });
  const props = { workspaces: [{ id: "p1", name: "Alpha" }], onChange: noop };
  const one = await render(WorkspaceSwitcher, { ...props, workspace: "p1" });
  const chip = byId(one.root, "m-workspace-chip")[0];
  assert.match(text(chip), /WorkspaceAlpha$/);
  assert.equal(chip.props["aria-label"], "Workspace: Alpha. Change");
  act(() => one.unmount());
  const all = await render(WorkspaceSwitcher, { ...props, workspace: "" });
  act(() => store.setLocale("de"));
  assert.match(text(byId(all.root, "m-workspace-chip")[0]), /ArbeitsbereichAlle Arbeitsbereiche$/);
  assert.equal(byId(all.root, "m-workspace-chip")[0].props["aria-label"], "Arbeitsbereich: Alle Arbeitsbereiche. Wechseln");
  act(() => all.unmount());
});

test("known sentences are translated, a server's own words are not", () => {
  assert.equal(knownText("en", "The message was not sent."), "The message was not sent.");
  assert.equal(knownText("de", "The message was not sent."), "Die Nachricht wurde nicht gesendet.");
  assert.equal(knownText("de", "device job busy"), "device job busy");
  assert.equal(knownText("de", "Failed: the device was paused"), "Fehlgeschlagen: das Gerät wurde pausiert");
  assert.equal(knownText("de", "Failed: exit code 3"), "Fehlgeschlagen: exit code 3");
  const job = { statusReason: "device_folder_not_accessible", deviceName: "Laptop", folder: "/work/app" };
  assert.match(jobStateText("de", "Not started: cannot read", job), /Laptop darf \/work\/app nicht lesen/);
});
