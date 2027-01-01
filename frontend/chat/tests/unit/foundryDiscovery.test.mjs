import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { createSlot } from "../../src/foundry/registry.ts";

const source = new URL("../../src/", import.meta.url);
const read = path => readFileSync(new URL(path, source), "utf8");

test("every built-in findings contribution fits the read-only run slot", async () => {
  const modules = new URL("modules/", source);
  const entries = readdirSync(modules, { withFileTypes: true })
    .filter(folder => folder.isDirectory() && readdirSync(new URL(folder.name + "/", modules)).includes("findings.contribution.ts"));
  const contributions = await Promise.all(entries.map(async folder => {
    const file = new URL(folder.name + "/findings.contribution.ts", modules);
    const { contribution } = await import(file.href);
    assert.deepEqual(contribution.requires, [], folder.name + " requests a capability unavailable on the run payload");
    return contribution;
  }));
  const registry = createSlot({ name: "run.findings", scope: "both", requires: [], contributions });
  for (const surface of ["desktop", "phone"]) {
    for (const workspaceId of ["test", null]) {
      const views = registry.resolve({ surface, workspaceId, capabilities: [] });
      assert.equal(views.filter(view => view.id === "review.findings").length, 1);
    }
  }
});

test("both host palettes have all shared list and form colours in each mode", () => {
  const css = read("foundry/standard-list.css") + read("foundry/standard-form.css");
  const tokens = new Set([...css.matchAll(/var\((--cs-[\w-]+)/g)].map(match => match[1]));
  for (const path of ["mobile/foundry.css", "styles/chat/theme-tokens.css"]) {
    const palettes = read(path).split(/@media \(prefers-color-scheme: light\)|\[data-theme="light"\]/);
    for (const mode of palettes.slice(0, 2)) {
      for (const token of tokens) assert.ok(mode.includes(token + ":"), path + " lacks " + token);
    }
  }
});
