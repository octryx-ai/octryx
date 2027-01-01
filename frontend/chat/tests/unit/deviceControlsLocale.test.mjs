// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/deviceControlsLocale.test.mjs
//
// The device controls in the message settings follow a language change while they are open. Names of devices, folders,
// profiles and models stay as they are.
import assert from "node:assert/strict";
import { test } from "node:test";

import { POOL_DEVICE_ID, pickModel, runOnLabel, runsOnOwnDevice } from "../../src/features/devices/executionTarget.ts";
import { act, flush, load, noop, render, text } from "./renderGuardHarness.mjs";

const DEVICES = [
  { id: "d1", name: "Mac", os: "macos", connected: true, running_jobs: 1, max_parallel_jobs: 2, profiles: ["governed", "seat"], seat_login: true, folders: ["/src"] },
  { id: "d2", name: "Box", os: "linux", connected: false, last_seen_at: null, profiles: ["governed"], folders: [] },
  { id: "d3", name: "Spare", os: "linux", connected: true, paused: true, profiles: ["governed"], folders: [] },
  { id: "d4", name: "Old", os: "linux", connected: false, needs_login: true, profiles: ["governed"], folders: [] },
  { id: "d5", name: "Free", os: "wsl2", connected: true, profiles: ["governed"], folders: [] },
];
const saved = (extra = {}) => ({ kind: "device", deviceId: "d1", folder: "/src", profile: "governed", model: "", ...extra });

async function open(target, { devices = async () => ({ items: DEVICES }), policy = {} } = {}) {
  const i18n = load("i18n/index.ts");
  const { RunOnControls } = load("chat/devices/RunOnControls.tsx", {
    index: i18n,
    devicesApi: {
      loadMyDevices: devices,
      loadDeviceRunsPolicy: async () => ({ project_id: "p1", enabled: true, allowed_profiles: ["governed", "seat"], seat_allowed: true, ...policy }),
      loadDeviceRunModels: async () => ({ profile: "governed", models: [{ id: "model-a", display_name: "Model A" }] }),
    },
    executionTarget: {
      POOL_DEVICE_ID, SERVER_TARGET: { kind: "server" }, pickModel, runOnLabel, runsOnOwnDevice,
      setExecutionTarget: noop, useExecutionTarget: () => target,
    },
  });
  const view = await render(RunOnControls, { sessionId: "s1", projectId: "p1", workspaceName: "Cedar", composerDisabled: false });
  const all = (match) => view.root.findAll((node) => typeof node.type === "string" && match(node));
  const byClass = (name) => all((node) => String(node.props.className ?? "").split(" ").includes(name));
  await act(async () => all((node) => node.props["aria-haspopup"] === "listbox")[0].props.onClick());
  await flush();
  return {
    all, byClass,
    speak: (locale) => act(async () => i18n.setLocale(locale)),
    pills: () => byClass("composer-pill__display").map(text),
    notes: () => byClass("device-pop-note").map(text),
    close: () => act(() => view.unmount()),
  };
}

test("an open device list and its fields change language in place and keep every name", async () => {
  const view = await open(saved());
  const lines = () => view.all((node) => node.type === "small").map(text);
  const options = () => view.all((node) => node.type === "option").map(text);
  assert.deepEqual(view.pills(), ["Run on: Mac", "/src", "Profile: governed", "Model: device default"]);
  assert.equal(lines()[2], "Linux · offline since never — not selectable");

  await view.speak("de");
  assert.deepEqual(view.pills(), ["Läuft auf: Mac", "/src", "Profil: governed", "Modell: Gerätestandard"]);
  assert.deepEqual(view.byClass("device-pop-label").map(text), ["Plattform", "Eigene Geräte"]);
  assert.deepEqual(lines(), [
    "Plattform-Agent, Konnektoren und Wissen des Arbeitsbereichs — wie bisher",
    "macOS · online · 1 läuft (Limit 2) · seat oder governed",
    "Linux · offline · zuletzt gesehen: nie — nicht auswählbar",
    "Linux · pausiert — nicht auswählbar",
    "Linux · Anmeldung nötig — dort erneut aktivieren (octryx-claude device disable, dann device enable)",
    "Windows (WSL2) · online · bereit · nur governed",
  ]);
  assert.deepEqual(options(), ["/src", "Profil: governed", "Profil: seat (eigenes Abo)", "Modell: Gerätestandard", "Model A"]);
  assert.deepEqual(view.all((node) => node.type === "select").map((node) => node.props["aria-label"]), ["Arbeitsordner", "Profil", "Modell"]);
  assert.equal(view.byClass("device-popover")[0].props["aria-label"], "Wo diese Anfrage läuft");
  assert.equal(text(view.byClass("device-pop-foot")[0]), "Nur eigene Geräte sind aufgeführt.Geräte verwalten →");

  await view.speak("en");
  assert.equal(view.pills()[0], "Run on: Mac");
  view.close();
});

test("the running model keeps its name; only the words around it are translated", async () => {
  const view = await open(saved({ model: "model-a" }));
  await view.speak("de");
  assert.equal(view.pills()[3], "Modell: Model A");
  assert.ok(view.all((node) => node.type === "option").map(text).includes("Model A (aktuell)"));
  view.close();
});

test("the notice that a saved run location is not one's own is German, with its way out", async () => {
  const view = await open(saved({ deviceId: "gone" }));
  assert.match(view.notes().join(" "), /not one of your devices/);
  await view.speak("de");
  assert.equal(view.pills()[0], "Läuft auf: kein eigenes Gerät");
  const [notice] = view.all((node) => node.props["data-testid"] === "device-target-unavailable");
  assert.match(text(notice), /^Der gespeicherte Ausführungsort dieses Chats gehört nicht zu den eigenen Geräten.*Ausführungsort wählen$/);
  view.close();
});

test("why no device can be picked is said in the chosen language", async () => {
  const cases = [
    [{ policy: { enabled: false } }, /für den Arbeitsbereich „Cedar“ ausgeschaltet/],
    [{ policy: { platform_enabled: false } }, /auf dieser Plattform ausgeschaltet/],
    [{ policy: { classification_allows: false } }, /Datenklassifizierung dieses Arbeitsbereichs/],
    [{ devices: async () => ({ items: [] }) }, /Noch kein Gerät ist verbunden/],
    [{ devices: async () => { throw new Error("down"); } }, /konnten nicht geladen werden/],
  ];
  for (const [answers, german] of cases) {
    const view = await open({ kind: "server" }, answers);
    await view.speak("de");
    assert.equal(view.pills()[0], "Läuft auf: Server");
    assert.equal(view.notes().length, 1);
    assert.match(view.notes()[0], german);
    view.close();
  }
});
