import { formatDateTime } from "../../features/format/dateTime";
import { text as t, useLocale } from "../../i18n/index";

type FederationUsageEvent = {
  id: string;
  run_id?: string | null;
  session_id?: string | null;
  package_id?: string | null;
  package_record_id?: string | null;
  fact_ids: string[];
  created_at?: string | null;
};

export type FederationOperations = {
  failed_import_count: number;
  signature_failure_count: number;
  policy_blocked_count: number;
  usage_events: FederationUsageEvent[];
};

function formatDate(value?: string | null) {
  if (!value) return "-";
  return formatDateTime(value);
}

function StatTile({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="admin-panel__empty-state">
      <span className="admin-panel__eyebrow">{label}</span>
      <strong>{value}</strong>
    </div>
  );
}

const statsGrid = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
  gap: "0.65rem",
};

type OperationsPanelProps = { operations?: FederationOperations };

export function AdminEngineeringKnowledgeFederationOperationsPanel({ operations }: OperationsPanelProps) {
  const locale = useLocale();
  if (!operations) return null;
  return (
    <section className="admin-panel__form" style={{ marginTop: "0.9rem" }}>
      <div className="admin-panel__section-header">
        <div>
          <span className="admin-panel__section-title">{t(locale, "Operations and usage", "Betrieb und Nutzung")}</span>
          <div className="admin-panel__hint">
            {t(locale, "Failed imports, policy blocks, signature failures, and run impact.",
              "Fehlgeschlagene Importe, Sperren durch Richtlinien, Signaturfehler und Auswirkung auf Läufe.")}
          </div>
        </div>
      </div>
      <div style={statsGrid}>
        <StatTile label={t(locale, "Failed imports", "Fehlgeschlagene Importe")} value={operations.failed_import_count} />
        <StatTile label={t(locale, "Signature failures", "Signaturfehler")} value={operations.signature_failure_count} />
        <StatTile label={t(locale, "Policy blocked", "Durch Richtlinie gesperrt")} value={operations.policy_blocked_count} />
        <StatTile label={t(locale, "Usage events", "Nutzungsereignisse")} value={operations.usage_events.length} />
      </div>
      <div className="admin-panel__table-wrap" style={{ marginTop: "0.75rem" }}>
        <table className="admin-panel__table">
          <thead>
            <tr>
              <th>{t(locale, "Run", "Lauf")}</th>
              <th>{t(locale, "Package", "Paket")}</th>
              <th>{t(locale, "Facts", "Fakten")}</th>
              <th>{t(locale, "Observed", "Erfasst")}</th>
            </tr>
          </thead>
          <tbody>
            {operations.usage_events.map((event) => (
              <tr key={event.id}>
                <td>
                  <strong>{event.run_id || "-"}</strong>
                  <div className="admin-panel__hint">{event.session_id || t(locale, "no session", "keine Sitzung")}</div>
                </td>
                <td>
                  {event.package_id || "-"}
                  <div className="admin-panel__hint">{event.package_record_id || "-"}</div>
                </td>
                <td>{event.fact_ids.length}</td>
                <td>{formatDate(event.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {operations.usage_events.length === 0 ? (
          <div className="admin-panel__empty-state">
            {t(locale, "No federated knowledge usage recorded yet.", "Noch keine Nutzung von föderiertem Wissen aufgezeichnet.")}
          </div>
        ) : null}
      </div>
    </section>
  );
}
