import { formatDateTime } from "../../features/format/dateTime";
import { text as t, useLocale } from "../../i18n/index";
import { codeText } from "./engineeringKnowledgeCodeText";

export type FederationFeed = {
  id: string;
  name: string;
  publisher_instance_id: string;
  endpoint_url?: string | null;
  sync_mode: string;
  status: string;
  signing_key_ref?: string | null;
  verification_key_ref?: string | null;
  last_sync_at?: string | null;
  last_sync_status?: string | null;
  last_error?: string | null;
};

function statusBadgeClass(status: string) {
  const normalized = status.toLowerCase();
  if (["active", "success", "published", "ready"].includes(normalized)) {
    return "admin-panel__badge admin-panel__badge--active";
  }
  if (["failed", "blocked", "retracted", "disabled"].includes(normalized)) {
    return "admin-panel__badge admin-panel__badge--danger";
  }
  if (["pending_review", "paused", "retraction_received"].includes(normalized)) {
    return "admin-panel__badge admin-panel__badge--warning";
  }
  return "admin-panel__badge";
}

function formatDate(value?: string | null) {
  if (!value) return "-";
  return formatDateTime(value);
}

function FederationFeedRow({
  feed,
  saving,
  onDisableFeed,
}: {
  feed: FederationFeed;
  saving: boolean;
  onDisableFeed: (feedId: string) => void;
}) {
  const locale = useLocale();
  return (
    <tr>
      <td>
        <strong>{feed.name}</strong>
        <div className="admin-panel__hint">{feed.endpoint_url || t(locale, "manual feed", "manueller Feed")}</div>
      </td>
      <td>{feed.publisher_instance_id}</td>
      <td>{codeText(locale, feed.sync_mode)}</td>
      <td>
        <span className={statusBadgeClass(feed.last_sync_status || feed.status)}>
          {codeText(locale, feed.last_sync_status || feed.status)}
        </span>
        {feed.last_error ? <div className="admin-panel__hint">{feed.last_error}</div> : null}
      </td>
      <td>
        <div className="admin-panel__hint">{t(locale, "sign: ", "Signatur: ")}{feed.signing_key_ref || "-"}</div>
        <div className="admin-panel__hint">{t(locale, "verify: ", "Prüfung: ")}{feed.verification_key_ref || "-"}</div>
      </td>
      <td>{formatDate(feed.last_sync_at)}</td>
      <td>
        {feed.status === "disabled" ? (
          <span className="admin-panel__hint">{codeText(locale, "disabled")}</span>
        ) : (
          <button
            type="button"
            className="admin-panel__action-btn admin-panel__action-btn--danger"
            onClick={() => onDisableFeed(feed.id)}
            disabled={saving}
          >
            {t(locale, "Disable feed", "Feed deaktivieren")}
          </button>
        )}
      </td>
    </tr>
  );
}

export function AdminEngineeringKnowledgeFederationFeedTable({
  feeds,
  saving,
  onDisableFeed,
}: {
  feeds: FederationFeed[];
  saving: boolean;
  onDisableFeed: (feedId: string) => void;
}) {
  const locale = useLocale();
  return (
    <div className="admin-panel__table-wrap">
      <table className="admin-panel__table">
        <thead>
          <tr>
            <th>Name</th>
            <th>{t(locale, "Publisher", "Herausgeber")}</th>
            <th>{t(locale, "Mode", "Modus")}</th>
            <th>Status</th>
            <th>{t(locale, "Keys", "Schlüssel")}</th>
            <th>{t(locale, "Last sync", "Letzter Abgleich")}</th>
            <th>{t(locale, "Actions", "Aktionen")}</th>
          </tr>
        </thead>
        <tbody>
          {feeds.map((feed) => (
            <FederationFeedRow key={feed.id} feed={feed} saving={saving} onDisableFeed={onDisableFeed} />
          ))}
        </tbody>
      </table>
      {feeds.length === 0 ? (
        <div className="admin-panel__empty-state">{t(locale, "No federation feeds registered.", "Noch keine Feeds registriert.")}</div>
      ) : null}
    </div>
  );
}
