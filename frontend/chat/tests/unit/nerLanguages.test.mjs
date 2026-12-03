// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/nerLanguages.test.mjs
//
// Sensitive content handling, person names and places (WP-PRESIDIO P1c): the languages are offered only where the
// instance loaded a model, the kinds act only once a language is chosen, and the cost is said where it is chosen.
import assert from "node:assert/strict";
import { test } from "node:test";

import {
  NER_COST_NOTE, NER_LANGUAGES_FIRST, languagesProblem, nerChoiceProblem, offeredKind, readNer, sameLanguages,
} from "../../src/admin/components/contentSecurity/nerLanguagesModel.ts";
import {
  contentHandlingSaveErrorText, readContentHandling,
} from "../../src/admin/components/contentSecurity/workspaceContentHandlingModel.ts";
import { act, byTestId, change, click, render, server, text, tick } from "./settingsRenderHarness.mjs";

const COMPONENT = "admin/components/contentSecurity/WorkspaceContentHandling.tsx";
const entry = (kind, label, action = "none", isDefault = true) => ({
  kind, label, action, default_action: "none", is_default: isDefault,
  default_actions: [{ surface: "platform", label: "Platform calls", action: "none" }],
  surface_defaults: [], surface_choices: {},
});
const answer = (ner, kinds = []) => ({
  workspace_id: "ws-1", can_edit: true, actions: ["refuse", "mask", "reroute", "mask_reroute", "report"],
  governance_alias: null, governance_aliases: [], fixed: [], ner,
  kinds: [entry("email", "Email addresses"), entry("person_name", "Person names (named-entity recognition)"),
    entry("location", "Places and addresses (named-entity recognition)"), ...kinds],
});

test("the setting reads the instance's models and the Workspace's languages, and tolerates their absence", () => {
  assert.deepEqual(readNer({ installed: ["de", "en", 3, ""], languages: ["de"] }), { installed: ["de", "en"], languages: ["de"] });
  assert.deepEqual(readNer(undefined), { installed: [], languages: [] });
  assert.deepEqual(readContentHandling(answer({ installed: ["de"], languages: [] })).ner, { installed: ["de"], languages: [] });
});

test("without an installed model the kinds are not offered, unless one still acts", () => {
  const none = { installed: [], languages: [] };
  assert.equal(offeredKind({ kind: "person_name", action: "none", isDefault: true }, none), false);
  assert.equal(offeredKind({ kind: "email", action: "mask", isDefault: true }, none), true);
  assert.equal(offeredKind({ kind: "location", action: "mask", isDefault: false }, none), true, "set it back");
  assert.equal(offeredKind({ kind: "person_name", action: "none", isDefault: true }, { installed: ["de"], languages: [] }), true);
});

test("a kind acts only once a language is chosen; no language while one acts is refused", () => {
  const empty = { installed: ["de"], languages: [] };
  assert.equal(nerChoiceProblem("person_name", "mask", empty), NER_LANGUAGES_FIRST);
  assert.equal(nerChoiceProblem("person_name", "default", empty), null);
  assert.equal(nerChoiceProblem("email", "mask", empty), null);
  assert.equal(nerChoiceProblem("location", "refuse", { ...empty, languages: ["de"] }), null);
  assert.match(languagesProblem([], [{ kind: "person_name", action: "mask", isDefault: false }]), /still act/);
  assert.equal(languagesProblem([], [{ kind: "person_name", action: "none", isDefault: true }]), null);
  assert.equal(sameLanguages(["en", "de"], ["de", "en"]), true);
});

test("the server's refusals read as what to do", () => {
  assert.equal(contentHandlingSaveErrorText({ status: 422, code: "content_handling_ner_languages_required" }), NER_LANGUAGES_FIRST);
  assert.match(contentHandlingSaveErrorText({ status: 422, code: "content_handling_ner_language_unavailable" }), /no named-entity model/);
  assert.match(contentHandlingSaveErrorText({ status: 409, code: "content_handling_ner_languages_in_use" }), /default first/);
});

test("rendered without Presidio: no language picker and no named-entity rows", async () => {
  const view = await render(COMPONENT, "WorkspaceContentHandling", server(() => ({ status: 200, body: answer({ installed: [], languages: [] }) })),
    { workspaceId: "ws-1" });
  try {
    assert.deepEqual(byTestId(view, "content-handling-ner"), []);
    assert.deepEqual(byTestId(view, "content-handling-kind-person_name"), []);
    assert.deepEqual(byTestId(view, "content-handling-kind-location"), []);
    assert.equal(byTestId(view, "content-handling-kind-email").length, 1);
  } finally { act(() => view.unmount()); }
});

test("rendered for an admin: only installed languages, the cost note, a kind waits for a language, then saves", async () => {
  const srv = server((call) => (call.method === "PUT" && call.url.endsWith("/ner-languages")
    ? { status: 200, body: { workspace_id: "ws-1", languages: ["de"] } }
    : call.method === "PUT" ? { status: 200, body: entry("person_name", "Person names (named-entity recognition)", "mask", false) }
      : { status: 200, body: answer({ installed: ["de"], languages: [] }) }));
  const view = await render(COMPONENT, "WorkspaceContentHandling", srv, { workspaceId: "ws-1" });
  try {
    assert.equal(byTestId(view, "content-handling-ner-de").length, 1);
    assert.deepEqual(byTestId(view, "content-handling-ner-en"), [], "a model the instance did not load is not offered");
    assert.equal(text(byTestId(view, "content-handling-ner-cost")[0]), NER_COST_NOTE);
    assert.match(NER_COST_NOTE, /40 ms per KB.*not checked for these kinds/);
    await change(view, "content-handling-action-person_name", "mask");
    assert.equal(text(byTestId(view, "content-handling-problem-person_name")[0]), NER_LANGUAGES_FIRST);
    assert.equal(byTestId(view, "content-handling-save-person_name")[0].props.disabled, true);
    assert.equal(byTestId(view, "content-handling-ner-save")[0].props.disabled, true, "nothing changed yet");
    await act(async () => { byTestId(view, "content-handling-ner-de")[0].props.onChange(); });
    await click(view, "content-handling-ner-save");
    await tick();
    const put = srv.calls.find((call) => call.method === "PUT");
    assert.equal(put.url, "/api/v1/workspaces/ws-1/content-handling/ner-languages");
    assert.deepEqual(put.body, { languages: ["de"] });
    assert.equal(text(byTestId(view, "content-handling-ner-message")[0]), "Saved.");
    assert.deepEqual(byTestId(view, "content-handling-problem-person_name"), []);
    await click(view, "content-handling-save-person_name");
    await tick();
    assert.match(text(byTestId(view, "content-handling-kind-person_name")[0]), /Mask/);
  } finally { act(() => view.unmount()); }
});
