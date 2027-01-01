// Shared by the tests of the coding review's recorded change: answers in the server's shape, and a loader that lets the
// real hook run on stubbed requests. Not a test file itself.
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { createRequire } from "node:module";
import { SRC } from "./workCodingSupport.mjs";

const require = createRequire(import.meta.url);
const ts = require("typescript");
const nothing = () => {};

const NO_RUNS = {
  runs: { state: "ready", value: { runs: [], more: false } }, retryRuns: nothing, runId: null, selectRun: nothing,
  repositories: { state: "idle" }, retryRepositories: nothing, repositoryIds: [], toggleRepository: nothing,
  view: { state: "idle" }, reload: nothing, freshness: "unchecked", checkFreshness: nothing,
};
/** For workspace tests that are not about the recorded change: a Work item without a run. */
export const withoutRuns = { "/changes/useRunChanges": { useRunChanges: () => NO_RUNS }, "./transport": {} };

export const BASE = "a".repeat(40);
export const HEAD = "b".repeat(40);
export const line = (kind, text, extra = {}) => ({ kind, old: kind === "added" ? null : 1, new: kind === "removed" ? null : 1, text, truncated: false, ...extra });
export const file = (name, extra = {}) => ({ old_path: name, new_path: name, status: "modified", additions: 1, deletions: 1, withheld: null, truncated: false,
  hunks: [{ old_start: 1, new_start: 1, heading: "", truncated: false, lines: [line("removed", `old ${name}`), line("added", `new ${name}`)] }], ...extra });
export const checkout = (id, files, extra = {}) => ({ repository_id: id, repository: `github:team/${id}`, run_id: "r1", state: "available", reason: null,
  source: "commits", base: BASE, head: HEAD, recorded_head: HEAD, uncertainties: [], files, total_files: files.length, files_truncated: false, ...extra });
export const view = (checkouts, extra = {}) => ({ run_id: "r1", revision: "sha256:1", complete: true, checkouts, ...extra });
export const refusal = (code, status) => Object.assign(new Error("server words"), { code, status });

export function loadWithRequests(entry, stubs, globals = {}) {
  const cache = new Map();
  const loadFile = (full) => {
    if (cache.has(full)) return cache.get(full).exports;
    const output = ts.transpileModule(fs.readFileSync(full, "utf8"), {
      compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, jsx: ts.JsxEmit.ReactJSX, esModuleInterop: true },
    }).outputText;
    const module = { exports: {} };
    cache.set(full, module);
    vm.runInNewContext(output, { module, exports: module.exports, console, Error, AbortController, URLSearchParams, ...globals, require: (name) => {
      if (name.endsWith(".css")) return {};
      const stub = Object.keys(stubs).find((suffix) => name.endsWith(suffix));
      if (stub) return stubs[stub];
      const base = path.resolve(path.dirname(full), name);
      const found = name.startsWith(".") ? [".tsx", ".ts"].find((ext) => fs.existsSync(base + ext)) : null;
      return found ? loadFile(base + found) : require(name);
    } });
    return module.exports;
  };
  return loadFile(path.join(SRC, "chat/coding", entry));
}
