import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import test from "node:test";
import ts from "typescript";

// Only page composition can cross surfaces. Reusable code belongs to the owning feature.
const pages = new Set([
  "admin/AdminPanelContainer",
  "chat/knowledge/KnowledgeAreaWorkspace",
  "admin/components/workspaceKnowledge/KnowledgeSearchPanel",
  "admin/components/entityGraph/AdminEntityGraphViews",
]);

test("shared features and clients do not import private surface modules", () => {
  const violations = [];
  for (const file of readdirSync("src", { recursive: true })) {
    if (!/^(chat|features|admin|mobile)\/.*\.(tsx?|css)$/.test(file)) continue;
    const owner = file.split("/")[0];
    const source = readFileSync(join("src", file), "utf8");
    const imports = [];
    function visit(node) {
      const spec = ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword
        ? node.arguments[0] : node.moduleSpecifier;
      if (spec && ts.isStringLiteral(spec)) imports.push(spec.text);
      ts.forEachChild(node, visit);
    }
    if (file.endsWith(".css")) {
      const rules = source.replace(/\/\*[\s\S]*?\*\//g, "");
      for (const match of rules.matchAll(/@import\s+(?:url\(\s*)?["']?([^"')\s;]+)/g)) imports.push(match[1]);
    } else visit(ts.createSourceFile(file, source, ts.ScriptTarget.Latest));
    for (const fileName of imports) {
      if (!fileName.startsWith(".") || /\.(svg|png)$/.test(fileName)) continue;
      const target = join(dirname(file), fileName).replace(/\.tsx?$/, "");
      const area = target.split("/")[0];
      if (owner === area || !["chat", "admin", "mobile"].includes(area)) continue;
      if (owner !== "features" && (pages.has(target) || (owner !== "admin" && area !== "admin"))) continue;
      violations.push(`${file} -> ${target}`);
    }
  }
  assert.deepEqual(violations, []);
});
