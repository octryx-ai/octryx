import path from "node:path";
import { pathToFileURL } from "node:url";
import ts from "typescript";

function importName(node) {
  if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) return node.moduleSpecifier;
  if (ts.isImportTypeNode(node)) return node.argument.literal;
  if (ts.isImportEqualsDeclaration(node) && ts.isExternalModuleReference(node.moduleReference))
    return node.moduleReference.expression;
  if (ts.isCallExpression(node) && (node.expression.kind === ts.SyntaxKind.ImportKeyword ||
      (ts.isIdentifier(node.expression) && node.expression.text === "require"))) return node.arguments[0];
}

const chatContracts = new Set(["chat/moduleApi.ts", "chat/knowledge/index.ts", "chat/workflowRun/index.ts"]);

function privateTarget(from, target) {
  if (from.startsWith("modules/") && target.startsWith("chat/")) return !chatContracts.has(target);
  const [area, ...parts] = target.split("/");
  // Mobile is its own client, so even a top-level file of another surface is private to it.
  const depth = from.startsWith("mobile/") ? 0 : 1;
  if (["admin", "chat", "mobile"].includes(area) && parts.length > depth &&
      !/^(index|api|contracts)\.tsx?$/.test(parts.at(-1))) return true;
  if (target.split("/").some((part) => part.startsWith("_") || part === "internal")) return true;
  return false;
}

function inspect(source, from, resolve, debt) {
  const targets = new Set();
  const line = (pos) => source.getLineAndCharacterOfPosition(pos).line;
  const length = line(Math.max(0, source.text.trimEnd().length - 1)) + 1;
  if (length > 300) debt.push(`file ${from} ${length}`);
  const sizes = new Map();
  function visit(node) {
    if (ts.isFunctionLike(node) && node.body) {
      const size = line(node.end - 1) - line(node.getStart(source)) + 1;
      if (size > 60) {
        const name = (node.name ?? node.parent.name)?.getText(source) ?? "<anonymous>";
        if (!sizes.has(name)) sizes.set(name, []);
        sizes.get(name).push(size);
      }
    }
    const spec = importName(node);
    if (spec && ts.isStringLiteralLike(spec)) {
      const target = resolve(spec.text, source.fileName);
      if (target && target !== from) {
        targets.add(target);
        if (from.split("/")[0] !== target.split("/")[0]) {
          const edge = `private ${from} -> ${target}`;
          if (privateTarget(from, target)) debt.push(edge);
          const bindings = node.importClause?.namedBindings ?? node.exportClause;
          for (const item of bindings?.elements ?? []) {
            const name = (item.propertyName ?? item.name).text;
            if (name.startsWith("_")) debt.push(`${edge}#${name}`);
          }
        }
      }
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
  for (const [name, lengths] of sizes) {
    lengths.sort((a, b) => b - a).forEach((size, i) => {
      debt.push(`function ${from} ${name}#${i + 1} ${size}`);
    });
  }
  return [...targets].sort();
}

export function inventory(root) {
  const config = ts.getParsedCommandLineOfConfigFile(path.join(root, "tsconfig.json"), {}, {
    ...ts.sys, onUnRecoverableConfigFileDiagnostic: (d) => { throw Error(String(d.messageText)); },
  });
  if (config.errors.length) throw Error(String(config.errors[0].messageText));
  const src = path.join(root, "src");
  const relative = (f) => path.relative(src, f).split(path.sep).join("/");
  const files = new Set(config.fileNames.filter((f) => f.startsWith(src + path.sep)));
  if (!files.size) throw Error("No TypeScript sources found");
  const cache = ts.createModuleResolutionCache(root, (s) => s, config.options);
  function resolve(spec, file) {
    const target = ts.resolveModuleName(spec, file, config.options, ts.sys, cache).resolvedModule?.resolvedFileName;
    return files.has(target) ? relative(target) : null;
  }
  const edges = {}, debt = [];
  for (const file of files) {
    const source = ts.createSourceFile(file, ts.sys.readFile(file), ts.ScriptTarget.Latest, true);
    edges[relative(file)] = inspect(source, relative(file), resolve, debt);
  }
  return { edges, debt };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href)
  console.log(JSON.stringify(inventory(process.cwd())));
