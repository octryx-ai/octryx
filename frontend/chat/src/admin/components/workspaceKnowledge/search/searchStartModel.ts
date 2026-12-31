// Recent searches are not shown: no server keeps a person's searches.

import type { SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import type { KnowledgeSource } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import {
  sourceName, sourceState, type SourceStateWord, type SourceTone,
} from "../../../../features/workspaceKnowledge/sources/sourceState";

export type StartSource = {
  key: string; name: string; kind: string; state: SourceStateWord; tone: SourceTone; at: number | null; reason: string | null;
};

export const START_SOURCE_LIMIT = 6;
export const SUGGESTION_LIMIT = 6;

export function startSources(connectors: SourceConnector[], schedulingOn = true, now = Date.now()): StartSource[] {
  const rank = (tone: SourceTone) => (tone === "warning" || tone === "danger" ? 0 : 1);
  return connectors
    .map((connector, index) => {
      const state = sourceState(connector, false, schedulingOn, now);
      return { index, row: { key: connector.connector_key, name: sourceName(connector), kind: connector.kind,
        state: state.word, tone: state.tone, at: state.lastSyncAt, reason: state.reason } };
    })
    .sort((a, b) => rank(a.row.tone) - rank(b.row.tone) || a.index - b.index)
    .slice(0, START_SOURCE_LIMIT)
    .map(({ row }) => row);
}

export type DocumentSuggestion = { key: string; title: string; query: string };

const FILE_ENDING = /\.(pdf|docx?|pptx?|xlsx?|md|txt|html?|csv|rtf|odt)$/i;

// Titles from the source listing, which the server already limits to what this reader may see (newest first). Never an
// invented question. A document without a stored version has no passage to find.
export function documentSuggestions(documents: KnowledgeSource[], typed = "", limit = SUGGESTION_LIMIT): DocumentSuggestion[] {
  const needle = typed.trim().toLowerCase();
  const found: DocumentSuggestion[] = [];
  for (const document of documents) {
    if (found.length >= limit) break;
    const title = document.display_title.trim();
    if (!title || document.revision_count < 1 || !title.toLowerCase().includes(needle)) continue;
    if (found.some((entry) => entry.title === title)) continue;
    found.push({ key: document.source_id, title, query: title.replace(FILE_ENDING, "") || title });
  }
  return found;
}
