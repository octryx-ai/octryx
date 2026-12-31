import { text, type Locale } from "../../../i18n/index";
import { GRAPH_ERRORS } from "./entityGraphErrors";
import type { EntityGraphPayload, GraphLayer } from "./entityGraphTypes";

export const GRAPH_LAYERS: Array<{ id: GraphLayer; label: string; german: string }> = [
  { id: "manual", label: "Manual", german: "Handbuch" },
  { id: "configuration", label: "Configuration", german: "Konfiguration" },
  { id: "operations", label: "Operations", german: "Betrieb" },
  { id: "extracted", label: "Extracted", german: "Extrahiert" },
];

export function graphExplorerUrl(workspaceId: string, query: string, focus: string, maxNodes: number,
  layers: GraphLayer[] = []) {
  if (!workspaceId) throw new Error(GRAPH_ERRORS.chooseWorkspace);
  const params = new URLSearchParams({ max_nodes: String(maxNodes) });
  if (query) params.set("query", query);
  if (focus) params.set("focus_node_id", focus);
  // Every layer is the server default; only a narrower selection is sent.
  if (layers.length && layers.length < GRAPH_LAYERS.length) params.set("layers", layers.join(","));
  return `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/knowledge/graph/explorer?${params}`;
}

/** Additive Expand: only what is new around `nodeId`; never sent together with focus_node_id (422). */
export function graphExpandUrl(workspaceId: string, nodeId: string, currentIds: string, maxNodes: number,
  layers: GraphLayer[] = []) {
  if (!workspaceId) throw new Error(GRAPH_ERRORS.chooseWorkspace);
  const params = new URLSearchParams({ expand_node_id: nodeId, max_nodes: String(maxNodes) });
  if (currentIds) params.set("current_node_ids", currentIds);
  if (layers.length && layers.length < GRAPH_LAYERS.length) params.set("layers", layers.join(","));
  return `/api/v1/workspaces/${encodeURIComponent(workspaceId)}/knowledge/graph/explorer?${params}`;
}

export type GraphNotice = { title: string; text: string; reset: boolean };
type NoticeKey = "configure" | "failed" | "noAccess" | "noMatches" | "notExtracted" | "hidden" | "empty" | "unknown";

// English title, German title, English text, German text.
const NOTICES: Record<Exclude<NoticeKey, "noMatches">, [string, string, string, string]> = {
  configure: ["Graph needs configuration", "Der Graph muss konfiguriert werden",
    "Ask your administrator to configure the knowledge graph for this workspace.",
    "Bitten Sie Ihre Administration, den Wissensgraphen für diesen Workspace zu konfigurieren."],
  failed: ["Graph could not be loaded", "Der Graph konnte nicht geladen werden",
    "The knowledge graph service could not return an authorized result. Retry or ask your administrator to check its configuration.",
    "Der Dienst für den Wissensgraphen konnte kein autorisiertes Ergebnis liefern. Versuchen Sie es erneut oder bitten Sie Ihre Administration, die Konfiguration zu prüfen."],
  noAccess: ["No accessible relationships in this view", "Keine zugänglichen Beziehungen in dieser Ansicht",
    "Open Documents to check source processing. Repository functions and code links are available in Repository explorer.",
    "Prüfen Sie unter Dokumente die Verarbeitung der Quellen. Funktionen und Code-Verknüpfungen finden Sie im Repository-Explorer."],
  notExtracted: ["No extracted relationships available", "Keine extrahierten Beziehungen vorhanden",
    "Check source processing, product and version in Documents. An administrator with knowledge authoring access can extract relationships under Knowledge › Advanced › Changes; ask your workspace owner if you need help. Uploading alone does not create the graph.",
    "Prüfen Sie unter Dokumente die Verarbeitung der Quellen, das Produkt und die Version. Administratoren mit Bearbeitungsrecht für Wissen können Beziehungen unter Wissen › Erweitert › Änderungen extrahieren; wenden Sie sich bei Fragen an die Verantwortlichen des Workspace. Hochladen allein erzeugt keinen Graphen."],
  hidden: ["All entities are hidden", "Alle Entitäten sind ausgeblendet",
    "Show all entity types to restore this graph.", "Blenden Sie alle Entitätstypen ein, um diesen Graphen wiederherzustellen."],
  empty: ["No relationships available in this view", "Keine Beziehungen in dieser Ansicht",
    "Open Documents to inspect source processing, or Repository explorer to explore code links.",
    "Prüfen Sie unter Dokumente die Verarbeitung der Quellen oder erkunden Sie Code-Verknüpfungen im Repository-Explorer."],
  unknown: ["Graph response not recognized", "Die Antwort des Graphen wurde nicht erkannt",
    "Reload the graph. Contact your administrator if the response remains unavailable.",
    "Laden Sie den Graphen neu. Wenden Sie sich an Ihre Administration, wenn die Antwort weiterhin fehlt."],
};

function noticeKey(payload: EntityGraphPayload, visibleCount: number, narrowed: boolean): NoticeKey | null {
  switch (payload.state) {
    case "needs_configuration": return "configure";
    case "unavailable": case "timeout": case "unauthorized": case "contract_violation": return "failed";
    case "no_matches": return narrowed ? "noMatches" : "noAccess";
    case "not_extracted": return "notExtracted";
    case "ok": return !payload.nodes.length ? "empty" : visibleCount ? null : "hidden";
    default: return "unknown";
  }
}

export function graphNotice(payload: EntityGraphPayload | null, visibleCount: number, query: string, focus = "",
  locale: Locale = "en"): GraphNotice | null {
  const key = payload ? noticeKey(payload, visibleCount, Boolean(query || focus)) : null;
  if (!key) return null;
  if (key === "noMatches") {
    const subject = query ? text(locale, `“${query}”`, `„${query}“`) : text(locale, "this selection", "diese Auswahl");
    return { reset: true, title: text(locale, "No matching entities", "Keine passenden Entitäten"), text: text(locale,
      `No authorized matches were found for ${subject} in the searched graph window. Clear the search or try a different term.`,
      `Im durchsuchten Ausschnitt des Graphen wurden keine autorisierten Treffer für ${subject} gefunden. Leeren Sie die Suche oder versuchen Sie einen anderen Begriff.`) };
  }
  const [title, germanTitle, body, germanBody] = NOTICES[key];
  return { title: text(locale, title, germanTitle), text: text(locale, body, germanBody), reset: key === "hidden" };
}

const UNANSWERED = new Set(["unavailable", "timeout", "unauthorized", "contract_violation", "needs_configuration"]);

/** Says which store is missing from an otherwise usable answer; empty when both answered. */
export function incompleteNote(payload: Pick<EntityGraphPayload, "state" | "layer_states"> | null, locale: Locale = "en"): string {
  if (!payload?.layer_states || !["ok", "no_matches"].includes(payload.state)) return "";
  const { extracted, structured } = payload.layer_states;
  const missing = [UNANSWERED.has(extracted) ? text(locale, "Extracted relationships", "Extrahierte Beziehungen") : "",
    UNANSWERED.has(structured) ? text(locale, "Structured layers", "Strukturierte Ebenen") : ""].filter(Boolean);
  if (!missing.length) return "";
  return text(locale, `${missing.join(" and ")} did not answer. This view is incomplete.`,
    `Keine Antwort: ${missing.join(" und ")}. Diese Ansicht ist unvollständig.`);
}

export function graphDestination(workspaceId: string, destination: "documents" | "repositories") {
  const params = new URLSearchParams(destination === "documents"
    ? {area:"knowledge",tab:"knowledgeSources"} : {area:"coding",coding_view:"repositories"});
  if (workspaceId) params.set("workspace_id", workspaceId);
  return `/chat?${params}`;
}

// The type filter only helps when there is more than one type. A single "entity" type means the
// extraction did not classify entities, which is stated instead of showing a one-chip filter.
export type TypeLegend = { kind: "filter"; types: Array<[string, number]> } | { kind: "note"; text: string } | null;

export function typeLegend(nodeTypes: Record<string, number> | undefined, locale: Locale = "en"): TypeLegend {
  const types = Object.entries(nodeTypes ?? {}).filter(([, count]) => count > 0);
  if (!types.length) return null;
  if (types.length > 1) return { kind: "filter", types };
  const [[nodeType]] = types;
  if (nodeType === "entity") return { kind: "note", text: text(locale, "Entity types are not classified for this workspace.",
    "Die Entitätstypen sind für diesen Workspace nicht klassifiziert.") };
  return { kind: "note", text: text(locale, `All entities shown are of type ${nodeType}.`,
    `Alle gezeigten Entitäten sind vom Typ ${nodeType}.`) };
}

// At least one layer stays selected; the order is the fixed layer order.
export function toggleGraphLayer(selected: GraphLayer[], layer: GraphLayer): GraphLayer[] {
  const next = selected.includes(layer) ? selected.filter((item) => item !== layer) : [...selected, layer];
  return next.length ? GRAPH_LAYERS.map((item) => item.id).filter((id) => next.includes(id)) : selected;
}

export function acceptsGraphPayload(payload: EntityGraphPayload, workspaceId: string): boolean {
  return (payload.store === "workspace_graph" || payload.store === "extracted_graph") && payload.workspace_id === workspaceId;
}
