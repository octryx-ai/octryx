// Detail pane for a selected entity, docked beside the graph (desktop) or below its neighbourhood (phone), so
// the graph stays in view. Focus moves to the heading on open; Close (or Escape, handled by the stage) returns
// to the graph. Following a relationship leaves a way back to the entity it was opened from.

import { useEffect, useMemo, useRef } from "react";
import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import type { EntityGraphEdge, EntityNodeDetail } from "./entityGraphTypes";
import { detailClaims } from "./entityGraphReading";
import { detailScopeLine, humanizeRelation, incidentEdgeCount, relationRows, trustLabels } from "./entityGraphDetailModel";
import { EntityGraphCitation } from "./EntityGraphCitation";
import { EntityGraphDetailRelations } from "./EntityGraphDetailRelations";
import { useDetailTrail } from "./useDetailTrail";
import "./entity-graph-detail.css";

type Props = {
  workspaceId: string;
  entityId: string;
  // The name from the current view, shown while the stored details load.
  entityName: string;
  // The entity the whole view is centred on, if any.
  focusNodeId?: string;
  detail: EntityNodeDetail | null;
  loading: boolean;
  viewEdges: EntityGraphEdge[];
  viewIds: Set<string>;
  onSelect: (nodeId: string) => void;
  onFocusNode: (nodeId: string) => void;
  onBack: () => void;
  // Knowledge → Explore: opens Search with the entity's name.
  onSearchFor?: (name: string) => void;
  // Adds the entity's neighbourhood to the view (additive Expand); without it, Expand loads the neighbourhood.
  onExpand?: (nodeId: string) => void;
  // The colour of the entity's type on the canvas (kgView.slotColor).
  typeColor?: string;
};

function DetailBody({ detail, workspaceId, viewEdges, viewIds, onSelect, onFocusNode, typeColor }:
  Pick<Props, "workspaceId" | "viewEdges" | "viewIds" | "onSelect" | "onFocusNode" | "typeColor"> & { detail: EntityNodeDetail }) {
  const locale = useLocale();
  const rows = useMemo(() => relationRows(detail, viewEdges, viewIds, locale), [detail, viewEdges, viewIds, locale]);
  const labels = trustLabels(detail.trust_level, detail.status, locale);
  const claims = detailClaims(detail);
  return <>
    <div className="entity-graph__detail-meta">
      {detail.node_type && detail.node_type !== "entity" ? <span className="entity-graph__chip">
        <span className="entity-graph__type-dot" style={{ backgroundColor: typeColor ?? "var(--kg-type-other)" }} />
        {" "}{detail.node_type}
      </span> : null}
      <span className="entity-graph__chip">{labels.trust}</span>
      {labels.status ? <span className="entity-graph__chip entity-graph__chip--warn">{labels.status}</span> : null}
    </div>
    <p className="entity-graph__scope">{detailScopeLine(detail, incidentEdgeCount(detail.id, viewEdges), locale)}</p>
    {detail.description ? <p className="entity-graph__detail-description">{detail.description}</p> : null}
    <h4>{text(locale, "Relationships", "Beziehungen")}</h4>
    <EntityGraphDetailRelations rows={rows} workspaceId={workspaceId} onSelect={onSelect} onFocusNode={onFocusNode} />
    {detail.aliases.length ? <>
      <h4>{text(locale, "Aliases", "Weitere Namen")}</h4>
      <p className="entity-graph__aliases">{detail.aliases.slice(0, 12).join(" · ")}</p>
    </> : null}
    {claims.length ? <>
      <h4>{`${text(locale, "Other facts", "Weitere Fakten")} (${formatLocaleNumber(locale, claims.length)})`}</h4>
      <ul className="entity-graph__relations">
        {claims.map((claim, index) => <li key={`${claim.claim_type}-${index}`} className="entity-graph__relation">
          <p className="entity-graph__relation-statement">
            <span className="entity-graph__relation-type" title={claim.claim_type}>{humanizeRelation(claim.claim_type, locale)}</span>
            {" · "}{claim.statement}
          </p>
          <EntityGraphCitation evidence={claim} workspaceId={workspaceId} />
        </li>)}
      </ul>
    </> : null}
  </>;
}

function DetailActions({ entityId, name, focusNodeId, onExpand, onFocusNode, onSearchFor }:
  Pick<Props, "entityId" | "focusNodeId" | "onExpand" | "onFocusNode" | "onSearchFor"> & { name: string }) {
  const locale = useLocale();
  return <div className="entity-graph__detail-actions">
    <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
      title={text(locale, "Add this entity's neighbourhood to the graph (double-click on the graph does the same)",
        "Fügt die Umgebung dieser Entität zum Graphen hinzu (wie ein Doppelklick im Graphen)")}
      onClick={() => (onExpand ? onExpand(entityId) : onFocusNode(entityId))}>
      {text(locale, "Expand", "Erweitern")}
    </button>
    {onExpand && focusNodeId !== entityId ? <button type="button" className="admin-panel__action-btn"
      title={text(locale, "Show only this entity and its relationships; Back returns to this view",
        "Zeigt nur diese Entität und ihre Beziehungen; „Zurück“ führt zu dieser Ansicht")}
      onClick={() => onFocusNode(entityId)}>{text(locale, "Focus on this", "Darauf fokussieren")}</button> : null}
    {onSearchFor ? <button type="button" className="admin-panel__action-btn" onClick={() => onSearchFor(name)}>
      {text(locale, "Search for this", "Danach suchen")}
    </button> : null}
  </div>;
}

export function AdminEntityGraphDetailPanel(props: Props) {
  const { entityId, entityName, detail, loading, onBack } = props;
  const locale = useLocale();
  const heading = useRef<HTMLHeadingElement | null>(null);
  useEffect(() => {
    heading.current?.focus?.({ preventScroll: true });
  }, [entityId]);
  const current = detail && detail.id === entityId ? detail : null;
  const unnamed = text(locale, "Unnamed entity", "Unbenannte Entität");
  const name = current?.display_name || entityName || unnamed;
  const { previous, follow, back } = useDetailTrail(entityId, current?.display_name || entityName, props.onSelect);
  return (
    <section className="entity-graph__detail" aria-label={text(locale, `${name} details`, `Details zu ${name}`)} aria-busy={loading || undefined}>
      {previous ? <button type="button" className="admin-panel__action-btn entity-graph__detail-previous" onClick={back}>
        <span aria-hidden="true">←</span> {text(locale, `Back to ${previous.name || unnamed}`, `Zurück zu ${previous.name || unnamed}`)}
      </button> : null}
      <div className="entity-graph__detail-header">
        <h3 ref={heading} tabIndex={-1} className="entity-graph__detail-title">{name}</h3>
        <DetailActions {...props} name={name} />
        <button type="button" className="kg-detail__close" aria-label={text(locale, "Close details", "Details schließen")}
          title={text(locale, "Close (Esc)", "Schließen (Esc)")} onClick={onBack}>
          <span className="entity-graph__back-wide" aria-hidden="true">×</span>
          <span className="entity-graph__back-narrow">{text(locale, "← Back to results", "← Zurück zu den Ergebnissen")}</span>
        </button>
      </div>
      {loading ? <p className="admin-panel__note" role="status">{text(locale, "Loading entity…", "Entität wird geladen…")}</p>
        : current ? <DetailBody key={current.id} {...props} onSelect={follow} detail={current} />
          : <p className="admin-panel__note">{text(locale,
            "Details for this entity could not be loaded. Go back to the graph, or select the entity again.",
            "Die Details zu dieser Entität konnten nicht geladen werden. Kehren Sie zum Graphen zurück oder wählen Sie die Entität erneut aus.")}</p>}
    </section>
  );
}
