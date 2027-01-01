import assert from "node:assert/strict";
import { test } from "node:test";
import { createElement } from "react";
import { act, byTestId } from "./settingsRenderHarness.mjs";
import { createAsync, noop } from "./adminGuardRenderers.mjs";
import { loadStubbed } from "./adminGuardStubLoader.mjs";
import { documentErrorText } from "../../src/chat/knowledge/document/documentErrorText.ts";
import { ORIGINAL_ERROR_TEXT } from "../../src/chat/knowledge/document/documentViewModel.ts";
import { adminLabel } from "../../src/features/navigation/adminLabels.ts";

test("document errors are localized at render time, including inaccessible versions", () => {
  for (const [code, message] of Object.entries(ORIGINAL_ERROR_TEXT)) {
    assert.equal(documentErrorText("en", { code, message }), message);
    assert.notEqual(documentErrorText("de", { code, message }), documentErrorText("de", { code: null, message }));
  }
});

test("registered labels change language and unknown labels stay untouched", () => {
  assert.equal(adminLabel("de", "Access check"), "Zugriff prüfen");
  assert.equal(adminLabel("en", "Access check"), "Access check");
  assert.equal(adminLabel("de", "constructor"), "constructor");
});

test("an open panel updates its accessible name without changing the title", async () => {
  const language = loadStubbed("i18n/index.ts", []);
  const { SidePanel } = loadStubbed("layout/SidePanel.ts", [], {}, { "/i18n/index": language });
  const view = await createAsync(createElement(SidePanel, { title: "API", onClose: noop, pageHref: "/chat" }));
  const label = () => byTestId(view, "side-panel-close")[0].props["aria-label"];
  assert.equal(label(), "Close API");
  act(() => language.setLocale("de"));
  assert.equal(label(), "API schliessen");
  act(() => view.unmount());
});
