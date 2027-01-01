import type { ChangeFact, ChangesResult } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";

export const FACT_LIMIT = 100;

export type AskedRange = { product: string; from: string; to: string; topic: string; changesOnly: boolean };
export type ChangesAnswer = { asked: AskedRange; result: ChangesResult };

export function groupFacts(facts: ChangeFact[]): { relation: string; facts: ChangeFact[] }[] {
  const groups = new Map<string, ChangeFact[]>();
  for (const fact of facts) groups.set(fact.relation, [...(groups.get(fact.relation) ?? []), fact]);
  return Array.from(groups).map(([relation, grouped]) => ({ relation, facts: grouped }));
}

export type KindTotals = { total: number; byKind: Record<string, number> };

/** The server's totals for the whole range; null when it only counted this page or sent no usable counts. */
export function kindTotals({ asked, result }: ChangesAnswer): KindTotals | null {
  if (asked.topic || !result.kind_counts) return null;
  const total = Object.values(result.kind_counts).reduce((sum, count) => sum + count, 0);
  return total >= result.facts.length ? { total, byKind: result.kind_counts } : null;
}

/** Kinds the server counted in the range but that have no fact on this page. */
export function unlistedKinds(answer: ChangesAnswer): { relation: string; count: number }[] {
  const listed = answer.result.facts.map((fact) => fact.relation);
  return Object.entries(kindTotals(answer)?.byKind ?? {})
    .filter(([relation, count]) => count > 0 && !listed.includes(relation))
    .map(([relation, count]) => ({ relation, count }));
}

const plainVersion = (version: string) => version.trim().replace(/^v(?=\d)/i, "");

/** True when sources were found in the range, but none for the target version or a patch of it. */
export function targetWithoutSource({ asked, result }: ChangesAnswer): boolean {
  const target = plainVersion(asked.to);
  return result.versions.length > 0
    && !result.versions.map(plainVersion).some((version) => version === target || version.startsWith(`${target}.`));
}

export type ChangeSide = { value: string } | { note: "not_stated" | "gone" | "deprecated" | "default_changed" };
export type FactComparison = { before: ChangeSide; after: ChangeSide };

const NOT_STATED: ChangeSide = { note: "not_stated" };

function stated(value: string | null | undefined): ChangeSide {
  const name = value?.trim();
  return name ? { value: name } : NOT_STATED;
}

// Only what a change type defines about its subject and object is placed on a side; the rest stays "not stated".
export function compareFact(fact: ChangeFact): FactComparison | null {
  switch (fact.relation) {
    case "RENAMED":
    case "REPLACED_BY":
    case "MOVED_TO":
      return { before: stated(fact.subject), after: stated(fact.object) };
    case "REMOVED":
      return { before: stated(fact.subject), after: { note: "gone" } };
    case "DEPRECATED":
      return { before: stated(fact.subject), after: { note: "deprecated" } };
    case "DEFAULT_CHANGED":
      return { before: stated(fact.subject), after: { note: "default_changed" } };
    case "INTRODUCED":
      return { before: NOT_STATED, after: stated(fact.subject) };
    case "REQUIRES":
      return { before: NOT_STATED, after: stated(fact.object) };
    default:
      return null;
  }
}
