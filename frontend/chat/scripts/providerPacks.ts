// Build selection of the UI provider packs: OCTRYX_PROVIDERS=all, none or a comma-separated list of provider keys,
// the same value the backend image takes. The registries in src/ import every pack; a build with a selection gets
// registries that import the selected packs only, so the code of the others never enters the bundle.
import { existsSync, readdirSync } from "node:fs";
import { relative, resolve, sep } from "node:path";

export type Registry = { file: string; root: string; entry: string; exportName: string };

export const REGISTRIES: Registry[] = [
  { file: "src/admin/providers/installedSignins.ts", root: "src/admin/providers", entry: "signinFields.ts", exportName: "providerSignins" },
  { file: "src/admin/providers/installedLimits.ts", root: "src/admin/providers", entry: "limits.ts", exportName: "providerLimits" },
  { file: "src/providers/installedBrands.ts", root: "src/providers", entry: "brand.tsx", exportName: "providerBrands" },
  { file: "src/providers/installedFacts.ts", root: "src/providers", entry: "facts.ts", exportName: "providerFacts" },
  { file: "src/admin/providers/installedAccess.ts", root: "src/admin/providers", entry: "access.ts", exportName: "providerAccess" },
  { file: "src/admin/providers/installedModels.ts", root: "src/admin/providers", entry: "model.ts", exportName: "providerModels" },
  { file: "src/admin/providers/installedUi.ts", root: "src/admin/providers", entry: "ui.tsx", exportName: "providerUis" },
  { file: "src/features/providers/installedKnowledge.ts", root: "src/features/providers", entry: "knowledge.ts", exportName: "providerKnowledge" },
  { file: "src/admin/providers/installedKnowledgeUi.ts", root: "src/admin/providers", entry: "knowledgeUi.tsx", exportName: "providerKnowledgeUis" },
  { file: "src/chat/providers/installedChat.ts", root: "src/chat/providers", entry: "chat.tsx", exportName: "providerChat" },
  { file: "src/chat/providers/installedWork.ts", root: "src/chat/providers", entry: "work.tsx", exportName: "providerWork" },
];

export function packKeys(chatRoot: string, { root, entry }: Pick<Registry, "root" | "entry">): string[] {
  const directory = resolve(chatRoot, root);
  return readdirSync(directory, { withFileTypes: true })
    .filter((item) => item.isDirectory() && existsSync(resolve(directory, item.name, entry)))
    .map((item) => item.name)
    .sort();
}

export function knownProviders(chatRoot: string): string[] {
  const root = resolve(chatRoot, "../../backend/app/connector_packs");
  const installed = existsSync(root) ? packKeys(chatRoot, { root, entry: "__init__.py" }) : [];
  return [...new Set([...installed, ...REGISTRIES.flatMap((registry) => packKeys(chatRoot, registry))])].sort();
}

/** The selected keys, or null for all. An unknown or empty key stops the build. */
export function selectProviders(value: string | undefined, known: readonly string[]): string[] | null {
  if (value === undefined || value.trim() === "all") return null;
  if (value.trim() === "none") return [];
  const keys = value.split(",").map((key) => key.trim());
  const unknown = keys.filter((key) => !known.includes(key));
  if (unknown.length) {
    throw new Error(`OCTRYX_PROVIDERS: unknown provider ${unknown.map((key) => JSON.stringify(key)).join(", ")}`);
  }
  return [...new Set(keys)];
}

export function registrySource(chatRoot: string, registry: Registry, selected: readonly string[]): string {
  const keys = packKeys(chatRoot, registry).filter((key) => selected.includes(key));
  const entry = registry.entry.replace(/\.tsx?$/, "");
  return [
    ...keys.map((key, index) => `import pack${index} from "./${key}/${entry}";`),
    `export const ${registry.exportName} = [${keys.map((_, index) => `pack${index}`).join(", ")}];`,
    "",
  ].join("\n");
}

export function providerPacks(chatRoot: string, value: string | undefined) {
  const known = knownProviders(chatRoot);
  const selected = selectProviders(value, known) ?? known;
  const omitted = new Set(known.filter((key) => !selected.includes(key)));
  const roots = [...new Set(REGISTRIES.map(({ root }) => resolve(chatRoot, root)))];
  const registries = new Map(REGISTRIES.map((registry) => [resolve(chatRoot, registry.file), registry]));
  return {
    name: "octryx-provider-packs",
    enforce: "pre" as const,
    load(id: string) {
      if (!id.startsWith(chatRoot)) return null;
      const file = resolve(id.split("?")[0]);
      for (const root of roots) {
        const key = relative(root, file).split(sep)[0];
        if (omitted.has(key)) throw new Error("Import from excluded provider: " + key);
      }
      const registry = registries.get(file);
      return registry ? registrySource(chatRoot, registry, selected) : null;
    },
  };
}
