// The packages and sync runs tables of the engineering knowledge federation panel.
import type { ReactNode } from "react";
import { text as t, useLocale } from "../../i18n/index";
import { codeText } from "./engineeringKnowledgeCodeText";
import {
  formatDate,
  shortChecksum,
  statusBadgeClass,
  type FederationPackage,
  type FederationSyncRun,
} from "./engineeringKnowledgeFederationModel";

type PackagesProps = {
  packages: FederationPackage[];
  renderReviewActions: (item: FederationPackage) => ReactNode;
};

export function AdminEngineeringKnowledgeFederationPackagesTable({ packages, renderReviewActions }: PackagesProps) {
  const locale = useLocale();
  return (
    <div className="admin-panel__table-wrap">
      <table className="admin-panel__table">
        <thead>
          <tr>
            <th>{t(locale, "Package", "Paket")}</th>
            <th>{t(locale, "Direction", "Richtung")}</th>
            <th>{t(locale, "Trust", "Vertrauen")}</th>
            <th>Status</th>
            <th>{t(locale, "Conflicts", "Konflikte")}</th>
            <th>{t(locale, "Actions", "Aktionen")}</th>
            <th>{t(locale, "Created", "Erstellt")}</th>
          </tr>
        </thead>
        <tbody>
          {packages.map((item) => (
            <tr key={item.id}>
              <td>
                <strong>{item.package_id}</strong>
                <div className="admin-panel__hint">
                  {item.publisher_instance_id} · v{item.version} · {shortChecksum(item.package_checksum)}
                </div>
              </td>
              <td>{codeText(locale, item.direction)}</td>
              <td>
                {codeText(locale, item.trust_level)} · {codeText(locale, item.classification)}
              </td>
              <td>
                <span className={statusBadgeClass(item.status)}>{codeText(locale, item.status)}</span>
                <div className="admin-panel__hint">{t(locale, "review: ", "Prüfung: ")}{codeText(locale, item.review_status)}</div>
              </td>
              <td>
                {item.conflicts.length}
                {item.retraction_refs.length ? (
                  <div className="admin-panel__hint">{t(locale, "retractions: ", "Rückzüge: ")}{item.retraction_refs.length}</div>
                ) : null}
              </td>
              <td>{renderReviewActions(item)}</td>
              <td>{formatDate(item.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {packages.length === 0 ? (
        <div className="admin-panel__empty-state">
          {t(locale, "No published or imported packages yet.", "Noch keine veröffentlichten oder importierten Pakete.")}
        </div>
      ) : null}
    </div>
  );
}

export function AdminEngineeringKnowledgeFederationSyncRunsTable({ syncRuns }: { syncRuns: FederationSyncRun[] }) {
  const locale = useLocale();
  return (
    <div className="admin-panel__table-wrap">
      <table className="admin-panel__table">
        <thead>
          <tr>
            <th>Feed</th>
            <th>{t(locale, "Operation", "Vorgang")}</th>
            <th>Status</th>
            <th>{t(locale, "Package", "Paket")}</th>
            <th>{t(locale, "Errors", "Fehler")}</th>
            <th>{t(locale, "Completed", "Abgeschlossen")}</th>
          </tr>
        </thead>
        <tbody>
          {syncRuns.map((run) => (
            <tr key={run.id}>
              <td>{run.feed_name || "-"}</td>
              <td>{run.operation}</td>
              <td>
                <span className={statusBadgeClass(run.status)}>{codeText(locale, run.status)}</span>
              </td>
              <td>{run.package_id || "-"}</td>
              <td>{run.errors.map((err) => err.message || err.code).filter(Boolean).join("; ") || "-"}</td>
              <td>{formatDate(run.completed_at || run.started_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {syncRuns.length === 0 ? (
        <div className="admin-panel__empty-state">{t(locale, "No sync runs recorded.", "Noch keine Abgleiche aufgezeichnet.")}</div>
      ) : null}
    </div>
  );
}
