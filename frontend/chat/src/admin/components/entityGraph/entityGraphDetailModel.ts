// Reading model of the entity detail pane: one trust label, a scope line that separates the stored
// neighbourhood from what this view shows, and relationship rows matched to the view's edges. Nothing
// is invented: every row is a stored relationship, every "in this view" mark an exact edge match.

import { text, type Locale } from "../../../i18n/index";
import type { EntityGraphEdge, EntityNodeDetail, EntityNodeRelation } from "./entityGraphTypes";

export type RelationKind = "out" | "in" | "self";

export type RelationRow = {
  key: string;
  kind: RelationKind;
  peerId: string;
  peerName: string;
  peerInView: boolean;
  relation: string;
  code: string;
  inView: boolean;
  source: EntityNodeRelation;
};

// `HAS_PROPERTIES_UNDER` → "has properties under"; the raw code stays available to the caller.
export function humanizeRelation(code: string, locale: Locale = "en"): string {
  const words = (code || "")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_\-\s]+/g, " ")
    .trim()
    .toLowerCase();
  return words || text(locale, "unnamed relationship", "unbenannte Beziehung");
}

function sentenceCase(value: string): string {
  const words = humanizeRelation(value);
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const TRUST: Record<string, [string, string]> = {
  "": ["Trust not stated", "Vertrauensstufe nicht angegeben"],
  extracted: ["Extracted · not reviewed", "Extrahiert · nicht geprüft"],
  deterministic: ["Deterministic", "Deterministisch"],
};

// One trust label. Status is shown only when it says something the trust label does not.
export function trustLabels(trustLevel: string, status: string, locale: Locale = "en"): { trust: string; status: string | null } {
  const trust = (trustLevel || "").trim().toLowerCase();
  const label = Object.hasOwn(TRUST, trust) ? text(locale, ...TRUST[trust]) : sentenceCase(trust);
  const state = (status || "").trim().toLowerCase();
  return { trust: label, status: state && state !== trust && state !== "active" ? sentenceCase(state) : null };
}

export function incidentEdgeCount(entityId: string, edges: Pick<EntityGraphEdge, "source" | "target">[]): number {
  return edges.filter((edge) => edge.source === entityId || edge.target === entityId).length;
}

export function detailScopeLine(detail: Pick<EntityNodeDetail, "relations" | "truncated">, shownInView: number,
  locale: Locale = "en"): string {
  // The node endpoint returns the readable, bounded neighbourhood only; it never attests a stored total.
  const available = detail.relations.length;
  const one = available === 1;
  return text(locale, `${available} available ${one ? "relationship" : "relationships"} in this neighbourhood`
    + `${detail.truncated ? " (bounded, more may exist)" : ""} · ${shownInView} shown in the current view`,
  `${available} verfügbare ${one ? "Beziehung" : "Beziehungen"} in dieser Umgebung`
    + `${detail.truncated ? " (begrenzt, weitere sind möglich)" : ""} · ${shownInView} in der aktuellen Ansicht gezeigt`);
}

// Available (readable, bounded) relationships as rows. A row is "in this view" only when a shown edge has the same ends in
// the same direction, the same relation and statement (and evidence, when both carry it); each shown
// edge accounts for one row at most. Rows in this view come first, otherwise the returned order holds.
export function relationRows(
  detail: Pick<EntityNodeDetail, "id" | "relations">, viewEdges: EntityGraphEdge[], viewIds: Set<string>, locale: Locale = "en",
): RelationRow[] {
  const unused = new Set(viewEdges.filter((edge) => edge.source === detail.id || edge.target === detail.id));
  const rows = detail.relations.map((relation, index) => {
    const kind: RelationKind = relation.peer_id === detail.id ? "self" : relation.direction === "in" ? "in" : "out";
    const [source, target] = kind === "in" ? [relation.peer_id, detail.id] : [detail.id, relation.peer_id];
    const edge = [...unused].find((candidate) => candidate.source === source && candidate.target === target
      && candidate.edge_type === relation.edge_type && candidate.description === relation.description
      && (!relation.evidence_key || !candidate.evidence_key || candidate.evidence_key === relation.evidence_key));
    if (edge) unused.delete(edge);
    return {
      key: `${relation.peer_id}-${relation.edge_type}-${index}`, kind, peerId: relation.peer_id,
      peerName: relation.peer_name || text(locale, "Unnamed entity", "Unbenannte Entität"), peerInView: viewIds.has(relation.peer_id),
      relation: humanizeRelation(relation.edge_type, locale), code: relation.edge_type, inView: Boolean(edge), source: relation,
    };
  });
  return [...rows.filter((row) => row.inView), ...rows.filter((row) => !row.inView)];
}
