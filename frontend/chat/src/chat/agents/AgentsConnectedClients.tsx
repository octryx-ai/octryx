import { useState } from "react";
import { formatRelative } from "../../features/format/dateTime";
import { exactTimeText } from "../../features/format/localeTime";
import { useConfirmAction, type ConfirmRequest } from "../../features/confirm/useConfirmAction";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { SegmentedTabs } from "../../layout/SegmentedTabs";
import { text, useLocale, type Locale } from "../../i18n/index";
import { deviceTimeText } from "../devices/devicesText";
import {
  STATE_TONE,
  allowanceBar,
  clientLabel,
  clientObjectName,
  modelLabel,
  presenceSummary,
  sensitivityBadge,
  showsAllowance,
  stateLabel,
} from "./agentPresenceModel";
import type { AllowanceBar, ConnectedClient } from "./agentPresenceModel";

// The "Connected clients" view (design system): one row per person and device, open sessions by
// default ("Open sessions"); "All" adds the stopped ones. The allowance column appears only when the server returned
// allowance (admins/owners); nothing is estimated. A person's device can be removed from the list (⋯ menu,
// confirmed by name) where the server offers it (entries with an id).
export type ClientFilter = "active" | "all";

function NoClients({ onInstall }: { onInstall?: () => void }) {
  const locale = useLocale();
  return (
    <div className="admin-panel__empty-state" data-testid="agents-clients-empty">
      <strong>{presenceSummary([], locale)}</strong>
      <span>{text(locale, "Start a session with octryx-claude in this Workspace to see it here.",
        "Starten Sie in diesem Workspace eine Sitzung mit octryx-claude, um sie hier zu sehen.")}</span>
      {onInstall ? (
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={onInstall}>
          {text(locale, "Install octryx-claude", "octryx-claude installieren")}
        </button>
      ) : null}
    </div>
  );
}

function removeRequest(client: ConnectedClient, locale: Locale, onRemove?: (client: ConnectedClient) => Promise<void>): ConfirmRequest {
  const name = clientObjectName(client, locale);
  return {
    title: text(locale, `Remove ${name}?`, `${name} entfernen?`),
    body: <p>{text(locale,
      `Octryx closes the session record and removes this device from the list. The local terminal may still be running. The device returns when ${client.user} starts another session.`,
      `Octryx schliesst den Sitzungseintrag und entfernt dieses Gerät aus der Liste. Das lokale Terminal läuft möglicherweise weiter. Das Gerät erscheint wieder, sobald ${client.user} eine neue Sitzung startet.`)}</p>,
    confirmLabel: text(locale, `Remove ${name}`, `${name} entfernen`),
    done: text(locale, `${name} removed.`, `${name} entfernt.`),
    run: async () => {
      try {
        await onRemove?.(client);
      } catch {
        throw new Error(text(locale, "The device could not be removed from the list.", "Das Gerät konnte nicht aus der Liste entfernt werden."));
      }
    },
  };
}

function lastSeenText(locale: Locale, iso: string | null, now: number): string {
  return locale === "de" && iso ? deviceTimeText(locale, iso, now) : formatRelative(iso, "—", now);
}

function clientColumns(now: number, withAllowance: boolean, locale: Locale): DataTableColumn<ConnectedClient>[] {
  const columns: DataTableColumn<ConnectedClient>[] = [
    { key: "user", header: text(locale, "User", "Person"), render: (client) => <strong>{client.user}</strong> },
    { key: "client", header: "Client",
      render: (client) => (client.device ? `${client.device} · ${clientLabel(client, locale)}` : clientLabel(client, locale)) },
    { key: "state", header: text(locale, "State", "Zustand"), nowrap: true,
      render: (client) => <span className={`work-badge work-badge--${STATE_TONE[client.state]}`}>{stateLabel(client.state, locale)}</span> },
    { key: "work", header: text(locale, "Work item", "Vorgang"), grow: true,
      render: (client) => (client.workItem ? <><strong>{client.workItem.key}</strong>{client.workItem.title ? <span>{client.workItem.title}</span> : null}</> : "—") },
    { key: "branch", header: "Branch", render: (client) => client.branch || "—" },
    { key: "model", header: text(locale, "Model", "Modell"), render: (client) => modelLabel(client) },
    { key: "sensitive", header: text(locale, "Sensitive data", "Sensible Daten"),
      render: (client) => <div data-testid="agents-sensitive"><SensitiveBadge client={client} /></div> },
    { key: "seen", header: text(locale, "Last seen", "Zuletzt gesehen"), nowrap: true,
      render: (client) => <span className="agents-clients__when" title={exactTimeText(locale, client.lastSeenAt)}>{lastSeenText(locale, client.lastSeenAt, now)}</span> },
  ];
  if (withAllowance) {
    columns.push({ key: "allowance", header: text(locale, "Allowance", "Kontingent"), render: (client) => (
      <div data-testid="agents-allowance">
        {client.allowance ? (
          <>
            <Bar bar={allowanceBar("5h", client.allowance.fiveHourPct, client.allowance.fiveHourResetsAt, now, locale)} />
            <Bar bar={allowanceBar(text(locale, "7d", "7 T."), client.allowance.sevenDayPct, client.allowance.sevenDayResetsAt, now, locale)} />
          </>
        ) : "—"}
      </div>
    ) });
  }
  return columns;
}

export function AgentsConnectedClients({ clients, now = Date.now(), onInstall, onRemove }: {
  clients: ConnectedClient[];
  now?: number;
  // Opens Install octryx-claude: the next step of an empty list.
  onInstall?: () => void;
  // Removes one person-and-device entry.
  onRemove?: (client: ConnectedClient) => Promise<void>;
}) {
  const [filter, setFilter] = useState<ClientFilter>("active");
  const locale = useLocale();
  const { ask, dialog, notice } = useConfirmAction();
  const rows = clients;
  if (!rows.length) return <NoClients onInstall={onInstall} />;
  const running = rows.filter((client) => client.state !== "stopped");
  const shown = filter === "active" ? running : rows;
  const askRemove = (client: ConnectedClient) => ask(removeRequest(client, locale, onRemove));
  const columns = clientColumns(now, showsAllowance(rows), locale);
  const removable = Boolean(onRemove);
  return (
    <>
      {notice}
      <div className="agents-clients__toolbar">
        <p className="agents-area__hint" data-testid="agents-clients-summary">{presenceSummary(rows, locale)}</p>
        <SegmentedTabs label={text(locale, "Show clients", "Clients anzeigen")} idPrefix="agents-clients" testId="agents-clients-filter" value={filter}
          onChange={(key) => setFilter(key === "all" ? "all" : "active")}
          tabs={[{ key: "active", label: text(locale, "Open sessions", "Offene Sitzungen"), count: running.length },
            { key: "all", label: text(locale, "All", "Alle"), count: rows.length }]} />
      </div>
      {shown.length ? (
        <DataTable<ConnectedClient>
          label={text(locale, "Connected clients", "Verbundene Clients")}
          testId="agents-clients-table"
          rows={shown}
          rowKey={(client) => client.id}
          columns={columns}
          rowMenu={removable ? (client) => (
            <ActionMenu row={{ objectName: clientObjectName(client, locale) }}
              items={[{ label: text(locale, "Remove…", "Entfernen…"), danger: true, onSelect: () => askRemove(client) }]} />
          ) : undefined}
        />
      ) : <p className="admin-panel__empty-state" data-testid="agents-clients-none-active">{text(locale,
        "No open sessions. Choose All to see stopped sessions.", "Keine offenen Sitzungen. Wählen Sie „Alle“, um beendete Sitzungen zu sehen.")}</p>}
      {dialog}
    </>
  );
}

// Only detector names and counts, never the data; the badge clears when the user starts a new conversation.
function SensitiveBadge({ client }: { client: ConnectedClient }) {
  const badge = sensitivityBadge(client.sensitive, useLocale());
  if (!badge) return <>—</>;
  return <span className="work-badge work-badge--running" title={badge.title}>{badge.label}</span>;
}

function Bar({ bar }: { bar: AllowanceBar | null }) {
  const locale = useLocale();
  if (!bar) return null;
  return (
    <div className="agents-allowance" data-testid="agents-allowance-bar">
      <span className="agents-allowance__label">{bar.label} {bar.pct}%</span>
      <span className="agents-allowance__track" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={bar.width}
        aria-label={text(locale, `${bar.label} allowance used`, `${bar.label}: verbrauchtes Kontingent`)}>
        <span className={`agents-allowance__fill agents-allowance__fill--${bar.tone}`} style={{ width: `${bar.width}%` }} />
      </span>
      {bar.resets ? <span className="agents-allowance__reset">{bar.resets}</span> : null}
    </div>
  );
}
