import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import test from "node:test";
import ts from "typescript";

for (const folder of ["schemaForm", "restApis"]) {
  test(`${folder} has no circular module imports`, () => {
    const root = resolve("src/admin/components", folder);
    const files = new Set(readdirSync(root).filter((f) => /\.tsx?$/.test(f)).map((f) => resolve(root, f)));
    const seen = new Set();
    function visit(file, stack) {
      assert.ok(!stack.includes(file), [...stack, file].map((f) => f.slice(root.length + 1)).join(" -> "));
      if (seen.has(file)) return;
      seen.add(file);
      const imports = ts.preProcessFile(readFileSync(file, "utf8"), true, true).importedFiles;
      for (const { fileName } of imports) {
        const path = resolve(dirname(file), fileName);
        for (const suffix of ["", ".ts", ".tsx"]) {
          if (files.has(path + suffix)) visit(path + suffix, [...stack, file]);
        }
      }
    }
    for (const file of files) visit(file, []);
  });
}
