import {
  applyFacets, facetOptions, NO_FACETS, TIME_WINDOWS, type FacetOption, type TimeWindow,
} from "../../../../features/workspaceKnowledge/search/searchFacets";
import type { EvidenceHit } from "../../../../features/workspaceKnowledge/workspaceKnowledgeTypes";

export type OfferedFilters = {
  kinds: FacetOption[]; containers: FacetOption[]; products: FacetOption[]; windows: TimeWindow[]; any: boolean;
};

// A filter is offered only when choosing it leaves some hits out and keeps others: one that keeps every hit, or none,
// would be a control without an effect.
export function offeredFilters(hits: EvidenceHit[], now: number = Date.now()): OfferedFilters {
  const documents = new Set(hits.map((hit) => String(hit.source_id ?? hit.evidence_key ?? ""))).size;
  const narrowing = (options: FacetOption[]) => (options.some((option) => option.count < documents) ? options : []);
  const options = facetOptions(hits);
  const windows = TIME_WINDOWS.map((entry) => entry.value).filter((value) => {
    if (value === "any") return false;
    const kept = applyFacets(hits, { ...NO_FACETS, within: value }, now).length;
    return kept > 0 && kept < hits.length;
  });
  const kinds = narrowing(options.kinds);
  const containers = narrowing(options.containers);
  const products = narrowing(options.products);
  return { kinds, containers, products, windows, any: kinds.length + containers.length + products.length + windows.length > 0 };
}
