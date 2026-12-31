// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/localePrompts.test.mjs
// The prompt catalog and the shared confirm dialog in German: what is on screen follows a language switch without a
// new request, and names, server messages and wire values stay as sent.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import * as i18n from "../../src/i18n/index.ts";
import { RegistryApiError } from "../../src/admin/components/governedRegistry/registryApi.ts";
import { describePromptRefusal, promptRefusalText } from "../../src/admin/components/promptCatalog/promptRefusals.ts";
import { act, text } from "./settingsRenderHarness.mjs";
import { all, create, createAsync } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { button } from "./adminGuardTreeReaders.mjs";

const localized = (path, mocks = {}) => loadStubbed(path, [], {}, { "/i18n/index": i18n, ...mocks });
const speak = (locale) => act(() => i18n.setLocale(locale));
const dispose = (view) => { act(() => view.unmount()); speak("en"); };
const refusal = (status, code, facts = {}, message = code) =>
  describePromptRefusal(new RegistryApiError(status, code, facts, message));

test("known refusals read in both languages; names and server messages stay as sent", () => {
  const unknown = refusal(422, "prompt_template_unavailable", { reason: "placeholder_unknown", names: ["user_email"] });
  assert.equal(promptRefusalText(unknown, "en"), "The body uses placeholders this key does not declare: user_email.");
  assert.equal(promptRefusalText(unknown, "de"), "Der Text verwendet Platzhalter, die für diesen Schlüssel nicht vorgesehen sind: user_email.");
  const forbidden = refusal(403, "prompt_scope_forbidden", { scope_type: "workspace" });
  assert.match(promptRefusalText(forbidden, "de"), /in diesem Workspace ändern\.$/);
  assert.equal(promptRefusalText(refusal(404, "http_404", {}, "x"), "de"), "Nicht gefunden.");
  assert.equal(promptRefusalText(refusal(503, "http_503", {}, "Request failed (503)"), "de"), "Anfrage fehlgeschlagen (503)");
  assert.equal(promptRefusalText(refusal(503, "http_503", {}, "Database offline"), "de"), "Database offline");
});

test("a notice and a refusal follow a language switch without a reload; the stored reject reason does not", async () => {
  const calls = [];
  const api = {
    get: async () => { calls.push("get"); return { key: "k" }; },
    reject: async (...args) => { calls.push(args); },
    retire: async () => { throw new Error("Offline"); },
  };
  const { usePromptDetail } = localized("admin/components/promptCatalog/usePromptCatalog.ts", { "./promptCatalogApi": { promptCatalogApi: api } });
  let model;
  const Host = () => { model = usePromptDetail("k", () => {}, api); return null; };
  const view = await createAsync(createElement(Host));
  try {
    await act(async () => { await model.reject("a1"); });
    assert.equal(model.notice, "Rejected: the author can write a new draft.");
    const before = calls.length;
    speak("de");
    assert.match(model.notice, /^Abgelehnt: /);
    assert.equal(calls.length, before);
    await act(async () => { await model.reject("a2"); });
    assert.deepEqual(calls.filter(Array.isArray), [["a1", "Rejected in the prompt editor"], ["a2", "Rejected in the prompt editor"]]);
    await act(async () => { await model.retire("v1"); });
    assert.equal(promptRefusalText(model.refusal, "de"), "Offline");
  } finally { dispose(view); }
});

test("version states and sources are translated, an open refusal box too", () => {
  const { PromptVersionsTable } = localized("admin/components/promptCatalog/PromptDetailParts.tsx");
  const { PromptRefusalBox } = localized("admin/components/promptCatalog/PromptRefusalBox.tsx");
  const row = (id, version, state, source) => ({
    template: { scope_type: "workspace", scope_id: "w1" }, version: { id, version, state, source, published_at: null },
  });
  const versions = [row("a", 1, "in_review", "admin"), row("b", 2, "retired", "seed")];
  const view = create(createElement("div", null,
    createElement(PromptVersionsTable, { versions, projectNames: new Map([["w1", "Payments"]]), selectedId: null, onView() {} }),
    createElement(PromptRefusalBox, { refusal: refusal(409, "prompt_version_retired") })));
  const cells = () => all(view, "td").map(text);
  try {
    assert.deepEqual(cells().slice(0, 4), ["Workspace · Payments", "v1", "in review", "admin"]);
    speak("de");
    assert.deepEqual(cells().slice(0, 4), ["Workspace · Payments", "v1", "In Prüfung", "eigener Text"]);
    assert.deepEqual(cells().slice(8, 10), ["Zurückgezogen", "mitgeliefert"]);
    const alert = view.root.find((node) => node.type === "div" && node.props.role === "alert");
    assert.equal(text(alert), "Diese Version ist bereits zurückgezogen.");
    assert.equal(alert.props["data-refusal-code"], "prompt_version_retired");
  } finally { dispose(view); }
});

test("the confirm dialog switches language and keeps the typed name and the caller's words", () => {
  const { ConfirmDialog } = localized("features/confirm/ConfirmDialog.tsx");
  const confirmed = [];
  const props = { title: "Delete Demo?", confirmLabel: "Delete Demo", typeToConfirm: "Demo", onConfirm: (typed) => confirmed.push(typed), onCancel() {} };
  const view = create(createElement(ConfirmDialog, props));
  try {
    assert.match(text(view.root), /Type Demo to confirm/);
    act(() => all(view, "input")[0].props.onChange({ target: { value: "demo" } }));
    speak("de");
    assert.match(text(view.root), /^Delete Demo\?Zur Bestätigung Demo eingeben/);
    assert.equal(all(view, "input")[0].props.value, "demo");
    assert.ok(button(view, "Abbrechen"));
    act(() => button(view, "Delete Demo").props.onClick());
    assert.deepEqual(confirmed, ["demo"]);
    act(() => view.update(createElement(ConfirmDialog, { ...props, busy: true })));
    assert.ok(button(view, "Wird bearbeitet…"));
  } finally { dispose(view); }
});

test("a confirmed action words its missing field, unexplained failure and notice in the chosen language", async () => {
  const { useConfirmAction } = localized("features/confirm/useConfirmAction.tsx");
  let ask;
  let fail = true;
  const Host = () => { const action = useConfirmAction(); ask = action.ask; return createElement("div", null, action.dialog, action.notice); };
  const view = await createAsync(createElement(Host));
  const page = () => text(view.root);
  try {
    act(() => ask({ title: "Stop?", confirmLabel: "Stop", field: { label: "Reason", placeholder: "", required: true },
      run: async () => { if (fail) throw new Error(""); }, done: "Stopped." }));
    assert.match(page(), /Reason \(required\)Enter reason to continue\./);
    speak("de");
    assert.match(page(), /Reason \(erforderlich\)Füllen Sie „Reason“ aus, um fortzufahren\./);
    act(() => all(view, "textarea")[0].props.onChange({ target: { value: "Pause" } }));
    await act(async () => button(view, "Stop").props.onClick());
    assert.match(page(), /Die Aktion ist fehlgeschlagen\./);
    speak("en");
    assert.match(page(), /The action failed\./);
    fail = false;
    await act(async () => button(view, "Stop").props.onClick());
    assert.equal(page(), "Stopped.Dismiss");
    speak("de");
    assert.equal(page(), "Stopped.Schließen");
  } finally { dispose(view); }
});
