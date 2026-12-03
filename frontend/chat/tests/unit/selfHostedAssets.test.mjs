// Run: node --test tests/unit/selfHostedAssets.test.mjs
//
// The web and phone UI load fonts, styles and scripts from the Octryx server only, never from a third-party host.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const CHAT_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const BUILD_ROOT = path.resolve(CHAT_ROOT, "../../backend/app/web/static/chat");
const FONTS_CSS = "/admin/static/chat/fonts/fonts.css";
const PAGES = ["index.html", "m/index.html", "diagram-preview.html"];
const EXTERNAL_IN_HTML = /<(?:link|script)\b[^>]*\b(?:href|src)\s*=\s*["']?(?:https?:)?\/\/[^"'\s>]+/gi;
const EXTERNAL_IN_CSS = /(?:@import\s+(?:url\(\s*)?|url\(\s*)["']?(?:https?:)?\/\/[^"')\s]+/gi;

function filesUnder(root, pattern) {
  if (!fs.existsSync(root)) return [];
  return fs.readdirSync(root, { recursive: true })
    .filter((name) => pattern.test(name) && !name.split(path.sep).includes("node_modules"))
    .map((name) => path.join(root, name));
}

function externalReferences(file) {
  const content = fs.readFileSync(file, "utf8");
  const pattern = file.endsWith(".css") ? EXTERNAL_IN_CSS : EXTERNAL_IN_HTML;
  return [...content.matchAll(pattern)].map((match) => `${path.relative(CHAT_ROOT, file)}: ${match[0]}`);
}

test("the UI pages link the self-hosted fonts and nothing from another host", () => {
  for (const page of PAGES.slice(0, 2)) {
    assert.ok(fs.readFileSync(path.join(CHAT_ROOT, page), "utf8").includes(`href="${FONTS_CSS}"`), page);
  }
  const files = [
    ...PAGES.map((page) => path.join(CHAT_ROOT, page)),
    ...filesUnder(path.join(CHAT_ROOT, "public"), /\.(css|html)$/),
    ...filesUnder(path.join(CHAT_ROOT, "src"), /\.css$/),
  ];
  assert.deepEqual(files.flatMap(externalReferences), []);
});

test("every font the stylesheet names ships beside it under an open font licence", () => {
  const fontsDir = path.join(CHAT_ROOT, "public/fonts");
  const css = fs.readFileSync(path.join(fontsDir, "fonts.css"), "utf8");
  const sources = [...css.matchAll(/url\("\.\/([^"]+)"\)/g)].map((match) => match[1]);
  assert.equal(sources.length, (css.match(/@font-face/g) || []).length);
  for (const source of sources) assert.ok(fs.existsSync(path.join(fontsDir, source)), source);
  for (const family of ["Inter", "IBM Plex Mono"]) {
    assert.match(css, new RegExp(`font-family: "${family}"`));
    const licence = fs.readFileSync(path.join(fontsDir, `LICENSE-${family.replaceAll(" ", "-")}.txt`), "utf8");
    assert.match(licence, /SIL Open Font License, Version 1\.1/);
  }
});

test("a built UI references no third-party host", (context) => {
  const built = filesUnder(BUILD_ROOT, /\.(css|html)$/);
  if (!built.length) return context.skip("no build output");
  assert.deepEqual(built.flatMap(externalReferences), []);
  // Other gate steps leave files here before `npm run build`; only a build of this tree links the fonts.
  const index = path.join(BUILD_ROOT, "index.html");
  if (fs.existsSync(index) && fs.readFileSync(index, "utf8").includes(`href="${FONTS_CSS}"`)) {
    assert.ok(fs.existsSync(path.join(BUILD_ROOT, "fonts/fonts.css")));
  }
});
