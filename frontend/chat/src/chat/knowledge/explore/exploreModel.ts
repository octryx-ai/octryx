// Separate page ids for the two views, so stored links open the matching view.

import type { ChangeFact } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { originLabel } from "../../../features/workspaceKnowledge/search/searchFacets";
import { presentFact, relationLabel } from "../relationshipPresenter";

export type ExploreView = "list" | "graph";
export type ExploreTab = "knowledgeRelationships" | "knowledgeGraph";

export const EXPLORE_TABS: Record<ExploreView, ExploreTab> = { list: "knowledgeRelationships", graph: "knowledgeGraph" };

export function exploreViewForTab(tab: string | null | undefined): ExploreView {
  return tab === "knowledgeGraph" ? "graph" : "list";
}

// Presentation only; the server authorizes.
export function exploreViews(isAdmin: boolean): ExploreView[] {
  return isAdmin ? ["list", "graph"] : ["list"];
}

export const EXPLORE_VIEW_LABELS: Record<ExploreView, string> = { list: "List", graph: "Graph" };

// The relationship and graph endpoints do not send origin yet.
export type ExploreFilter = { text: string; type: string; origin: string };
export type ExploreState = ExploreFilter & { entity: string };

export const EMPTY_EXPLORE: ExploreState = { text: "", type: "", origin: "", entity: "" };

const PARAMS: Record<keyof ExploreState, string> = {
  text: "explore_q", type: "explore_type", origin: "explore_origin", entity: "explore_entity",
};
const MAX_TEXT = 500;

export function readExploreState(search: string): ExploreState {
  let params: URLSearchParams;
  try {
    params = new URLSearchParams(search);
  } catch {
    return EMPTY_EXPLORE;
  }
  const value = (key: keyof ExploreState) => (params.get(PARAMS[key]) ?? "").trim().slice(0, MAX_TEXT);
  return { text: value("text"), type: value("type"), origin: value("origin"), entity: value("entity") };
}

export function withExploreState(href: string, state: ExploreState): string {
  const url = new URL(href);
  for (const key of Object.keys(PARAMS) as (keyof ExploreState)[]) {
    const value = state[key].trim();
    if (value) url.searchParams.set(PARAMS[key], value);
    else url.searchParams.delete(PARAMS[key]);
  }
  return url.toString();
}

export type ExploreFact = ChangeFact & { origin?: { kind?: string | null } | null };
export type FilterOption = { value: string; label: string; count: number };
type FactText = Pick<ChangeFact, "fact" | "relation" | "subject" | "object">;

// The list's product, version and "Only changes", so a shared link asks for the same relationships.
export type ExploreScope = { product: string; version: string; changesOnly: boolean };
const SCOPE_PARAMS = { product: "explore_product", version: "explore_version", changesOnly: "explore_changes" };

export function readExploreScope(search: string): ExploreScope {
  const params = new URLSearchParams(search);
  const value = (name: string) => (params.get(name) ?? "").trim().slice(0, MAX_TEXT);
  return { product: value(SCOPE_PARAMS.product), version: value(SCOPE_PARAMS.version), changesOnly: params.get(SCOPE_PARAMS.changesOnly) === "1" };
}

export function withExploreScope(href: string, scope: ExploreScope): string {
  const url = new URL(href);
  const values = { ...scope, changesOnly: scope.changesOnly ? "1" : "" };
  for (const key of Object.keys(SCOPE_PARAMS) as (keyof ExploreScope)[]) {
    if (values[key]) url.searchParams.set(SCOPE_PARAMS[key], values[key]);
    else url.searchParams.delete(SCOPE_PARAMS[key]);
  }
  return url.toString();
}

const originKind = (fact: ExploreFact) =>
  typeof fact.origin?.kind === "string" ? fact.origin.kind.trim().toLowerCase() : "";

export function hasSource(fact: Pick<ChangeFact, "citation" | "source_url">): boolean {
  return Boolean(fact.citation?.trim() || fact.source_url?.trim());
}

const sameName = (left: string, right: string) => left.trim().toLowerCase() === right.trim().toLowerCase();

export function concernsEntity(fact: Pick<ChangeFact, "subject" | "object">, name: string): boolean {
  return Boolean(name.trim()) && (sameName(fact.subject, name) || sameName(fact.object, name));
}

// An end the reader can see. A one-subject change carries an arbitrary target, which connects nothing.
export function connectsEntity(fact: FactText, name: string): boolean {
  const { subject, object } = presentFact(fact);
  return Boolean(name.trim()) && (sameName(subject, name) || sameName(object ?? "", name));
}

const WORD = /[\p{L}\p{N}_]/u;

function containsName(text: string, name: string): boolean {
  const haystack = text.toLowerCase();
  const needle = name.trim().toLowerCase();
  for (let at = needle ? haystack.indexOf(needle) : -1; at >= 0; at = haystack.indexOf(needle, at + 1)) {
    if (!WORD.test(haystack[at - 1] ?? "") && !WORD.test(haystack[at + needle.length] ?? "")) return true;
  }
  return false;
}

export function mentionsEntity(fact: FactText, name: string): boolean {
  return !connectsEntity(fact, name) && containsName(fact.fact, name);
}

export type RelationshipMatch = "name" | "statement" | "related";
export const MATCH_ORDER: RelationshipMatch[] = ["name", "statement", "related"];
export const MATCH_LABELS: Record<RelationshipMatch, string> = {
  name: "Term in name", statement: "Term in statement", related: "Related, term not in text",
};

export function relationshipMatch(fact: FactText, term: string): RelationshipMatch | null {
  const needle = term.trim().toLowerCase();
  if (!needle) return null;
  const view = presentFact(fact);
  if ([view.subject, view.object ?? ""].some((value) => value.toLowerCase().includes(needle))) return "name";
  return view.headline.toLowerCase().includes(needle) ? "statement" : "related";
}

export function filterFacts(facts: ExploreFact[], filter: ExploreFilter, showUnsourced = false): ExploreFact[] {
  const text = filter.text.trim().toLowerCase();
  return facts.filter((fact) =>
    (showUnsourced || hasSource(fact)) &&
    (!text || [fact.subject, fact.object, fact.fact].some((value) => value.toLowerCase().includes(text))) &&
    (!filter.type || fact.relation === filter.type) &&
    (!filter.origin || originKind(fact) === filter.origin));
}

export function unsourcedCount(facts: ExploreFact[]): number {
  return facts.filter((fact) => !hasSource(fact)).length;
}

// An active choice stays listed with 0, so a filter that hides everything can be seen and changed.
const counted = (values: string[], label: (value: string) => string, active: string): FilterOption[] => {
  const counts = new Map<string, number>();
  for (const value of values) if (value) counts.set(value, (counts.get(value) ?? 0) + 1);
  if (active && !counts.has(active)) counts.set(active, 0);
  return [...counts.entries()].map(([value, count]) => ({ value, label: label(value), count }))
    .sort((left, right) => left.label.localeCompare(right.label));
};

export function relationTypeOptions(facts: ExploreFact[], active = "", locale = "en"): FilterOption[] {
  return counted(facts.map((fact) => fact.relation), (kind) => relationLabel(kind, locale), active);
}

export function originOptions(facts: ExploreFact[], active = "", locale = "en"): FilterOption[] {
  return counted(facts.map(originKind), (kind) => kind === "upload" && locale === "de" ? "Hochgeladene Dokumente" : originLabel(kind), active);
}

export function activeFilterText(filter: ExploreFilter, locale = "en"): string {
  if (locale === "de") return [
    filter.text ? `Begriff „${filter.text}“` : "",
    filter.type ? `Art „${relationLabel(filter.type, locale)}“` : "",
    filter.origin ? `Herkunft „${originLabel(filter.origin)}“` : "",
  ].filter(Boolean).join(" · ");
  return [
    filter.text ? `term “${filter.text}”` : "",
    filter.type ? `kind “${relationLabel(filter.type)}”` : "",
    filter.origin ? `origin “${originLabel(filter.origin)}”` : "",
  ].filter(Boolean).join(" · ");
}

export function entityTypeOptions(nodeTypes: Record<string, number> | null | undefined): FilterOption[] {
  return Object.entries(nodeTypes ?? {}).filter(([, count]) => count > 0)
    .map(([value, count]) => ({ value, label: value, count }))
    .sort((left, right) => left.label.localeCompare(right.label));
}

// So a switch between views never hides everything.
export function keepOfferedType(type: string, options: FilterOption[]): string {
  return options.some((option) => option.value === type) ? type : "";
}

export function searchForHref(href: string, query: string): string {
  const url = new URL(href);
  for (const key of [...Object.values(PARAMS), ...Object.values(SCOPE_PARAMS)]) url.searchParams.delete(key);
  url.searchParams.set("tab", "knowledgeLibrary");
  url.searchParams.set(SEARCH_QUERY_PARAM, query.trim().slice(0, MAX_TEXT));
  return url.toString();
}

export const ENTITY_PAGE_PARAM = "explore_entity_page";

export function entityPageHref(href: string, entity: string, asPage = true): string {
  const url = new URL(href);
  if (entity.trim()) url.searchParams.set(PARAMS.entity, entity.trim().slice(0, MAX_TEXT));
  if (asPage && entity.trim()) url.searchParams.set(ENTITY_PAGE_PARAM, "1");
  else url.searchParams.delete(ENTITY_PAGE_PARAM);
  return url.toString();
}

export function isEntityPage(search: string): boolean {
  try {
    return new URLSearchParams(search).get(ENTITY_PAGE_PARAM) === "1";
  } catch {
    return false;
  }
}

// The same fact can be cited twice.
export function factRowKey(fact: Pick<ChangeFact, "subject" | "relation" | "object" | "citation" | "version">, index: number): string {
  return [fact.subject, fact.relation, fact.object, fact.version ?? "", fact.citation ?? "", index].join("|");
}

export function sourceText(fact: Pick<ChangeFact, "citation" | "source_title">, readable: (citation: string) => string): string {
  const citation = fact.citation?.trim() ? readable(fact.citation.trim()) : "";
  return citation || fact.source_title?.trim() || "";
}

export const SEARCH_QUERY_PARAM = "q";
