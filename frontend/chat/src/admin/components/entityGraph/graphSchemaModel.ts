import { providerNames } from "../../../providers/presentation";
// The workspace schema as the server sends it, and the names and rule states both schema views share.
import { text, type Locale } from "../../../i18n/index";
import { GRAPH_LAYERS } from "./entityGraphPresentation";

type Facet = { field: string; distinct: number; values: { name: string; count: number }[] };
export type Relation = { source: string; relation: string; target: string; count: number;
  example: { node_id: string; from: string; to: string; citation: string } | null };
export type RelationRules = { state: string; count: number };
export type RuleChecks = { relation_rules?: RelationRules; checks: (Omit<Relation, "example"> & { status: string })[] };
export type Pair = { child: string; parent: string; count: number; status: string; ambiguous: boolean; cyclic?: boolean;
  example?: { citation: string } | null };
export type Taxonomy = { basis: string; distinct: number; cyclic_count?: number; pairs: Pair[] };
export type SchemaClass = { layer: string; type: string; count: number; matches: number; labels: string[]; facets: Facet[] };
export type Schema = {
  taxonomy?: Taxonomy;
  ontology?: RuleChecks;
  term_evidence?: { node_count: number; edge_count: number; relations: Relation[]; ontology: RuleChecks } | null;
  workspace_id: string; query: string; match_count: number; source_count: number; structured_sources: number; node_count: number; edge_count: number;
  sources: { family: string; count: number; formats: Record<string, number> }[];
  classes: SchemaClass[];
  relations: Relation[];
};
export type Mode = "Taxonomy" | "Ontology";
// What the reader set in one schema; kept per search, so coming back shows it unchanged.
export type SchemaView = { term: string; rule: string; useRecords: boolean; open: string[] };
export type ViewProps = { data: Schema; view: SchemaView; locale: Locale; onView: (next: Partial<SchemaView>) => void };

export const FRESH_VIEW: SchemaView = { term: "", rule: "", useRecords: false, open: [] };
export const VIOLATION = "violation";
export const NOT_CHECKED = "not_checked";

const GERMAN_STATUS: Record<string, string> = {
  not_checked: "Nicht geprüft", violation: "Verstoß", allowed: "Erlaubt", observed: "Beobachtet",
  suggested: "Vorgeschlagen", approved: "Bestätigt",
};

export function schemaTitle(key: string): string {
  if (Object.hasOwn(providerNames, key)) return providerNames[key];
  return key.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/^./, (first) => first.toUpperCase());
}

export function statusLabel(status: string, locale: Locale): string {
  return text(locale, schemaTitle(status), Object.hasOwn(GERMAN_STATUS, status) ? GERMAN_STATUS[status] : schemaTitle(status));
}

export function layerTitle(id: string, locale: Locale): string {
  const layer = GRAPH_LAYERS.find((item) => item.id === id);
  return layer ? text(locale, layer.label, layer.german) : schemaTitle(id);
}

export const modeLabel = (mode: Mode, locale: Locale) => text(locale, mode, mode === "Taxonomy" ? "Taxonomie" : "Ontologie");

export function schemaMatcher(term: string): (values: string[]) => boolean {
  const needle = term.trim().replace(/_/g, " ").toLowerCase();
  return (values) => !needle || values.some((value) => schemaTitle(value).toLowerCase().includes(needle));
}

/** The raw rule state of one pattern; a pattern no configured rule covers was not checked. */
export function ruleStatus(row: Relation, ontology?: RuleChecks): string {
  const status = ontology?.checks.find((rule) =>
    rule.source === row.source && rule.relation === row.relation && rule.target === row.target)?.status;
  return !status || status === "unconstrained" || ontology?.relation_rules?.state === "not_configured" ? NOT_CHECKED : status;
}
