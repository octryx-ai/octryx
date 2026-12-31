// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/sectionContentStyles.test.mjs
//
// The page content layer: scoped to the area pages, built on tokens, and it hides nothing a person needs.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const CSS = readFileSync(new URL("../../src/styles/chat/section-content.css", import.meta.url), "utf8");
const RULES = CSS.replace(/\/\*[\s\S]*?\*\//g, "");

test("colours come from tokens only, and no rule needs !important", () => {
  // The icon masks carry no visible colour: only their shape is used.
  const painted = RULES.replace(/url\("[^"]*"\)/g, "");
  assert.doesNotMatch(painted, /#[0-9a-f]{3,8}\b|rgba?\(/i);
  assert.doesNotMatch(RULES, /!important/);
  assert.ok(CSS.split("\n").length <= 300);
});

test("tables and tabs are restyled inside area pages, not everywhere", () => {
  for (const [, selector] of RULES.matchAll(/([^{};]+)\{/g)) {
    assert.doesNotMatch(selector.trim(), /^(\.ds-table|\.admin-panel__table|\.ds-segments|table|th|td)\b/, selector.trim());
  }
});

test("nothing is removed from the page: only a closed description is not displayed", () => {
  const hidden = [...RULES.matchAll(/([^{}]+)\{[^{}]*display:\s*none[^{}]*\}/g)].map((match) => match[1].trim());
  assert.deepEqual(hidden, [".page-header__purpose[hidden]"]);
});

test("the eyebrow leaves the picture only where the desktop chrome names the area, and stays readable to assistive tech", () => {
  const desktop = RULES.slice(RULES.indexOf("@media (min-width: 981px)"));
  assert.match(desktop, /\.page-header__eyebrow \{[^}]*clip-path: inset\(50%\)/);
  assert.doesNotMatch(RULES.slice(0, RULES.indexOf("@media (min-width: 981px)")), /page-header__eyebrow/);
});
