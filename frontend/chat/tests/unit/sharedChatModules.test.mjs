// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/sharedChatModules.test.mjs
//
// The phone app and the web chat share the answer renderer and the send payload through src/features, and the code
// blocks of an answer keep their shapes: inline, copyable plain text and highlighted code with a fallback.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";
import vm from "node:vm";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";
import ts from "typescript";
import { inventory } from "../../scripts/moduleBoundaries.mjs";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;
const ROOT = fileURLToPath(new URL("../..", import.meta.url));
const MARKDOWN = resolve(ROOT, "src/features/markdown");
const boundaries = inventory(ROOT);
const nodeRequire = createRequire(import.meta.url);

test("mobile reaches the renderer and the send payload through their features", () => {
  const { edges, debt } = boundaries;
  const shared = ["features/markdown/MarkdownRenderer.tsx", "features/composer/chatSendPayload.ts"];
  assert.ok(edges["mobile/ChatPage.tsx"].includes(shared[0]));
  assert.ok(edges["mobile/liveMessageView.tsx"].includes(shared[0]));
  assert.ok(edges["mobile/chatPageSubmit.ts"].includes(shared[1]));
  assert.ok(edges["mobile/newChatStart.ts"].includes(shared[1]));
  assert.deepEqual(debt.filter((item) => /^private mobile\/.*(MarkdownRenderer|chatSendPayload)/.test(item)), []);
  assert.deepEqual(debt.filter((item) => /^\w+ features\/(markdown|composer)\//.test(item)), []);

  const seen = new Set();
  const reach = (file) => (edges[file] ?? []).forEach((next) => {
    if (seen.has(next)) return;
    seen.add(next);
    reach(next);
  });
  shared.forEach(reach);
  assert.deepEqual([...seen].filter((file) => /^(chat|admin|mobile)\//.test(file) || shared.includes(file)), []);
});

test("the entity graph panel stays within the function limit", () => {
  assert.deepEqual(boundaries.debt.filter((item) => item.startsWith("function admin/components/entityGraph/AdminEntityGraphPanel.tsx")), []);
});

function load(file, context) {
  const module = { exports: {} };
  const { outputText } = ts.transpileModule(readFileSync(file, "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX },
  });
  vm.runInNewContext(outputText, { module, exports: module.exports, ...context, require: (name) => {
    if (name.endsWith("codeHighlighterRuntime")) return { loadCodeHighlighterRuntime: context.loadRuntime };
    if (!name.startsWith(".")) return nodeRequire(name);
    const base = resolve(dirname(file), name);
    return context.cache[base] ??= load([".ts", ".tsx"].map((ext) => base + ext).find(existsSync), context);
  } });
  return module.exports;
}

async function codeBlock(props, { insidePre = true, runtime } = {}) {
  const copied = [];
  const context = { cache: {}, loadRuntime: () => (runtime ? Promise.resolve(runtime) : new Promise(() => {})),
    navigator: { clipboard: { writeText: async (value) => { copied.push(value); } } }, window: { setTimeout: () => 0 } };
  const { CodeBlock } = load(resolve(MARKDOWN, "MarkdownCodeBlock.tsx"), context);
  const { InsidePreContext } = context.cache[resolve(MARKDOWN, "insidePreContext")];
  let view;
  await act(async () => {
    view = TestRenderer.create(createElement(InsidePreContext.Provider, { value: insidePre },
      createElement(CodeBlock, { theme: "light", ...props })));
  });
  return { view, copied };
}

const SOURCE = "const total = items.reduce((sum, item) => sum + item.price, 0);\nconsole.log(total);";

test("code outside a pre is inline", async () => {
  const { view } = await codeBlock({ children: "npm test" }, { insidePre: false });
  assert.equal(view.toJSON().type, "code");
  assert.deepEqual(view.toJSON().children, ["npm test"]);
});

test("a highlighted block falls back until the highlighter loaded, then uses the theme", async () => {
  const waiting = await codeBlock({ className: "language-typescript", children: `${SOURCE}\n` });
  assert.equal(waiting.view.root.findByProps({ className: "message-code-block__fallback" }).children[0], SOURCE);

  const runtime = { SyntaxHighlighter: (props) => createElement("section", { style: props.style, lang: props.language }, props.children),
    oneLight: { color: "light" }, oneDark: { color: "dark" } };
  const { view, copied } = await codeBlock({ className: "language-typescript", children: `${SOURCE}\n` }, { runtime });
  const block = view.root.findByType("section");
  assert.equal(block.props.lang, "typescript");
  assert.deepEqual(block.props.style, runtime.oneLight);
  const copy = view.root.findByType("button");
  await act(async () => copy.props.onClick());
  assert.deepEqual(copied, [SOURCE]);
  assert.deepEqual(copy.children, ["Copied"]);
});

test("the highlighter registers every language name and alias with its grammar, once", async () => {
  const registered = [];
  const stub = (name) => {
    const id = name.split("/").at(-1);
    if (id === "prism-light") return { default: { registerLanguage: (alias, grammar) => registered.push(`${alias}:${grammar}`) } };
    return id === "prism" ? { oneDark: "dark", oneLight: "light" } : { __esModule: true, default: id };
  };
  const module = { exports: {} };
  const { outputText } = ts.transpileModule(readFileSync(resolve(MARKDOWN, "codeHighlighterRuntime.ts"), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS },
  });
  vm.runInNewContext(outputText, { module, exports: module.exports, require: stub });
  const { loadCodeHighlighterRuntime } = module.exports;
  assert.equal(loadCodeHighlighterRuntime(), loadCodeHighlighterRuntime());
  const { oneDark, oneLight } = await loadCodeHighlighterRuntime();
  assert.deepEqual([oneDark, oneLight], ["dark", "light"]);
  assert.deepEqual(registered, ["bash:bash", "shell:bash", "sh:bash", "css:css", "diff:diff", "docker:docker", "dockerfile:docker",
    "go:go", "graphql:graphql", "java:java", "javascript:javascript", "js:javascript", "jsx:jsx", "json:json", "kotlin:kotlin",
    "markdown:markdown", "md:markdown", "powershell:powershell", "ps1:powershell", "python:python", "py:python", "rust:rust",
    "rs:rust", "sql:sql", "tsx:tsx", "typescript:typescript", "ts:typescript", "xml:xml-doc", "html:xml-doc", "svg:xml-doc",
    "yaml:yaml", "yml:yaml"]);
});
