import { useEffect, useState } from "react";
import { text, useLocale, type Locale } from "../../i18n/index";
import { buildChatSearch } from "../../features/shell/appHelpers";
import "../../features/settingsKit/adminChannels.css";

type CallSession = {
  id: string;
  call_id: string;
  channel_id: string;
  project_id: string | null;
  project_name: string;
  status: string;
  turns: number;
  message_count: number;
  last_error: string | null;
  stt_provider: string | null;
  started_at: string | null;
  ended_at: string | null;
  last_activity_at: string | null;
};

function formatRelativeTime(iso: string | null | undefined, locale: Locale): string {
  if (!iso) return "—";
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return text(locale, "just now", "gerade eben");
  if (mins < 60) return text(locale, `${mins}m ago`, `vor ${mins} Min.`);
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return text(locale, `${hrs}h ago`, `vor ${hrs} Std.`);
  const days = Math.floor(hrs / 24);
  return text(locale, `${days}d ago`, days === 1 ? "vor 1 Tag" : `vor ${days} Tagen`);
}

function formatDuration(started: string | null, ended: string | null, locale: Locale): string {
  if (!started) return "—";
  const end = ended ? new Date(ended).getTime() : Date.now();
  const secs = Math.floor((end - new Date(started).getTime()) / 1000);
  if (secs < 60) return text(locale, `${secs}s`, `${secs} Sek.`);
  const mins = Math.floor(secs / 60);
  return text(locale, `${mins}m ${secs % 60}s`, `${mins} Min. ${secs % 60} Sek.`);
}

const GERMAN_STATUSES: Record<string, string> = {
  active: "aktiv",
  completed: "abgeschlossen",
  failed: "fehlgeschlagen",
};

// A status without a German entry stays as sent.
function statusText(status: string, locale: Locale): string {
  return text(locale, status, Object.hasOwn(GERMAN_STATUSES, status) ? GERMAN_STATUSES[status] : status);
}

function statusBadge(status: string, lastError: string | null, locale: Locale) {
  if (lastError) {
    return (
      <span
        className="admin-panel__badge admin-panel__badge--inactive"
        title={lastError}
      >
        {statusText("failed", locale)}
      </span>
    );
  }
  const cls =
    status === "active"
      ? "admin-panel__badge--active"
      : status === "completed"
        ? "admin-panel__badge--success"
        : "admin-panel__badge--inactive";
  return <span className={`admin-panel__badge ${cls}`}>{statusText(status, locale)}</span>;
}

type AdminCallSessionsSectionProps = {
  /** Whether a Microsoft Teams channel is configured. */
  teamsConfigured: boolean;
  onSetUpChannel: () => void;
};

function CallSessionRow({ s }: { s: CallSession }) {
  const locale = useLocale();
  return (
    <tr>
      <td>
        <code style={{ fontSize: "var(--ds-text-xs)" }}>
          {s.call_id
            ? s.call_id.slice(0, 16) + "…"
            : s.id.slice(0, 16) + "…"}
        </code>
        {s.last_error ? (
          <div
            className="admin-panel__cell--muted"
            style={{
              color: "var(--color-danger, #e55)",
              fontSize: "var(--ds-text-xs)",
              maxWidth: 220,
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
            }}
            title={s.last_error}
          >
            {s.last_error}
          </div>
        ) : null}
      </td>
      <td className="admin-panel__cell--muted">
        {s.project_name || "—"}
      </td>
      <td>{statusBadge(s.status, s.last_error, locale)}</td>
      <td className="admin-panel__cell--muted">{s.turns}</td>
      <td className="admin-panel__cell--muted">
        {formatDuration(s.started_at, s.ended_at, locale)}
      </td>
      <td className="admin-panel__cell--muted">
        {formatRelativeTime(s.started_at, locale)}
      </td>
      <td>
        <a
          className="admin-panel__action-btn"
          href={`/chat${buildChatSearch({ sessionId: s.id })}`}
        >
          {text(locale, "Transcript", "Transkript")}
        </a>
      </td>
    </tr>
  );
}

function CallSessionsTable({ sessions }: { sessions: CallSession[] }) {
  const locale = useLocale();
  return (
    <table className="admin-panel__table">
      <thead>
        <tr>
          <th>{text(locale, "Call ID", "Anruf-ID")}</th>
          <th>{text(locale, "Project", "Arbeitsbereich")}</th>
          <th>Status</th>
          <th>{text(locale, "Turns", "Gesprächsrunden")}</th>
          <th>{text(locale, "Duration", "Dauer")}</th>
          <th>{text(locale, "Started", "Begonnen")}</th>
          <th>{text(locale, "Actions", "Aktionen")}</th>
        </tr>
      </thead>
      <tbody>
        {sessions.map((s) => (
          <CallSessionRow key={s.id} s={s} />
        ))}
      </tbody>
    </table>
  );
}

function CallSessionsEmpty({ teamsConfigured, onSetUpChannel }: AdminCallSessionsSectionProps) {
  const locale = useLocale();
  return (
    <div className="admin-panel__empty">
      {teamsConfigured
        ? text(locale, "No call sessions yet.", "Noch keine Anrufsitzungen.")
        : text(locale, "Call sessions need a configured Microsoft Teams channel.",
          "Anrufsitzungen benötigen einen konfigurierten Microsoft-Teams-Kanal.")}
      {teamsConfigured ? null : (
        <div className="admin-channels__empty-action">
          <button type="button" className="admin-panel__action-btn" onClick={onSetUpChannel}>
            {text(locale, "Set up a channel", "Kanal einrichten")}
          </button>
        </div>
      )}
    </div>
  );
}

export function AdminCallSessionsSection({
  teamsConfigured,
  onSetUpChannel,
}: AdminCallSessionsSectionProps) {
  const locale = useLocale();
  const [sessions, setSessions] = useState<CallSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await fetch("/admin/chat/api/panel/call-sessions?limit=50");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      setSessions((await resp.json()) as CallSession[]);
    } catch (err) {
      setError(String(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  return (
    <div style={{ marginTop: "2rem" }}>
      <div className="admin-panel__section-header">
        <span className="admin-panel__section-title">{text(locale, "Teams call sessions", "Teams-Anrufsitzungen")}</span>
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={() => void load()}
          disabled={loading}
        >
          {loading ? text(locale, "Loading…", "Wird geladen…") : text(locale, "Refresh", "Aktualisieren")}
        </button>
      </div>

      {error ? (
        <div className="admin-panel__error">{error}</div>
      ) : sessions.length === 0 && !loading ? (
        <CallSessionsEmpty teamsConfigured={teamsConfigured} onSetUpChannel={onSetUpChannel} />
      ) : (
        <CallSessionsTable sessions={sessions} />
      )}
    </div>
  );
}
