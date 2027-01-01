// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/relationshipSourceStyle.test.mjs
// The source link of a relationship is recognizable as a link and readable in both themes, also on a hovered row.
import fs from "node:fs";
import { act, assert, createElement, fact, load, test, TestRenderer } from "./phase20searchSupport.mjs";

const read = (relative) => fs.readFileSync(new URL(`../../src/${relative}`, import.meta.url), "utf8");
const declarations = (css) => Object.fromEntries([...css.matchAll(/--([\w-]+):\s*([^;]+);/g)].map(([, key, value]) => [key, value.trim()]));
const css = read("chat/knowledge/explore/relationship-source.css");
const linkRule = css.match(/\.relationship-source__link \{([^}]*)\}/)[1];

const palette = declarations(read("foundry/palette.css"));
const [dark, light, shared] = read("styles/chat/theme-tokens.css").split('[data-theme="light"]').map(declarations);
const THEMES = { dark: { ...palette, ...dark, ...shared }, light: { ...palette, ...dark, ...light, ...shared } };

function resolve(theme, name) {
  const value = theme[name];
  const alias = value?.match(/^var\(--([\w-]+)\)$/);
  return alias ? resolve(theme, alias[1]) : value;
}
function rgb(theme, name) {
  const value = resolve(theme, name);
  assert.match(value ?? "", /^#[a-f0-9]{6}$/i, `--${name} is a plain colour`);
  return value.match(/[a-f0-9]{2}/gi).map((part) => parseInt(part, 16));
}
function luminance(color) {
  const [r, g, b] = color.map((part) => part / 255).map((c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function contrast(first, second) {
  const [low, high] = [luminance(first), luminance(second)].sort((a, b) => a - b);
  return (high + 0.05) / (low + 0.05);
}

test("only a linked source carries the link style", async () => {
  const { RelationshipSource } = load("chat/knowledge/explore/RelationshipSource.tsx");
  for (const [source_url, expected] of [["https://docs.example.test/guide", 1], [null, 0]]) {
    let view;
    await act(async () => { view = TestRenderer.create(createElement(RelationshipSource, { fact: fact("Billing", "Ledger", { source_url }) })); });
    assert.equal(view.root.findAllByProps({ className: "relationship-source__link" }).length, expected);
    assert.equal(view.root.findAllByType("a").length, expected);
    act(() => view.unmount());
  }
});

test("the source link is underlined", () => {
  assert.match(linkRule, /text-decoration:\s*underline/);
});

for (const [name, theme] of Object.entries(THEMES)) {
  test(`${name}: the source link meets text contrast on plain and hovered rows`, () => {
    const token = linkRule.match(/(?:^|[\s;])color:\s*var\(--([\w-]+)\)/)[1];
    const hover = theme["surface-overlay-hover"].match(/var\(--([\w-]+)\) (\d+)%, transparent/);
    const ink = rgb(theme, hover[1]);
    const share = Number(hover[2]) / 100;
    for (const surface of ["cs-page", "cs-surface", "cs-surface-raised"]) {
      const plain = rgb(theme, surface);
      const hovered = plain.map((part, index) => part * (1 - share) + ink[index] * share);
      for (const [state, background] of [["plain", plain], ["hovered", hovered]]) {
        const ratio = contrast(rgb(theme, token), background);
        assert.ok(ratio >= 4.5, `--${token} on ${state} ${surface}: ${ratio.toFixed(2)}`);
      }
    }
  });
}
