// Run: node --import ./tests/unit/register-ts.mjs --test "tests/unit/*.test.mjs"
//
// Accessible-control contract for the narrow-viewport chat workspace.
// The harness cannot load `.tsx` (Node type stripping does not transform JSX),
// so the components are asserted from source the same way
// `turnExecutionSummaryContract.test.mjs` asserts the backend builder.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

function source(relativePath) {
  return readFileSync(new URL(relativePath, import.meta.url), "utf8").replace(
    /\r\n/g,
    "\n",
  );
}

const COMPOSER_FOOTER = source(
  "../../src/chat/ComposerFooterControls.tsx",
);
const COMPOSER_SETTINGS = source(
  "../../src/chat/composer/ComposerSettings.tsx",
);
const MESSAGE_ACTIONS = source(
  "../../src/chat/composer/ComposerUtilityActions.tsx",
);
const HEADER_ACTIONS = source(
  "../../src/chat/header/WorkspaceHeaderActions.tsx",
);
const HEADER_MENU = source(
  "../../src/chat/header/WorkspaceHeaderOverflowMenu.tsx",
);

test("the composer settings disclosure is labelled and wired to its panel", () => {
  assert.match(COMPOSER_SETTINGS, /const PANEL_ID = "[^"]+"/);
  assert.match(COMPOSER_SETTINGS, /aria-expanded=\{open\}/);
  assert.match(
    COMPOSER_SETTINGS,
    /aria-controls=\{PANEL_ID\}/,
    "the disclosure trigger does not point at the panel it opens",
  );
  assert.match(
    COMPOSER_SETTINGS,
    /id=\{PANEL_ID\}/,
    "the disclosed panel does not carry the referenced id",
  );
  // A visible text label, not an icon-only control.
  assert.match(COMPOSER_SETTINGS, /\{summary\.place\}/);
  assert.match(COMPOSER_SETTINGS, /\{copy\.settings\}/);
});

test("message actions and send stay outside the composer disclosure", () => {
  const panelStart = COMPOSER_FOOTER.indexOf("<ComposerSettingsPanel");
  const panelEnd = COMPOSER_FOOTER.indexOf("</ComposerSettingsPanel>");
  assert.ok(panelStart > 0 && panelEnd > panelStart, "settings panel not found");
  const toolbar = COMPOSER_FOOTER.slice(
    COMPOSER_FOOTER.indexOf('<div className="composer__toolbar composer__toolbar--primary">'),
    panelStart,
  );
  const disclosedPanel = COMPOSER_FOOTER.slice(panelStart, panelEnd);
  assert.match(toolbar, /\{messageActions\}/);
  assert.match(toolbar, /\{submitButton\}/);
  assert.doesNotMatch(
    disclosedPanel,
    /\{messageActions\}|\{submitButton\}/,
    "the message actions or send/stop were moved behind the disclosure",
  );
  assert.match(disclosedPanel, /\{settings\}/);
  for (const label of ["copy.attach", "copy.mention", "copy.voice"]) {
    assert.ok(MESSAGE_ACTIONS.includes(label), `${label} is not a visible message action`);
  }
});

test("execution state stays reachable without opening the header menu", () => {
  const phoneBranch = HEADER_ACTIONS.slice(
    HEADER_ACTIONS.indexOf('if (layoutMode === "phone") {'),
    HEADER_ACTIONS.indexOf('  return (\n    <div className="workspace__actions">'),
  );
  assert.ok(phoneBranch.length > 0, "phone header branch not found");

  const overflowItems = phoneBranch.slice(
    phoneBranch.indexOf("const overflowItems"),
    phoneBranch.indexOf("return ("),
  );
  assert.doesNotMatch(
    overflowItems,
    /traceAction|errorAction/,
    "trace or action-error was collapsed into the overflow menu",
  );
  assert.match(phoneBranch, /\{errorAction\}\n\s*\{traceAction\(false\)\}/);

  assert.match(HEADER_MENU, /aria-haspopup="menu"/);
  assert.match(HEADER_MENU, /aria-expanded=\{open\}/);
  assert.match(HEADER_MENU, /aria-label=\{trigger\?\.ariaLabel \?\? moreActions\}/);
  assert.match(HEADER_MENU, /role="menuitem"/);
});
