import { text as t, useLocale } from "../../i18n/index";
import { codeText } from "./engineeringKnowledgeCodeText";
import { EngineeringKnowledgeFactDetail } from "./EngineeringKnowledgeFactDetail";
import {
  CLASSIFICATION_OPTIONS,
  optionLabel,
  STATUS_OPTIONS,
  TRUST_OPTIONS,
  VALIDITY_OPTIONS,
  type GraphNode,
} from "./engineeringKnowledgeReviewModel";
import { useReviewFilters, useReviewQueue, type ReviewFilters } from "./useEngineeringKnowledgeReview";

function ReviewHeader({ showHelp, onToggleHelp }: { showHelp: boolean; onToggleHelp: () => void }) {
  const locale = useLocale();
  return (
    <>
      <div className="admin-panel__section-header">
        <div>
          <div className="admin-panel__eyebrow">{t(locale, "Engineering Knowledge Review", "Technische Prüfung")}</div>
          <h3>{t(locale, "Review queue", "Prüfliste")}</h3>
        </div>
        <button type="button" className="admin-panel__action-btn" onClick={onToggleHelp}>
          {t(locale, "Help", "Hilfe")}
        </button>
      </div>
      {showHelp ? (
        <div className="admin-panel__empty-state" style={{ textAlign: "left" }}>
          {t(locale,
            "Review Bronze and Silver engineering facts before they become reusable Gold knowledge. Inspect the evidence "
              + "source, related graph entities, classification, validity, and reviewer history. Promote only facts that are "
              + "evidence-backed and safe to reuse; reject, retract, expire, or mark non-shareable when evidence is weak, "
              + "outdated, or sensitive.",
            "Prüfen Sie technische Fakten der Stufen Bronze und Silber, bevor sie zu wiederverwendbarem Gold-Wissen werden. "
              + "Sehen Sie sich Nachweisquelle, verknüpfte Graph-Einträge, Klassifizierung, Gültigkeit und Prüfverlauf an. "
              + "Stufen Sie nur Fakten hoch, die belegt und sicher wiederverwendbar sind. Lehnen Sie Fakten ab, ziehen Sie "
              + "sie zurück, lassen Sie sie ablaufen oder sperren Sie die Weitergabe, wenn Nachweise schwach, veraltet oder "
              + "sensibel sind.")}
        </div>
      ) : null}
    </>
  );
}

// One filter: its options with "All" (the empty value) first.
function FilterSelect({ value, onChange, options, allKey }: {
  value: string;
  onChange: (value: string) => void;
  options: string[];
  allKey: string;
}) {
  const locale = useLocale();
  return (
    <select className="admin-panel__form-input" value={value} onChange={(event) => onChange(event.target.value)}>
      {options.map((option) => (
        <option key={option || allKey} value={option}>
          {optionLabel(option, locale)}
        </option>
      ))}
    </select>
  );
}

function ReviewToolbar({ filters, loading, onSearch }: { filters: ReviewFilters; loading: boolean; onSearch: () => void }) {
  const locale = useLocale();
  return (
    <div className="admin-panel__toolbar">
      <input
        className="admin-panel__form-input"
        value={filters.query}
        placeholder={t(locale, "Search package, CVE, repository, source...", "Paket, CVE, Repository, Quelle suchen…")}
        onChange={(event) => filters.setQuery(event.target.value)}
      />
      <input
        className="admin-panel__form-input"
        value={filters.nodeType}
        placeholder={t(locale, "Node type", "Knotentyp")}
        onChange={(event) => filters.setNodeType(event.target.value)}
      />
      <input
        className="admin-panel__form-input"
        value={filters.source}
        placeholder={t(locale, "Evidence source", "Nachweisquelle")}
        onChange={(event) => filters.setSource(event.target.value)}
      />
      <FilterSelect value={filters.status} onChange={filters.setStatus} options={STATUS_OPTIONS} allKey="all-status" />
      <FilterSelect value={filters.trustLevel} onChange={filters.setTrustLevel} options={TRUST_OPTIONS} allKey="all-trust" />
      <FilterSelect value={filters.classification} onChange={filters.setClassification} options={CLASSIFICATION_OPTIONS}
        allKey="all-classification" />
      <FilterSelect value={filters.validity} onChange={filters.setValidity} options={VALIDITY_OPTIONS} allKey="all-validity" />
      <button type="button" className="admin-panel__action-btn" onClick={onSearch} disabled={loading}>
        {t(locale, "Search", "Suchen")}
      </button>
    </div>
  );
}

function ReviewCounts({ total, statusCounts, trustCounts }: {
  total: number;
  statusCounts: Record<string, number>;
  trustCounts: Record<string, number>;
}) {
  const locale = useLocale();
  return (
    <div className="admin-inline-actions">
      <span className="admin-panel__hint">{t(locale, "Total ", "Gesamt ")}{total}</span>
      {Object.entries(statusCounts).map(([key, value]) => (
        <span key={key} className="admin-panel__hint">
          {codeText(locale, key)}: {value}
        </span>
      ))}
      {Object.entries(trustCounts).map(([key, value]) => (
        <span key={key} className="admin-panel__hint">
          {codeText(locale, key)}: {value}
        </span>
      ))}
    </div>
  );
}

function ReviewTable({ items, loading, onInspect }: { items: GraphNode[]; loading: boolean; onInspect: (node: GraphNode) => void }) {
  const locale = useLocale();
  return (
    <div className="admin-panel__table-wrap">
      <table className="admin-panel__table">
        <thead>
          <tr>
            <th>{t(locale, "Fact", "Fakt")}</th>
            <th>{t(locale, "Trust", "Vertrauen")}</th>
            <th>Status</th>
            <th>{t(locale, "Class", "Klasse")}</th>
            <th>{t(locale, "Evidence", "Nachweise")}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <tr key={item.id} onClick={() => onInspect(item)} style={{ cursor: "pointer" }}>
              <td>
                <strong>{item.display_name || item.node_key}</strong>
                <div className="admin-panel__hint">
                  {item.node_type} · {item.node_key}
                </div>
              </td>
              <td>{codeText(locale, item.trust_level)}</td>
              <td>{codeText(locale, item.status)}</td>
              <td>{codeText(locale, item.classification)}</td>
              <td>{item.source_refs?.length || 0}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!loading && items.length === 0 ? (
        <div className="admin-panel__empty-state">
          {t(locale, "No Engineering Knowledge facts match the current filter.", "Kein Fakt entspricht dem aktuellen Filter.")}
        </div>
      ) : null}
    </div>
  );
}

export function AdminEngineeringKnowledgeReviewPanel() {
  const locale = useLocale();
  const filters = useReviewFilters();
  const { payload, selected, loading, busyAction, error, showHelp, setShowHelp, load, inspect, review } = useReviewQueue(filters);

  const items = payload?.items || [];
  const statusCounts = payload?.stats?.status_counts || {};
  const trustCounts = payload?.stats?.trust_counts || {};

  return (
    <div className="admin-panel__stack">
      <ReviewHeader showHelp={showHelp} onToggleHelp={() => setShowHelp((value) => !value)} />
      <ReviewToolbar filters={filters} loading={loading} onSearch={() => void load()} />
      <ReviewCounts total={payload?.total || 0} statusCounts={statusCounts} trustCounts={trustCounts} />
      {error ? <div className="admin-panel__empty-state">{error}</div> : null}
      <div className="admin-form-grid" style={{ alignItems: "start" }}>
        <ReviewTable items={items} loading={loading} onInspect={(item) => void inspect(item)} />
        <div className="admin-panel__form" style={{ minHeight: "420px" }}>
          {selected ? (
            <EngineeringKnowledgeFactDetail selected={selected} busyAction={busyAction} review={review} />
          ) : (
            <div className="admin-panel__empty-state">
              {t(locale, "Select an Engineering Knowledge fact.", "Wählen Sie einen Fakt aus.")}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
