import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

function luminance(hex) {
  const [r, g, b] = hex.match(/../g).map(value => parseInt(value, 16) / 255)
    .map(c => c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

const palette = readFileSync(new URL("../../src/foundry/palette.css", import.meta.url), "utf8");
const colors = new Map([...palette.matchAll(/(--fdy-[\w-]+): (#[a-f0-9]{6});/gi)].map(([, key, hex]) => [key, hex]));
const css = readFileSync(new URL("../../src/styles/chat/theme-tokens.css", import.meta.url), "utf8")
  .replace(/var\((--fdy-[\w-]+)\)/g, (original, key) => colors.get(key) ?? original);
for (const [i, mode] of ["dark", "light"].entries()) {
  test(mode + " navigation and primary action meet normal text contrast", () => {
    const block = css.split('[data-theme="light"]')[i];
    const values = Object.fromEntries([...block.matchAll(/--([\w-]+): #([a-f0-9]{6});/gi)]
      .map(([, key, color]) => [key, luminance(color)]));
    for (const [fg, bg] of [["cs-ink", "cs-chrome"], ["cs-ink", "bg"], ["cs-on-accent", "cs-accent"],
      ["cs-rail-active-text", "cs-rail-active"]]) {
      const a = values[fg], b = values[bg];
      assert.ok((Math.max(a,b)+0.05)/(Math.min(a,b)+0.05) >= 4.5, fg + " on " + bg);
    }
  });
}
