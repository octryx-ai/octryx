// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/sectionNavigationStyles.test.mjs
//
// The desktop section sidebar (Agents, Knowledge, Work, Operations, Admin): scope, geometry and collapse.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";

const css = fs.readFileSync(new URL("../../src/styles/chat/section-navigation.css", import.meta.url), "utf8")
  .replace(/\/\*[\s\S]*?\*\//g, "");
const DESKTOP = "@media (min-width: 981px) {";
const desktop = css.slice(css.indexOf(DESKTOP) + DESKTOP.length);
const rules = [...desktop.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => ({
  selector: selector.trim().replace(/\s+/g, " "), body,
}));
const withDeclaration = (pattern) => rules.filter((rule) => pattern.test(rule.body));

test("every rule is desktop only and wins by scope, not by !important", () => {
  assert.ok(css.trim().startsWith(DESKTOP));
  assert.doesNotMatch(css, /!important/);
  for (const { selector } of rules) {
    assert.match(selector, /\.work-area|\.admin-panel--/, selector);
    assert.doesNotMatch(selector, /area-rail|page-header|__table|__body|__main|(^|[\s,(])\.sidebar/, selector);
  }
});

test("the sidebar is 236px including its right border, except when collapsed or on the workflow canvas", () => {
  const columns = withDeclaration(/grid-template-columns: 236px minmax\(0, 1fr\)/);
  assert.equal(columns.length, 1);
  assert.match(columns[0].selector, /\.work-area:not\(\.work-area--sidebar-collapsed\)/);
  assert.match(columns[0].selector, /\.admin-panel--area:not\(\.admin-panel--sidebar-collapsed\):not\(:has\(\.aw-page--canvas\)\)/);
  const frame = withDeclaration(/border-right: 1px solid var\(--cs-line\)/);
  assert.equal(frame.length, 1);
  assert.match(frame[0].body, /box-sizing: border-box/);
  assert.match(frame[0].body, /background: var\(--cs-rail\)/);
});

test("group labels are uppercase, the selected row has a slim accent bar, and focus stays visible", () => {
  assert.ok(withDeclaration(/text-transform: uppercase/).some(({ selector }) =>
    selector.includes(".work-area__nav-section") && selector.includes(".admin-panel__tab-group-label")));
  assert.ok(withDeclaration(/background: var\(--cs-accent\)/).some(({ selector }) =>
    selector.includes(".is-active") && selector.includes(".admin-panel__tab--active") && selector.endsWith("::before")));
  assert.ok(withDeclaration(/outline: 2px solid var\(--ds-focus\)/).every(({ selector }) => selector.endsWith(":focus-visible")));
  assert.equal(withDeclaration(/outline: 2px solid var\(--ds-focus\)/).length, 1);
});

test("nothing re-displays an element that the collapsed menu or the canvas hides", () => {
  for (const { selector, body } of withDeclaration(/(^|[\s;])display:/)) {
    assert.match(body, /display: none/, selector);
  }
});
