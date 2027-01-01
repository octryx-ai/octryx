// The language foundation: English unless the person chose otherwise, one choice for all tabs, and settings screens
// that change language in place without touching what the person or the platform named.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createElement } from "react";
import { act, box, icon, load, noop, render, text } from "./renderGuardHarness.mjs";

const KEY = "octryx.locale";

function browser(stored = {}, storage = {}) {
  const values = new Map(Object.entries(stored));
  const handlers = new Set();
  const window = {
    localStorage: {
      getItem: (key) => values.get(key) ?? null,
      setItem: (key, value) => { values.set(key, value); },
      ...storage,
    },
    addEventListener: (name, handler) => { if (name === "storage") handlers.add(handler); },
  };
  const document = { documentElement: { lang: "" } };
  return {
    globals: { window, document, navigator: { language: "de-CH", languages: ["de-CH"] } },
    values, handlers, document,
    otherTab: (key) => { for (const handler of handlers) handler({ key }); },
  };
}
const i18n = (page) => load("i18n/index.ts", {}, page.globals);
const choose = (view, value) => act(async () => view.root.findByType("select").props.onChange({ target: { value } }));

test("English is the default whatever the browser's language, also for an unknown stored value", () => {
  for (const stored of [{}, { [KEY]: "fr" }, { [KEY]: "" }]) {
    const page = browser(stored);
    const store = i18n(page);
    store.initLocale();
    assert.equal(store.getLocale(), "en");
    assert.equal(page.document.documentElement.lang, "en");
  }
});

test("an explicit choice is stored, read on the next start and set on the root element", () => {
  const page = browser();
  const store = i18n(page);
  store.setLocale("de");
  assert.equal(page.values.get(KEY), "de");
  assert.equal(page.document.documentElement.lang, "de");
  const next = browser({ [KEY]: "de" });
  const restarted = i18n(next);
  restarted.initLocale();
  assert.equal(restarted.getLocale(), "de");
  assert.equal(next.document.documentElement.lang, "de");
});

test("listeners hear a change once, not a repeated choice, an unknown value or after leaving", () => {
  const page = browser();
  const store = i18n(page);
  let heard = 0;
  const leave = store.subscribeLocale(() => { heard += 1; });
  store.setLocale("de");
  store.setLocale("de");
  store.setLocale("fr");
  assert.equal(heard, 1);
  assert.equal(store.getLocale(), "de");
  assert.equal(page.values.get(KEY), "de");
  leave();
  store.setLocale("en");
  assert.equal(heard, 1);
});

test("without usable storage the choice still works for the open page", () => {
  const refuse = () => { throw new Error("blocked"); };
  const blockedCalls = browser({}, { getItem: refuse, setItem: refuse });
  const blockedAccess = browser();
  Object.defineProperty(blockedAccess.globals.window, "localStorage", { get: refuse });
  for (const page of [blockedCalls, blockedAccess]) {
    const store = i18n(page);
    store.initLocale();
    assert.equal(store.getLocale(), "en");
    store.setLocale("de");
    assert.equal(store.getLocale(), "de");
  }
});

test("a choice in another tab arrives here; a cleared storage returns to English; other keys change nothing", () => {
  const page = browser();
  const store = i18n(page);
  store.initLocale();
  store.initLocale();
  assert.equal(page.handlers.size, 1, "a repeated start adds no second listener");
  page.values.set(KEY, "de");
  page.otherTab("something-else");
  assert.equal(store.getLocale(), "en");
  page.otherTab(KEY);
  assert.equal(store.getLocale(), "de");
  assert.equal(page.document.documentElement.lang, "de");
  page.values.clear();
  page.otherTab(null);
  assert.equal(store.getLocale(), "en");
});

test("without a browser the store loads, starts and answers in English", () => {
  const store = load("i18n/index.ts", {}, { window: undefined, document: undefined });
  store.initLocale();
  assert.equal(store.getLocale(), "en");
  store.setLocale("de");
  assert.equal(store.text(store.getLocale(), "Yes", "Ja"), "Ja");
  assert.equal(store.text("en", "Yes", "Ja"), "Yes");
});

test("numbers and dates follow the language; the time zone is the caller's", () => {
  const store = i18n(browser());
  assert.equal(store.formatLocaleNumber("en", 1234567.5), "1,234,567.5");
  assert.equal(store.formatLocaleNumber("de", 1234567.5), "1.234.567,5");
  assert.equal(store.formatLocaleNumber("en", Number.NaN), "—");
  assert.equal(store.formatLocaleNumber("en", null, {}, "none"), "none");
  const late = "2026-10-07T23:30:00Z";
  assert.equal(store.formatLocaleDateTime("en", late, "UTC"), "7 Oct 2026, 23:30");
  assert.equal(store.formatLocaleDate("en", late, "Europe/Zurich"), "8 Oct 2026");
  assert.match(store.formatLocaleDate("de", late, "Europe/Zurich"), /^8\. Okt\.? 2026$/);
  assert.equal(store.formatLocaleClock("de", late, "Europe/Zurich"), "01:30");
  assert.equal(store.formatLocaleClock("en", "2026-10-07T23:30:00", "UTC"), "23:30", "a zone-less server time is UTC");
  assert.equal(store.formatLocaleDate("en", new Date(late), "UTC"), "7 Oct 2026");
  assert.equal(store.formatLocaleDate("en", "not a time", "UTC"), "—");
  assert.equal(store.formatLocaleDate("en", late, "No/Such_Zone", "?"), "?", "never a time in another zone");
  assert.ok(store.localTimeZone());
});

test("LanguageSelect: a labelled native select that changes the language and its own label", async () => {
  const page = browser();
  const store = i18n(page);
  const { LanguageSelect } = load("i18n/LanguageSelect.tsx", { index: store }, page.globals);
  const view = await render(LanguageSelect, { className: "rail-language" });
  const label = view.root.findByType("label");
  assert.equal(label.props.className, "language-select rail-language");
  assert.equal(label.findAllByType("select").length, 1, "the label names the control it contains");
  assert.equal(text(label.findByType("span")), "Language");
  assert.deepEqual(view.root.findAllByType("option").map(text), ["English", "Deutsch"]);
  await choose(view, "de");
  assert.equal(view.root.findByType("select").props.value, "de");
  assert.equal(text(label.findByType("span")), "Sprache");
  assert.equal(page.values.get(KEY), "de");
  await choose(view, "fr");
  assert.equal(store.getLocale(), "de");
  act(() => view.unmount());
});

test("LanguageSelect keeps a touch-sized control on narrow and touch screens", () => {
  const css = readFileSync(new URL("../../src/i18n/languageSelect.css", import.meta.url), "utf8");
  const touch = css.slice(css.indexOf("@media (max-width: 860px), (pointer: coarse)"));
  assert.match(touch, /min-height: var\(--ds-control-touch\)/);
  assert.match(css, /:focus-visible \{\s*outline: 2px solid var\(--cs-accent\)/);
});

test("Profile: the page changes language in place and keeps the Workspace's name", async () => {
  const page = browser();
  const { ProfilePage } = load("chat/profile/ProfilePage.tsx", {
    index: i18n(page),
    PageHeader: { PageHeader: (p) => createElement("header", null, p.eyebrow, "|", p.title, "|", p.purpose) },
    PersonalEngineCard: { PersonalEngineCard: (p) => createElement("p", null, p.workspaceName) },
    useActiveWorkspace: { useActiveWorkspace: () => ["w1"] },
    LinkedAccountsPanel: { LinkedAccountsPanel: box("accounts") },
  }, page.globals);
  const view = await render(ProfilePage, { projects: [{ id: "w1", name: "Language" }] });
  assert.match(text(view.root.findByType("header")), /^My settings\|Profile\|Your accounts/);
  await choose(view, "de");
  assert.match(text(view.root.findByType("header")), /^Meine Einstellungen\|Profil\|Ihre Konten/);
  assert.equal(text(view.root.findByType("p")), "Language");
  act(() => view.unmount());
});

test("Phone settings: language, sign-out wording and the date change; person and phone names stay", async () => {
  const page = browser();
  const { MorePage } = load("mobile/MorePage.tsx", {
    index: i18n(page), icons: { Icon: icon }, PushSettings: { PushSettings: () => null }, BottomSheet: { BottomSheet: box("sheet") },
  }, page.globals);
  const session = { user: { name: "Ann" }, device: { name: "Phone", login_expires_at: "2026-10-07T12:00:00Z" } };
  const view = await render(MorePage, { session, links: [], onSignOut: noop });
  assert.match(text(view.root), /Phone · signed in until \d{1,2} Oct 2026/);
  await choose(view, "de");
  const german = text(view.root);
  assert.match(german, /^MehrA/);
  assert.match(german, /Ann[\s\S]*Phone · angemeldet bis \d{1,2}\. Okt\.? 2026/);
  assert.match(german, /Dieses Telefon abmelden/);
  act(() => view.unmount());
});

test("both entrypoints start the language before the first render", () => {
  for (const [file, firstRender] of [["main.tsx", "ReactDOM.createRoot("], ["mobile/main.tsx", "createRoot(root)"]]) {
    const source = readFileSync(new URL(`../../src/${file}`, import.meta.url), "utf8");
    const start = source.indexOf("initLocale();");
    assert.ok(start > 0 && start < source.indexOf(firstRender), file);
  }
});
