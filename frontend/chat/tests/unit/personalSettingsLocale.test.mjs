// Personal settings in both languages: every page changes in place, a message that is already open follows the
// language, and names, ids and server messages stay as they are.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { deviceProblemText, deviceServiceText, deviceStatusText, deviceTimeText } from "../../src/chat/devices/devicesText.ts";
import { readDevice, relativeTime } from "../../src/features/devices/devicesModel.ts";
import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const fail = (fields = {}) => async () => { throw Object.assign(new Error(fields.message ?? ""), fields); };
const alertText = (root) => text(root.findByProps({ role: "alert" }));
const button = (root, label) => root.findAllByType("button").find((node) => text(node) === label);
const press = (root, label) => act(async () => { button(root, label).props.onClick(); });
const pageHeader = (p) => createElement("header", null, p.eyebrow, "|", p.title, "|", p.purpose, p.secondary ?? null);

/** Loads a component with its own language store; `speak` switches it like the language select does. */
function open(file, stubs = {}, globals = {}) {
  const store = load("i18n/index.ts");
  return { module: load(file, { index: store, ...stubs }, globals), speak: (locale) => act(async () => { store.setLocale(locale); }) };
}

test("My settings: the section names follow the language and the open page stays open", async () => {
  const written = [];
  const window = { location: { search: "?area=personal&tab=notifications" }, addEventListener: noop, removeEventListener: noop };
  const { module, speak } = open("chat/devices/PersonalSettingsWorkspace.tsx", {
    areaNavigation: { writeAreaTabToUrl: (tab) => written.push(tab) },
    MyNotificationsPage: { MyNotificationsPage: () => createElement("p", null, "notifications page") },
    MyDevicesPage: { MyDevicesPage: () => createElement("p", null, "devices page") },
    ProfilePage: { ProfilePage: () => createElement("p", null, "profile page") },
  }, { window });
  const view = await render(module.PersonalSettingsWorkspace, {});
  const root = view.root;
  const labels = () => root.findAllByType("button").map(text);
  assert.equal(root.findByType("main").props["aria-label"], "My settings");
  assert.deepEqual(labels(), ["Profile", "Devices", "Notifications"]);
  await speak("de");
  assert.equal(root.findByType("main").props["aria-label"], "Meine Einstellungen");
  assert.deepEqual(labels(), ["Profil", "Geräte", "Benachrichtigungen"]);
  assert.match(text(root), /^PersönlichMeine EinstellungenKonto/);
  assert.equal(text(root.findByProps({ "aria-current": "page" })), "Benachrichtigungen");
  assert.equal(text(root.findByType("p")), "notifications page");
  await press(root, "Geräte");
  assert.equal(text(root.findByType("p")), "devices page");
  assert.deepEqual(written, ["notifications", null]);
  act(() => view.unmount());
});

const RULES = { needs_you: true, problem: false, done: true };
const push = (api, support = "ok") => open("mobile/PushSettings.tsx", {
  mobileApi: { deletePush: noop, savePush: noop, ...api },
  mobilePush: { applicationServerKey: (key) => key, pushSupport: () => support },
}, { navigator: {} });

test("phone notifications: switches and an open refusal change language", async () => {
  const { module, speak } = push({
    loadPush: async () => ({ configured: true, subscribed: true, public_key: "k", rules: RULES }),
    savePush: fail({ name: "NotAllowedError" }),
  });
  const view = await render(module.PushSettings, {});
  const root = view.root;
  await act(async () => root.findAllByType("input")[1].props.onChange());
  assert.match(alertText(root), /^Notifications are blocked/);
  await speak("de");
  assert.match(alertText(root), /^Benachrichtigungen sind blockiert/);
  assert.equal(text(root.findByType("h2")), "Benachrichtigungen");
  assert.deepEqual(root.findAllByType("strong").map(text), ["Wartet auf Sie", "Probleme", "Erledigt"]);
  assert.ok(button(root, "Benachrichtigungen ausschalten"));
  assert.deepEqual(root.findAllByType("input").map((node) => node.props.checked), [true, false, true]);
  act(() => view.unmount());
});

test("phone notifications: each reason why they are not on reads in German", async () => {
  const off = { configured: true, subscribed: false, public_key: "k", rules: RULES };
  const cases = [
    [{ loadPush: fail() }, "ok", /konnten nicht geladen werden/],
    [{ loadPush: async () => ({ ...off, configured: false }) }, "ok", /noch nicht eingerichtet/],
    [{ loadPush: async () => off }, "home-screen", /zum Home-Bildschirm/],
    [{ loadPush: async () => off }, "unsupported", /Dieser Browser kann keine/],
    [{ loadPush: async () => off }, "ok", /Benachrichtigungen einschalten$/],
  ];
  for (const [api, support, expected] of cases) {
    const { module, speak } = push(api, support);
    const view = await render(module.PushSettings, {});
    await speak("de");
    assert.match(text(view.root), expected);
    act(() => view.unmount());
  }
});

const LAPTOP = { id: "dev_a", name: "Devices", os: "macos", connected: true, running_jobs: 2, max_parallel_jobs: 4,
  profiles: ["governed"], folders: ["/src"], last_seen_at: null, service_kind: "launchd" };

test("devices: the table and an open refusal change language, the device's own name does not", async () => {
  const { module, speak } = open("chat/devices/MyDevicesPage.tsx", {
    devicesApi: { loadMyDevices: async () => ({ items: [LAPTOP], all_paused: false }), pauseAllDevices: fail({ code: "device_revoked" }) },
    PageHeader: { PageHeader: pageHeader }, MyPhonesSection: { MyPhonesSection: () => null }, DeviceDrawer: { DeviceDrawer: () => null },
  }, { setInterval: () => 1, clearInterval: noop });
  const view = await render(module.MyDevicesPage, {});
  const root = view.root;
  await act(async () => { root.findByProps({ role: "switch" }).props.onClick(); });
  assert.equal(alertText(root), "This device is revoked.");
  await speak("de");
  assert.equal(alertText(root), "Der Zugriff dieses Geräts wurde widerrufen.");
  assert.match(text(root.findByType("header")), /^Meine Einstellungen\|Geräte\|/);
  assert.deepEqual(root.findAllByType("th").map(text), ["Gerät", "Status", "Dienst", "Profile", "Ordner", "Zuletzt gesehen", "Aktionen"]);
  const cells = root.findByType("tbody").findAllByType("td");
  assert.deepEqual(cells.map(text), ["DevicesmacOS · dev_a", "2 Aufträge", "launchd", "governed", "1", "jetzt", "Details"]);
  assert.equal(cells[5].props["data-label"], "Zuletzt gesehen");
  assert.match(text(root.findByType("code")), /^octryx-claude device enable/);
  act(() => view.unmount());
});

test("a device's drawer: facts and actions in German; folders and the command stay", async () => {
  const { module, speak } = open("chat/devices/DeviceDrawer.tsx", {
    devicesApi: { updateDevice: fail(), revokeDevice: fail() },
    SettingsDrawer: { SettingsDrawer: (p) => createElement("aside", null, p.eyebrow, "|", p.title, p.children, p.footer) },
  });
  const view = await render(module.DeviceDrawer, { device: readDevice({ ...LAPTOP, connected: false }), onClose: noop, onChanged: noop, onRevoked: noop });
  const root = view.root;
  assert.match(text(root), /only possible on the device \(octryx-claude device folders add\), so a stolen/);
  await speak("de");
  assert.match(text(root), /^Mein Gerät\|Devices/);
  assert.match(text(root), /offline · zuletzt gesehen: nie/);
  assert.match(text(root), /auf dem Gerät \(octryx-claude device folders add\), damit/);
  await act(async () => { root.findByProps({ "aria-label": "/src entfernen" }).props.onClick(); });
  assert.match(alertText(root), /^Die Änderung konnte nicht gespeichert werden/);
  await press(root, "Gerätezugriff widerrufen");
  assert.ok(button(root, "Jetzt widerrufen") && button(root, "Abbrechen"));
  act(() => view.unmount());
});

test("phones: dates and a failed revoke follow the language", async () => {
  const { module, speak } = open("chat/devices/MyPhonesSection.tsx", { devicesApi: {
    loadMyPhones: async () => ({ items: [{ id: "p1", name: "Phone", created_at: "2026-10-07T12:00:00Z", last_seen_at: null,
      login_expires_at: "2026-11-07T12:00:00Z", this_device: true }] }),
    revokePhone: fail(),
  } });
  const view = await render(module.MyPhonesSection, {});
  const root = view.root;
  const cells = () => root.findAllByType("td").map(text);
  assert.match(cells()[1], /^\d{1,2} Oct 2026$/);
  await press(root, "Revoke");
  assert.match(alertText(root), /^The phone was not revoked/);
  await speak("de");
  assert.match(alertText(root), /nicht widerrufen/);
  assert.equal(cells()[0], "Phone (dieses Telefon)");
  assert.match(cells()[1], /^\d{1,2}\. Okt\.? 2026$/);
  assert.equal(cells()[2], "nie");
  act(() => view.unmount());
});

test("device words: German states mirror the shared English ones", () => {
  const read = (fields) => readDevice({ ...LAPTOP, running_jobs: 0, ...fields });
  for (const [fields, english, german] of [
    [{ paused: true }, "Paused", "Pausiert"], [{ connected: false, needs_login: true }, "Needs login", "Anmeldung nötig"],
    [{ connected: false }, "Offline", "Offline"], [{ running_jobs: 1 }, "1 job", "1 Auftrag"], [{}, "Online", "Online"],
  ]) {
    assert.equal(deviceStatusText("en", read(fields)), english);
    assert.equal(deviceStatusText("de", read(fields)), german);
  }
  assert.equal(deviceServiceText("de", null), "nicht installiert");
  assert.equal(deviceServiceText("de", "launchd"), "launchd");
  assert.match(deviceProblemText("de", { error: { code: "internal", message: "Traceback" } }), /^Die Änderung konnte nicht/);
  const now = Date.parse("2026-10-07T12:00:00Z");
  for (const [iso, german] of [["2026-10-07T12:00:30Z", "gerade eben"], ["2026-10-07T11:55:00", "vor 5 Min."],
    ["2026-10-07T09:00:00", "vor 3 Std."], ["2026-10-06T12:00:00Z", "vor 1 Tag"], ["2026-10-04T12:00:00Z", "vor 3 Tagen"],
    ["not a time", "unbekannt"]]) {
    assert.equal(deviceTimeText("de", iso, now), german);
    assert.equal(deviceTimeText("en", iso, now), relativeTime(iso, now));
  }
  assert.match(deviceTimeText("de", "2026-09-01T12:00:00Z", now), /2026/);
});
