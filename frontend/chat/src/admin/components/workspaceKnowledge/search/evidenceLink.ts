import { text, type Locale } from "../../../../i18n/index";
import { hitSourceUrl, originKindOf } from "../../../../features/workspaceKnowledge/search/searchFacets";
import { originalContentUrl } from "../../../../features/workspaceKnowledge/workspaceKnowledgeRequest";
import type { EvidenceHit } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { openInText } from "./searchText";

export type EvidenceLink = { href: string; original: boolean };

// The source's own page, else the stored original. A bound hit's original belongs to the other Workspace: no link.
export function evidenceLink(workspaceId: string, hit: EvidenceHit): EvidenceLink | null {
  const url = hitSourceUrl(hit);
  if (url) return { href: url, original: false };
  return !hit.bound && hit.source_id && hit.revision_id
    ? { href: originalContentUrl(workspaceId, hit.source_id, hit.revision_id), original: true } : null;
}

export function evidenceLinkText(locale: Locale, hit: EvidenceHit, link: EvidenceLink): string {
  return link.original ? text(locale, "Open original", "Original öffnen") : openInText(locale, originKindOf(hit));
}
