import type { ChangeFact, EvidenceHit } from "./workspaceKnowledgeTypes";

export const DEFAULT_SEARCH_MODE = "hybrid";

export type SearchScope = { mode: string; products: string[]; version: string | null };

const METHOD_TEXT: Record<string, string> = {
  hybrid: "Keywords and meaning", lexical: "Keywords only", vector: "Meaning only",
};

export function searchScopeText(scope: SearchScope): string {
  const products = scope.products.length
    ? `${scope.products.join(", ")}${scope.version ? ` ${scope.version}` : ""}` : "All products";
  return ["This workspace and knowledge shared with it", products, METHOD_TEXT[scope.mode] ?? scope.mode].join(" · ");
}

const FOUND_BY_TEXT: Record<string, string> = { lexical: "keywords", vector: "similar meaning", graph: "relationships" };

export function matchReason(hit: Pick<EvidenceHit, "found_by" | "text">, terms: string[]): string {
  const methods = (hit.found_by ?? []).map((method) => FOUND_BY_TEXT[method] ?? method.replace(/[_-]+/g, " "));
  if (!methods.length) return "";
  const passage = hit.text.toLowerCase();
  const words = terms.filter((term) => passage.includes(term)).slice(0, 4).map((term) => `“${term}”`);
  return `Found by ${[...new Set(methods)].join(" and ")}${words.length ? `; contains ${words.join(", ")}` : ""}`;
}

export type EntityLookup = { product: string; version: string };

// The relationships API needs one product and version: the chosen scope, else the best hit that names both.
export function entityLookupScope(scope: SearchScope | null, hits: Pick<EvidenceHit, "products" | "version">[]): EntityLookup | null {
  const chosen = scope?.products ?? [];
  if (chosen.length && scope?.version) return { product: chosen[0], version: scope.version };
  for (const hit of hits) {
    const product = hit.products.find((name) => !chosen.length || chosen.includes(name.toLowerCase()));
    if (product && hit.version) return { product, version: hit.version };
  }
  return null;
}

export type RelatedEntity = { name: string; fact: ChangeFact };

export function relatedEntities(facts: ChangeFact[]): RelatedEntity[] {
  const found = new Map<string, RelatedEntity>();
  for (const fact of facts) {
    if (!fact.citation?.trim() && !fact.source_url?.trim()) continue;
    for (const raw of [fact.subject, fact.object]) {
      const name = (raw ?? "").trim();
      if (name && !found.has(name.toLowerCase())) found.set(name.toLowerCase(), { name, fact });
    }
  }
  return [...found.values()];
}

export function exploreEntityHref(href: string, workspaceId: string, entity: string): string {
  const url = new URL(href);
  for (const key of Array.from(url.searchParams.keys())) if (key === "q" || key.startsWith("explore_")) url.searchParams.delete(key);
  url.searchParams.set("area", "knowledge");
  url.searchParams.set("tab", "knowledgeRelationships");
  url.searchParams.set("workspace_id", workspaceId);
  url.searchParams.set("explore_entity", entity);
  return url.toString();
}

export function searchHint(emptyWorkspace: boolean): string {
  return emptyWorkspace
    ? "No documents yet; search also covers knowledge shared with this workspace."
    : "Ask in any language; every passage links to its source.";
}

// A version counts only with products: the request drops a version without them.
export function activeOptionCount(options: { mode: string; products: string; version: string }): number {
  const products = options.products.trim().length > 0;
  return Number(options.mode !== DEFAULT_SEARCH_MODE) + Number(products) + Number(products && options.version.trim().length > 0);
}

export function optionsLabel(active: number): string {
  return active ? `Options (${active} active)` : "Options";
}

export function resultCountLabel(count: number, query: string): string {
  const subject = count === 0 ? "No source passages" : count === 1 ? "1 source passage" : `${count} source passages`;
  return `${subject} for “${query}”`;
}

// Only likely-long passages are clamped, so the clamp never hides text without offering "Show full passage".
export const PASSAGE_CLAMP_CHARS = 220;
export const PASSAGE_CLAMP_LINES = 3;

export function passageNeedsExpand(text: string): boolean {
  const passage = text.trim();
  return passage.length > PASSAGE_CLAMP_CHARS || passage.split("\n").length > PASSAGE_CLAMP_LINES;
}

export function hitMetaLine(hit: Pick<EvidenceHit, "products" | "version" | "bound" | "workspace">): string {
  const parts: string[] = [];
  if (hit.bound) parts.push(`Shared from ${hit.workspace || "another workspace"}`);
  if (hit.products.length) parts.push(hit.products.join(", "));
  if (hit.products.length && hit.version) parts.push(hit.version);
  return parts.join(" · ");
}

export type AvailabilityRow = { key: string; label: string; state: string; ok: boolean };

const MODE_LABELS: Record<string, string> = {
  lexical: "Keyword search", vector: "Meaning search", graph: "Graph search", rerank: "Reranking",
};
const STATE_LABELS: Record<string, string> = {
  ok: "Available", needs_configuration: "Needs configuration", denied: "Denied",
  unavailable: "Unavailable", contract_violation: "Contract violation", invalid_request: "Invalid request",
};

function humanize(code: string): string {
  const words = code.replace(/[_-]+/g, " ").trim();
  return words ? words[0].toUpperCase() + words.slice(1) : code;
}

export function availabilityRows(states: Record<string, string> | null | undefined): AvailabilityRow[] {
  return Object.entries(states ?? {}).map(([key, state]) => ({
    key,
    label: MODE_LABELS[key] ?? humanize(key),
    state: STATE_LABELS[state] ?? humanize(String(state)),
    ok: state === "ok",
  }));
}

export function availabilitySummary(rows: AvailabilityRow[]): string {
  const available = rows.filter((row) => row.ok).length;
  if (rows.length === 1) return rows[0].ok ? "available" : rows[0].state.toLowerCase();
  return available === rows.length ? `all ${rows.length} available` : `${available} of ${rows.length} available`;
}

export const SEARCH_MODES: { value: string; label: string }[] = [
  { value: "hybrid", label: "Hybrid: keywords and meaning, relevance-ranked when the reranker is available" },
  { value: "lexical", label: "Keyword: the exact terms, not relevance-filtered" },
  { value: "vector", label: "Meaning: similar meaning, not relevance-filtered" },
];

export function searchModeHint(mode: string, rerank: boolean | null): string {
  if (mode !== "hybrid") return "Not relevance-filtered: results may be only loosely related to the question.";
  if (rerank === true) return "Ranked by relevance; passages the reranker judges irrelevant are left out.";
  if (rerank === false) {
    return "Relevance ranking is unavailable, so results are ranked by keywords and meaning only and may be loosely related.";
  }
  return "Ranked by relevance when the reranker is available.";
}

const HOLD_TEXT: Record<string, string> = {
  reranker_not_configured:
    "no reranker is configured for this instance; an instance operator can set one up",
  reranker_unknown: "the configured reranker is not known; an instance operator corrects the reranker setting",
  region_missing:
    "no AWS region is set for the reranker on this instance; an instance operator sets it",
  runtime_missing:
    "this instance cannot reach the reranker; an instance operator completes its installation",
  workspace_data_classification_missing:
    "this Workspace has no data classification; a Workspace admin sets it, or an instance operator sets an Instance default",
  workspace_data_classification_unknown: "this Workspace's data classification is not recognised; a Workspace admin corrects it",
  data_policy_class_insufficient:
    "this Workspace's data classification is more sensitive than the reranker may receive; only a Workspace admin changing the classification, or an instance operator providing a reranker allowed for it, changes this",
};

export function rerankerHoldText(reason: string | null | undefined): string | null {
  return reason ? HOLD_TEXT[reason] ?? null : null;
}

const STATE_TEXT: Record<string, string> = {
  needs_configuration: "the reranker needs configuration; an instance operator or a Workspace admin can check the Knowledge settings",
  denied: "this Workspace's data policy does not allow the reranker; a Workspace admin can check its data classification",
  unavailable: "the reranker is not reachable right now; try again later",
};

const SOURCE_TEXT: Record<string, string> = {
  workspace: "set for this Workspace",
  instance_default: "Instance default",
  unset: "not set",
};

export type RelevanceStatus = { active: boolean; text: string; classification: string | null };

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

export function relevanceStatus(settings: unknown, searchRerank: string | null | undefined): RelevanceStatus | null {
  const reranker = isRecord(settings) && isRecord(settings.reranker) ? settings.reranker : null;
  const classification = isRecord(settings) && isRecord(settings.data_classification) ? settings.data_classification : null;
  // This search's own state wins over the settings read before it.
  const state = typeof searchRerank === "string" && searchRerank
    ? searchRerank
    : typeof reranker?.state === "string" ? reranker.state : null;
  if (!state) return null;
  const effective = typeof classification?.effective === "string" && classification.effective ? classification.effective : null;
  const source = typeof classification?.source === "string" ? SOURCE_TEXT[classification.source] ?? null : null;
  const classificationText = classification
    ? `Data classification: ${effective ?? "not set"}${effective && source ? ` (${source})` : ""}.`
    : null;
  if (state === "ok") return { active: true, text: "Relevance ranking active.", classification: classificationText };
  const hold = typeof reranker?.hold_reason === "string" ? reranker.hold_reason : "";
  const reason = (reranker?.state === state && HOLD_TEXT[hold]) || STATE_TEXT[state] || `reranker state ${state}`;
  return { active: false, text: `Relevance ranking unavailable: ${reason}.`, classification: classificationText };
}

// Display only: the server's min_relevance floor already left out irrelevant passages.
export const LESS_RELEVANT_SHARE = 0.5;

export function lessRelevantStart(hits: { relevance?: number | null }[], rerank: string | null | undefined): number | null {
  if (rerank !== "ok" || hits.length < 2) return null;
  const scores = hits.map((hit) => hit.relevance);
  if (!scores.every((score): score is number => typeof score === "number" && Number.isFinite(score))) return null;
  const cutoff = Math.max(...scores) * LESS_RELEVANT_SHARE;
  let start = hits.length;
  while (start > 0 && scores[start - 1] < cutoff) start -= 1;
  return start > 0 && start < hits.length ? start : null;
}

export const NO_MATCH_TEXT =
  "No matching knowledge found. Try another wording or other terms. This only means no source passage matched; it does not confirm or refute anything.";

// Knowledge storage is set in the deployment, not in the app, so the step links the install guide.
export type SearchRefusal = { title: string; text: string; link?: { href: string; label: string } };

export const KNOWLEDGE_STORAGE_GUIDE = "https://octryx.ai/docs/install/knowledge-storage#object-store";

export function searchRefusal(state: string | null | undefined, isAdmin: boolean): SearchRefusal | null {
  if (state === "needs_configuration") {
    return isAdmin ? {
      title: "Knowledge storage is not set up on this instance",
      text: "Search, uploads and syncs need the instance's object store. The Docker Compose install sets it up on "
        + "its first start; on another install, set it in the deployment's configuration and restart the server.",
      link: { href: KNOWLEDGE_STORAGE_GUIDE, label: "How to set up knowledge storage" },
    } : {
      title: "Knowledge search is not available yet",
      text: "Your administrator has not set up knowledge storage on this instance yet.",
    };
  }
  if (state === "unavailable") {
    return { title: "Knowledge storage is not reachable right now", text: "Try the search again in a moment." };
  }
  return null;
}
