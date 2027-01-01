// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/knowledgeLinkContrast.test.mjs
//
// Knowledge › Relationships: an entity link stays readable (4.5:1) on every row state in both themes. The colours are
// computed from the stylesheets' own tokens, so a palette or tint change is checked too.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const read = (relative) => readFileSync(new URL(`../../src/${relative}`, import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
const rulesOf = (css) => [...css.replace(/@import[^;]*;/g, "").matchAll(/([^{}]+)\{([^{}]*)\}/g)]
  .map(([, selector, body]) => ({ selector: selector.trim(), body }));

const tokenRules = ["foundry/palette.css", "styles/chat/theme-tokens.css", "styles/chat/ds-tokens.css"].flatMap((file) => rulesOf(read(file)));
const tableRules = rulesOf(read("styles/chat/design-system-table-tabs.css"));
const linkRules = rulesOf(read("chat/knowledge/explore/knowledge-explore.css"));

function tokensOf(theme) {
  const tokens = new Map();
  for (const { selector, body } of tokenRules) {
    if (!selector.includes(":root") && theme !== "light") continue;
    for (const [, name, value] of body.matchAll(/(--[\w-]+):\s*([^;]+);/g)) tokens.set(name, value.trim());
  }
  return tokens;
}

// The token a rule sets for a property, e.g. "--accent".
function tokenIn(rules, selector, property) {
  const rule = rules.find((entry) => entry.selector === selector);
  assert.ok(rule, `no rule ${selector}`);
  const found = rule.body.match(new RegExp(`(?:^|[;\\s])${property}:\\s*var\\((--[\\w-]+)\\)`));
  assert.ok(found, `${selector} sets no ${property} token`);
  return found[1];
}

// [r, g, b, alpha] of a token: a hex colour, another token, or a tint mixed with transparent.
function colorOf(tokens, name) {
  const value = tokens.get(name);
  assert.ok(value, `no token ${name}`);
  if (/^#[\da-f]{6}$/i.test(value)) return [...value.match(/[\da-f]{2}/gi).map((part) => parseInt(part, 16)), 1];
  const tint = value.match(/^color-mix\(in srgb, var\((--[\w-]+)\) (\d+)%, transparent\)$/);
  if (tint) return [...colorOf(tokens, tint[1]).slice(0, 3), Number(tint[2]) / 100];
  const alias = value.match(/^var\((--[\w-]+)/);
  assert.ok(alias, `${name} has an unsupported value: ${value}`);
  return colorOf(tokens, alias[1]);
}

const over = ([r, g, b, alpha], base) => [r, g, b].map((value, index) => value * alpha + base[index] * (1 - alpha));

function luminance(rgb) {
  const [r, g, b] = rgb.map((value) => value / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(first, second) {
  const [light, dark] = [luminance(first), luminance(second)].sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}

const LINK = ".knowledge-explore__link";
const ROW_HOVER_LINK = ".ds-table__row.is-interactive:hover .knowledge-explore__link:not(:hover)";
const hoverTint = tokenIn(tableRules, ".ds-table__row.is-interactive:hover", "background");
const selectedTint = tokenIn(tableRules, ".ds-table__row.is-selected", "background");
const STATES = [
  { state: "resting row", link: tokenIn(linkRules, LINK, "color"), tint: null },
  { state: "selected row", link: tokenIn(linkRules, LINK, "color"), tint: selectedTint },
  { state: "hovered row", link: tokenIn(linkRules, ROW_HOVER_LINK, "color"), tint: hoverTint },
  { state: "hovered link", link: tokenIn(linkRules, `${LINK}:hover`, "color"), tint: hoverTint },
];

for (const theme of ["dark", "light"]) {
  test(`${theme}: an entity link meets 4.5:1 on resting, selected and hovered rows`, () => {
    const tokens = tokensOf(theme);
    for (const surface of ["--cs-surface", "--cs-page"]) {
      const base = colorOf(tokens, surface).slice(0, 3);
      for (const { state, link, tint } of STATES) {
        const background = tint ? over(colorOf(tokens, tint), base) : base;
        const ratio = contrast(colorOf(tokens, link).slice(0, 3), background);
        assert.ok(ratio >= 4.5, `${state} on ${surface}: ${link} has ${ratio.toFixed(2)}:1`);
      }
    }
  });
}
