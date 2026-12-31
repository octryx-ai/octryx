import { providerFacts } from "../providers/installedFacts";
import { readHelpDocs, type HelpDoc } from "./helpDocs";

const FILES = import.meta.glob("/help/**/*.md", { query: "?raw", import: "default", eager: true }) as Record<string, string>;

export const HELP_DOCS: HelpDoc[] = readHelpDocs(FILES).map((doc) => {
  const additions = providerFacts.map((pack) => pack.presentation?.help?.[`${doc.area}/${doc.page}`]).filter(Boolean);
  return { ...doc, body: [doc.body, ...additions].join("\n\n") };
});
