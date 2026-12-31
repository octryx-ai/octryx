import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { inventory } from "../../scripts/moduleBoundaries.mjs";

test("resolve aliases, dynamic imports and re-exports before checking boundaries", (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "module-check-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  for (const scope of ["admin", "chat"]) fs.mkdirSync(path.join(root, "src", scope), { recursive: true });
  fs.writeFileSync(path.join(root, "tsconfig.json"), JSON.stringify({
    compilerOptions: { paths: { "@app/*": ["./src/*"] } }, include: ["src"],
  }));
  fs.writeFileSync(path.join(root, "src/admin/_form.ts"), 'export { x } from "../chat/view";');
  fs.writeFileSync(path.join(root, "src/chat/view.ts"), 'export const x = import("@app/admin/_form");');
  const { edges, debt } = inventory(root);
  assert.deepEqual(edges["chat/view.ts"], ["admin/_form.ts"]);
  assert.deepEqual(edges["admin/_form.ts"], ["chat/view.ts"]);
  assert.ok(debt.includes("private chat/view.ts -> admin/_form.ts"));
});

test("private symbols are tracked individually and shrinking a callback preserves larger allowances", (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "module-check-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  for (const scope of ["admin", "chat"]) fs.mkdirSync(path.join(root, "src", scope), { recursive: true });
  fs.writeFileSync(path.join(root, "tsconfig.json"), JSON.stringify({ include: ["src"] }));
  fs.writeFileSync(path.join(root, "src/chat/api.ts"), "export const _x = 1, _y = 2;");
  const source = path.join(root, "src/admin/a.ts");
  const callback = (n) => "run(() => {\n" + "  f();\n".repeat(n) + "});\n";
  const imports = 'import { _x, _y as y } from "../chat/api";\n';
  fs.writeFileSync(source, imports + callback(68) + callback(98));
  const before = inventory(root).debt;
  assert.ok(before.includes("private admin/a.ts -> chat/api.ts#_y"));
  fs.writeFileSync(source, imports + callback(5) + callback(98));
  const after = inventory(root).debt;
  assert.ok(after.includes("function admin/a.ts <anonymous>#1 100"));
  assert.ok(after.every((item) => before.includes(item)));
});

test("mobile cannot reach top-level files of another surface except its public entry points", (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "module-check-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  for (const scope of ["admin", "chat", "mobile"]) fs.mkdirSync(path.join(root, "src", scope), { recursive: true });
  fs.writeFileSync(path.join(root, "tsconfig.json"), JSON.stringify({ include: ["src"] }));
  for (const file of ["chat/view.ts", "chat/api.ts", "admin/panel.ts", "mobile/own.ts"])
    fs.writeFileSync(path.join(root, "src", file), "export const x = 1;");
  fs.writeFileSync(path.join(root, "src/mobile/page.ts"), [
    'import { x } from "../chat/view";', 'export { x as y } from "../chat/api";',
    'export const lazy = import("../admin/panel");', 'import "./own";',
  ].join("\n"));
  assert.deepEqual(inventory(root).debt.sort(), [
    "private mobile/page.ts -> admin/panel.ts", "private mobile/page.ts -> chat/view.ts",
  ]);
});

test("module contributions use explicit chat contracts, including for dynamic imports", (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "module-contract-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  for (const dir of ["modules", "chat", "chat/knowledge"]) fs.mkdirSync(path.join(root, "src", dir), { recursive: true });
  fs.writeFileSync(path.join(root, "tsconfig.json"), '{"include":["src"]}');
  for (const name of ["chat/moduleApi", "chat/knowledge/index", "chat/view"]) {
    fs.writeFileSync(path.join(root, "src", name + ".ts"), "export const view = 1;");
  }
  fs.writeFileSync(path.join(root, "src/modules/sample.ts"),
    'import "../chat/moduleApi"; import "../chat/knowledge/index"; export const view = import("../chat/view");');
  assert.deepEqual(inventory(root).debt, ["private modules/sample.ts -> chat/view.ts"]);
});
