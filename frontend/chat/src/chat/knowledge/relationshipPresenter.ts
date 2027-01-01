// For a one-subject change the extractor still attaches some target entity, so "→ object" would contradict the statement.

import type { ChangeFact, ChangesResult } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";

export const BINARY_RELATIONS: ReadonlySet<string> = new Set(["RENAMED", "REPLACED_BY", "MOVED_TO", "REQUIRES"]);

const RELATION_LABELS: Record<string, string> = {
  RENAMED: "renamed to",
  REPLACED_BY: "replaced by",
  MOVED_TO: "moved to",
  REQUIRES: "requires",
  REMOVED: "removed",
  DEPRECATED: "deprecated",
  DEFAULT_CHANGED: "default changed",
  INTRODUCED: "introduced",
};

// The server's page bounds (api/routes/knowledge_graph.py ChangesRequest.limit le=200).
export const RELATIONSHIP_PAGE = 30;
export const MAX_RELATIONSHIPS = 200;

const GERMAN_RELATIONS: Record<string, string> = {
  RENAMED: "umbenannt in", REPLACED_BY: "ersetzt durch", MOVED_TO: "verschoben nach", REQUIRES: "benötigt",
  REMOVED: "entfernt", DEPRECATED: "veraltet", DEFAULT_CHANGED: "Standardwert geändert", INTRODUCED: "eingeführt",
};
export function relationLabel(relation: string, locale = "en"): string {
  if (locale === "de" && Object.hasOwn(GERMAN_RELATIONS, relation)) return GERMAN_RELATIONS[relation];
  return RELATION_LABELS[relation] ?? relation.toLowerCase().replaceAll("_", " ");
}

export function isTypedChange(relation: string): boolean {
  return relation in RELATION_LABELS;
}

export type PresentedFact = {
  headline: string;
  subject: string;
  relation: string;
  object: string | null;
  typed: boolean;
};

export function presentFact(fact: Pick<ChangeFact, "fact" | "relation" | "subject" | "object">, locale = "en"): PresentedFact {
  const subject = fact.subject.trim();
  const object = fact.object.trim();
  const binary = BINARY_RELATIONS.has(fact.relation) && Boolean(object) && object !== subject;
  return {
    headline: fact.fact.trim() || `${subject} ${relationLabel(fact.relation, locale)}${binary ? ` ${object}` : ""}`,
    subject,
    relation: relationLabel(fact.relation, locale),
    object: binary ? object : null,
    typed: isTypedChange(fact.relation),
  };
}

export function nextRelationshipLimit(limit: number, returned: number): number | null {
  if (returned < limit || limit >= MAX_RELATIONSHIPS) return null;
  return Math.min(limit + RELATIONSHIP_PAGE, MAX_RELATIONSHIPS);
}

// Without a query the kind counts cover the whole range; with one they count the page.
export function relationshipCountText(
  result: Pick<ChangesResult, "facts" | "kind_counts">, hasQuery: boolean, upToVersion: string, locale = "en",
): string {
  const shown = result.facts.length;
  const total = Object.values(result.kind_counts ?? {}).reduce((sum, count) => sum + count, 0);
  if (locale === "de") {
    const target = `bis Version ${upToVersion}`;
    if (hasQuery) return `${shown} Treffer ${target}.`;
    if (total > shown) return `${shown} von ${total} Beziehungen ${target}.`;
    return `${shown} ${shown === 1 ? "Beziehung" : "Beziehungen"} ${target} geladen.`;
  }
  const scope = `up to version ${upToVersion}`;
  if (!hasQuery && total > shown) return `Showing ${shown} of ${total} relationships ${scope}.`;
  if (hasQuery) return `Showing the ${shown} best ${shown === 1 ? "match" : "matches"} ${scope}.`;
  if (!result.kind_counts || total !== shown) return `Loaded ${shown} ${shown === 1 ? "relationship" : "relationships"} ${scope}.`;
  return `Showing all ${shown} ${shown === 1 ? "relationship" : "relationships"} ${scope}.`;
}
