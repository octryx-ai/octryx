import { writeComposerPrefill } from "../../../../features/composer/composerPrefill";
import type { EvidenceHit } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { hitSourceUrl } from "../../../../features/workspaceKnowledge/search/searchFacets";
import { text, type Locale } from "../../../../i18n/index";
import { placeText } from "./searchText";

export const MAX_DRAFT_SOURCES = 5;

export function askInChatDraft(query: string, hits: EvidenceHit[], locale: Locale = "en"): string {
  const sources = hits.slice(0, MAX_DRAFT_SOURCES).map((hit, index) => {
    const place = placeText(locale, hit);
    const url = hitSourceUrl(hit);
    return `${index + 1}. ${hit.source_title}${place ? ` (${place})` : ""}${url ? ` — ${url}` : ""}`;
  });
  const question = query.trim();
  const intro = text(locale, "Use these sources from the Knowledge search:", "Diese Quellen aus der Wissenssuche verwenden:");
  return sources.length ? `${question}\n\n${intro}\n${sources.join("\n")}` : question;
}

export function askInChatHref(workspaceId: string): string {
  return `/chat?${new URLSearchParams({ new: "true", project_id: workspaceId }).toString()}`;
}

type DraftStore = Pick<Storage, "getItem" | "setItem" | "removeItem">;

// composerPrefill keys the draft by Workspace, so the composer finds it whatever runtime and mode it boots with.
export function prepareAskInChat(
  workspaceId: string, query: string, hits: EvidenceHit[], store: DraftStore | null, locale: Locale = "en",
): string {
  writeComposerPrefill(store, workspaceId, askInChatDraft(query, hits, locale));
  return askInChatHref(workspaceId);
}
