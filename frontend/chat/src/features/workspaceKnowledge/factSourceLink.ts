import { safeSourceUrl } from "../evidence/answerSourceLinks";
import type { ChangeFact } from "./workspaceKnowledgeTypes";

export type FactSourceLink = { href: string; captured: boolean };

export const CAPTURED_ORIGINAL_LABEL = "captured original";

const ORIGINAL_ROUTE = /^\/api\/v1\/workspaces\/[^/]+\/knowledge\/sources\/[^/]+\/revisions\/[^/]+\/original$/;

// Only the server knows whether the reader may open the captured file, so a missing address is never rebuilt here.
export function factSourceLink(fact: Pick<ChangeFact, "source_url" | "original_url">, origin: string): FactSourceLink | null {
  const website = safeSourceUrl(fact.source_url?.trim() ?? "", origin);
  if (website) return { href: website, captured: false };
  const original = safeSourceUrl(fact.original_url?.trim() ?? "", origin);
  if (!original) return null;
  const { origin: host, pathname } = new URL(original);
  return host === origin && ORIGINAL_ROUTE.test(pathname) ? { href: original, captured: true } : null;
}
