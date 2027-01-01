export type CatalogAction = {
  id: string; group: string; label: string; verb: string; point: string; pointLabel: string; pointWhen: string;
  carriesUser: boolean; carriesClassification: boolean; baseline: string;
  /** What a content action's scan reads ("request body", "the result"); "" for actions without content. */
  content: string;
};
export type CatalogBlock = {
  id: string; step: string; label: string; field: string; actions: string[]; clause: "when" | "unless";
  multi: boolean; picker: string; freeText: boolean; values: string[]; valuesFrom: string; note: string;
  userBound: boolean; classificationBound: boolean;
};
export type TemplatePlaceholder = { field: string; label: string; hint: string };
export type CatalogTemplate = {
  id: string; label: string; icon: string; description: string; tags: string[];
  placeholders: TemplatePlaceholder[]; model: Record<string, unknown>;
  /** The gallery section ("" = the general templates). */
  section: string;
};
export type CatalogOutcome = { id: string; label: string; description: string; actions: string[] };
export type Catalog = {
  schemaVersion: string;
  actionGroups: string[];
  actions: CatalogAction[];
  blocks: CatalogBlock[];
  templates: CatalogTemplate[];
  levels: string[];
  dataPolicyClasses: string[];
  connectorFamilies: string[];
  clientTools: string[];
  outcomes: CatalogOutcome[];
  maskStyles: { id: string; label: string }[];
};
