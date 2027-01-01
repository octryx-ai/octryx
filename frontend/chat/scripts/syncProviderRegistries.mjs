// Vite discovers packages directly. Keep the typed, static imports used by tsc and Node tests in sync.
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { REGISTRIES, packKeys, registrySource } from "./providerPacks.ts";

export function typedRegistry(root, registry, previous) {
  const typeImport = previous.match(/^import type .+;$/m)?.[0];
  const declaration = previous.match(/^export const \w+: \w+\[\] = /m)?.[0];
  if (!typeImport || !declaration?.startsWith(`export const ${registry.exportName}:`)) {
    throw new Error(`Missing registry type in ${registry.file}`);
  }
  const body = registrySource(root, registry, packKeys(root, registry))
    .replace(`export const ${registry.exportName} = `, declaration);
  return `${typeImport}\n${body}`;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const root = fileURLToPath(new URL("../", import.meta.url));
  for (const registry of REGISTRIES) {
    const file = resolve(root, registry.file);
    const previous = readFileSync(file, "utf8");
    const current = [...previous.matchAll(/^import (?!type).* from "\.\/([^/]+)\//gm)].map((match) => match[1]);
    if (JSON.stringify(current.sort()) === JSON.stringify(packKeys(root, registry))) continue;
    writeFileSync(file, typedRegistry(root, registry, previous));
  }
}
