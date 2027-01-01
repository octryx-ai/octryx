// Detail of the selected Engineering Knowledge fact: lifecycle, review actions, evidence and relations.
import { text as t, useLocale } from "../../i18n/index";
import { codeText } from "./engineeringKnowledgeCodeText";
import { lifecycleField, sourceRefLabel, type GraphNode } from "./engineeringKnowledgeReviewModel";

type Review = (action: string, reason: string, extra?: Record<string, unknown>) => Promise<void>;

/** Promote, reject, retract, expire or mark the fact non-shareable; all disabled while an action runs. */
function FactReviewActions({ busyAction, review }: { busyAction: string; review: Review }) {
  const locale = useLocale();
  return (
    <>
        <div className="admin-inline-actions">
          <button
            type="button"
            className="admin-panel__action-btn admin-panel__action-btn--primary"
            disabled={Boolean(busyAction)}
            onClick={() => void review("promote", "Promoted from Engineering Knowledge review.", { trust_level: "gold" })}
          >
            {t(locale, "Promote Gold", "Auf Gold hochstufen")}
          </button>
          <button
            type="button"
            className="admin-panel__action-btn"
            disabled={Boolean(busyAction)}
            onClick={() => void review("reject", "Rejected from Engineering Knowledge review.")}
          >
            {t(locale, "Reject", "Ablehnen")}
          </button>
          <button
            type="button"
            className="admin-panel__action-btn"
            disabled={Boolean(busyAction)}
            onClick={() => void review("retract", "Retracted from Engineering Knowledge review.")}
          >
            {t(locale, "Retract", "Zurückziehen")}
          </button>
          <button
            type="button"
            className="admin-panel__action-btn"
            disabled={Boolean(busyAction)}
            onClick={() => void review("expire", "Expired from Engineering Knowledge review.")}
          >
            {t(locale, "Expire", "Ablaufen lassen")}
          </button>
          <button
            type="button"
            className="admin-panel__action-btn"
            disabled={Boolean(busyAction)}
            onClick={() => void review("mark_non_shareable", "Marked non-shareable from review.")}
          >
            {t(locale, "Non-shareable", "Weitergabe sperren")}
          </button>
        </div>
    </>
  );
}

/** The fact's source references and its related graph facts. */
function FactEvidenceAndRelations({ selected }: { selected: GraphNode }) {
  const locale = useLocale();
  return (
    <>
        <h4>{t(locale, "Evidence", "Nachweise")}</h4>
        <div className="admin-panel__stack">
          {(selected.source_refs || []).map((ref, index) => (
            <div key={`${ref.source_type}:${ref.source_ref}:${index}`} className="admin-panel__empty-state">
              <strong>{ref.title || sourceRefLabel(ref, locale)}</strong>
              <div>{sourceRefLabel(ref, locale)}</div>
              {ref.url ? <div style={{ wordBreak: "break-all" }}>{ref.url}</div> : null}
              {ref.observed_at ? <div>{ref.observed_at}</div> : null}
            </div>
          ))}
          {selected.source_refs?.length ? null : <div className="admin-panel__empty-state">{t(locale, "No source refs.", "Keine Quellenangaben.")}</div>}
        </div>
        <h4>{t(locale, "Relations", "Beziehungen")}</h4>
        <div className="admin-panel__stack">
          {(selected.related_edges || []).map((edge) => (
            <div key={edge.id} className="admin-panel__hint">
              {edge.direction} {edge.edge_type}: {edge.related_node?.display_name || edge.related_node?.node_key}
            </div>
          ))}
          {selected.related_edges?.length ? null : <div className="admin-panel__hint">{t(locale, "No related graph facts.", "Keine verknüpften Fakten.")}</div>}
        </div>
    </>
  );
}

export function EngineeringKnowledgeFactDetail({
  selected,
  busyAction,
  review,
}: {
  selected: GraphNode;
  busyAction: string;
  review: Review;
}) {
  const locale = useLocale();
  return (
    <>
      <div className="admin-panel__section-header">
        <div>
          <div className="admin-panel__eyebrow">{selected.node_type}</div>
          <h3>{selected.display_name || selected.node_key}</h3>
        </div>
      </div>
      <p className="admin-panel__hint">{selected.summary || t(locale, "No summary.", "Keine Zusammenfassung.")}</p>
      <div className="admin-inline-actions">
        <span className="admin-panel__hint">{t(locale, "status: ", "Status: ")}{codeText(locale, selected.status)}</span>
        <span className="admin-panel__hint">{t(locale, "trust: ", "Vertrauen: ")}{codeText(locale, selected.trust_level)}</span>
        <span className="admin-panel__hint">{t(locale, "class: ", "Klasse: ")}{codeText(locale, selected.classification)}</span>
      </div>
      {lifecycleField(selected, "reason") ? (
        <div className="admin-panel__empty-state">
          <strong>{t(locale, "Lifecycle", "Lebenszyklus")}</strong>
          <div>{t(locale, "state: ", "Zustand: ")}{codeText(locale, lifecycleField(selected, "state") || selected.status)}</div>
          <div>{t(locale, "reason: ", "Grund: ")}{lifecycleField(selected, "reason")}</div>
          {lifecycleField(selected, "source") ? (
            <div>{t(locale, "source: ", "Quelle: ")}{lifecycleField(selected, "source")}</div>
          ) : null}
          {lifecycleField(selected, "event_ref") ? (
            <div>{t(locale, "event: ", "Ereignis: ")}{lifecycleField(selected, "event_ref")}</div>
          ) : null}
          {lifecycleField(selected, "changed_at") ? (
            <div>{t(locale, "changed: ", "Geändert: ")}{lifecycleField(selected, "changed_at")}</div>
          ) : null}
        </div>
      ) : null}
      <FactReviewActions busyAction={busyAction} review={review} />
      <FactEvidenceAndRelations selected={selected} />
    </>
  );
}
