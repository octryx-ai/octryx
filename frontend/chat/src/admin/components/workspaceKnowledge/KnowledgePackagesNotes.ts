import { useState } from "react";
import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { KnowledgePackage } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import type { KnowledgePackagesState } from "./useKnowledgePackages";

export type PackageNote = (locale: Locale) => string;
type NoteOf = (pkg: KnowledgePackage) => PackageNote | null;

export const packageNotes = {
  researched: (pkg: KnowledgePackage): PackageNote => (locale) => text(locale,
    `The agent proposed ${pkg.documents.length} sources. Review the catalog, then approve.`,
    `Der Agent hat ${pkg.documents.length} Quellen vorgeschlagen. Prüfen Sie den Katalog und geben Sie ihn dann frei.`),
  added: (pkg: KnowledgePackage): PackageNote => (locale) => text(locale,
    `The agent added ${pkg.added ?? 0} new proposals.`, `Der Agent hat ${pkg.added ?? 0} neue Vorschläge hinzugefügt.`),
  trusted: (pattern: string, product: string): PackageNote => (locale) => text(locale,
    `Trusted ${pattern} for ${product} in this workspace.`, `${pattern} gilt in diesem Workspace für ${product} als vertrauenswürdig.`),
  held: (pkg: KnowledgePackage): PackageNote | null => {
    const count = pkg.held_untrusted?.length ?? 0;
    return count ? (locale) => text(locale, `${count} documents wait for their source to be trusted.`,
      `${count} Dokumente warten darauf, dass ihrer Quelle vertraut wird.`) : null;
  },
  ingested: (pkg: KnowledgePackage): PackageNote => (locale) => {
    const ingested = pkg.counts?.ingested ?? 0;
    const failed = pkg.counts?.failed ?? 0;
    const owed = pkg.graph_revisions_owed;
    return text(locale,
      `Ingested ${ingested}, failed ${failed}${owed ? `; ${owed} revisions queued for the graph.` : "."}`,
      `Aufgenommen: ${ingested}, fehlgeschlagen: ${failed}${owed ? `; ${owed} Revisionen für den Graphen eingeplant.` : "."}`);
  },
};

// The state hook keeps a note as text; the note behind it is kept here, so it follows a language change.
export function useLocalizedPackages(state: KnowledgePackagesState, locale: Locale) {
  const [latest, setLatest] = useState<{ stored: string; note: PackageNote } | null>(null);
  const run = (label: string, action: () => Promise<KnowledgePackage>, noteOf?: NoteOf) => state.run(label, action, (pkg) => {
    const note = noteOf?.(pkg);
    if (!note) return "";
    const stored = note("en");
    setLatest({ stored, note });
    return stored;
  });
  const { message } = state;
  const shown = message && !message.error && latest?.stored === message.text ? { ...message, text: latest.note(locale) } : message;
  return { ...state, message: shown, run };
}

export type LocalizedPackages = ReturnType<typeof useLocalizedPackages>;
