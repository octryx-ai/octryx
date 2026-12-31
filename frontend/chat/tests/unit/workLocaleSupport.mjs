// Loads Work modules into one shared module cache, so a test switches the language of what it renders.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import TestRenderer from "react-test-renderer";

const require = createRequire(import.meta.url);
const ts = require("typescript");
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

export const { act } = TestRenderer;
export const SRC = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../src");
export const text = (node) => (typeof node === "string" ? node : (node.children || []).map(text).join(""));
export const byTestId = (root, id) => root.findAll((node) => typeof node.type === "string" && node.props["data-testid"] === id);
export const button = (root, label) => root.findAll((node) => node.type === "button" && text(node) === label)[0];
export const plain = (value) => JSON.parse(JSON.stringify(value));

export const item = (overrides = {}) => ({
  id: "wi-1", project_id: "ws-1", source_type: "jira", source_key: "BRD-1", title: "Login fix",
  work_state: "development", sync_state: "unchanged", source_status: "In Progress", assignee: "acc-alex",
  assignee_display: "Jane Doe", priority: "High", labels: [], fix_versions: [], ...overrides,
});

export function workModules(globals = {}, stubs = {}) {
  const cache = new Map();
  const stored = new Map();
  const localStorage = { getItem: (key) => stored.get(key) ?? null, setItem: (key, value) => stored.set(key, value) };
  const loadFile = (file) => {
    if (cache.has(file)) return cache.get(file).exports;
    const { outputText } = ts.transpileModule(fs.readFileSync(file, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    });
    const module = { exports: {} };
    cache.set(file, module);
    vm.runInNewContext(outputText, {
      module, exports: module.exports, console, URL, URLSearchParams, Intl, setTimeout, clearTimeout,
      window: { location: { origin: "http://localhost" }, localStorage }, ...globals,
      require: (name) => {
        if (name.endsWith(".css")) return {};
        const stub = Object.entries(stubs).find(([suffix]) => name.endsWith(suffix));
        if (stub) return stub[1];
        if (!name.startsWith(".")) return require(name);
        const base = path.resolve(path.dirname(file), name);
        return loadFile(fs.existsSync(`${base}.tsx`) ? `${base}.tsx` : `${base}.ts`);
      },
    });
    return module.exports;
  };
  const load = (relative) => loadFile(path.join(SRC, relative));
  const speak = (locale) => act(() => load("i18n/index.ts").setLocale(locale));
  return { load, speak };
}

export function render(element, options) {
  let view;
  act(() => { view = TestRenderer.create(element, options); });
  return view;
}
