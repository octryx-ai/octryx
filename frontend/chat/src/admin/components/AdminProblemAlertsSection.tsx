import { useCallback, useEffect, useState } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { EmptyLine } from "../../layout/EmptyLine";
import { StatusLabel } from "../../layout/StatusLabel";
import { useAdminNavigation } from "../../features/navigation/adminNavigation";
import { ProblemAlertForm, type ProblemAlertDraft } from "../../features/notifications/ProblemAlertForm";
import { loadSubscriptions, removeSubscription, saveSubscription, sendTest } from "../../features/notifications/problemAlertsApi";
import {
  problemSubscriptionRequest,
  withActive,
  workspaceAlertState,
  workspaceProblemSubscriptions,
  type NotificationSubscription,
} from "../../features/notifications/problemAlertsModel";
import {
  alertProblem,
  alertProblemText,
  alertStateText,
  channelTypeText,
  testSentText,
  type AlertProblem,
} from "../../features/notifications/problemAlertsText";
import "../../features/notifications/problemAlerts.css";
import { ConfirmDialog } from "../../features/confirm/ConfirmDialog";
import type { AdminChannelRow, ProjectOptionRow } from "./channelTypes";
import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import "../../features/settingsKit/adminChannels.css";

// Connections › Channels › Problem alerts: where a Workspace's run and device problems (problem.raised) are
// sent by email, Slack or Microsoft Teams. Each row is a Workspace notification subscription
// (/admin/notification-subscriptions with no person). Outbound webhooks for problem.raised and
// problem.cleared stay on the Webhooks page; this page links there.

type Props = {
  channels: AdminChannelRow[];
  projects: ProjectOptionRow[];
};

// The page's state and actions: the Workspace subscriptions, the open form and the remove confirmation.
// Failures are kept without words, so they are worded in the current language when shown.
function useProblemAlerts() {
  const [all, setAll] = useState<NotificationSubscription[] | null>(null);
  const [error, setError] = useState<AlertProblem | null>(null);
  const [testSent, setTestSent] = useState(false);
  // null: closed; "new": the add form; else the subscription being edited.
  const [editing, setEditing] = useState<NotificationSubscription | "new" | null>(null);
  const [removing, setRemoving] = useState<NotificationSubscription | null>(null);
  const [removeError, setRemoveError] = useState<AlertProblem | null>(null);

  const reload = useCallback(async () => {
    setAll(await loadSubscriptions("workspace"));
  }, []);

  useEffect(() => {
    reload().catch((reason) => setError(alertProblem(reason)));
  }, [reload]);

  const run = async (work: () => Promise<void>, isTest = false) => {
    setError(null);
    setTestSent(false);
    try {
      await work();
      setTestSent(isTest);
      await reload();
    } catch (reason) {
      setError(alertProblem(reason));
    }
  };

  const save = async (draft: ProblemAlertDraft): Promise<string | null> => {
    const base = editing && editing !== "new" ? editing : null;
    try {
      await saveSubscription("workspace", problemSubscriptionRequest(draft, base), base?.id);
      await reload();
      return null;
    } catch (reason) {
      return alertProblem(reason).detail ?? "";
    }
  };

  const confirmRemove = async () => {
    if (!removing) return;
    setRemoveError(null);
    try {
      await removeSubscription("workspace", removing.id);
      setRemoving(null);
      await reload();
    } catch (reason) {
      setRemoveError(alertProblem(reason));
    }
  };

  return { all, error, testSent, editing, setEditing, removing, setRemoving, removeError, setRemoveError, run, save, confirmRemove };
}

type ProblemAlertsState = ReturnType<typeof useProblemAlerts>;

function problemAlertColumns(
  locale: Locale,
  channels: AdminChannelRow[],
  workspaceName: (id: string | null) => string,
  connectionName: (row: NotificationSubscription) => string,
): DataTableColumn<NotificationSubscription>[] {
  return [
    { key: "workspace", header: text(locale, "Workspace", "Arbeitsbereich"), nowrap: true, render: (row) => workspaceName(row.project_id) },
    { key: "channel", header: text(locale, "Channel", "Kanal"), nowrap: true, render: (row) => channelTypeText(locale, row.channel_type) },
    { key: "target", header: text(locale, "Sends to", "Sendet an"), grow: true, clip: "18rem",
      render: (row) => <span className="alerts__target" title={row.target}>{row.target}</span> },
    { key: "via", header: text(locale, "Through", "Über"), clip: "14rem", render: connectionName },
    { key: "state", header: text(locale, "State", "Status"), nowrap: true, render: (row) => {
      const state = workspaceAlertState(row, channels);
      const channel = channelTypeText(locale, row.channel_type);
      return <StatusLabel label={alertStateText(locale, state)} tone={state === "Needs configuration" ? "attention" : "neutral"}
        title={state === "Needs configuration" ? text(locale, `No enabled ${channel} channel can send this.`,
          `Kein aktivierter Kanal für ${channel} kann dies senden.`) : undefined} />;
    } },
  ];
}

function problemAlertMenu(
  locale: Locale, row: NotificationSubscription, alerts: ProblemAlertsState, workspaceName: (id: string | null) => string,
) {
  const { setEditing, run, setRemoveError, setRemoving } = alerts;
  const channel = channelTypeText(locale, row.channel_type);
  const workspace = workspaceName(row.project_id);
  return (
    <ActionMenu
      row={{ objectName: text(locale, `${channel} alert for ${workspace}`, `Meldung per ${channel} für ${workspace}`) }}
      items={[
        { label: text(locale, "Edit…", "Bearbeiten…"), onSelect: () => setEditing(row) },
        { label: text(locale, "Send test", "Test senden"), onSelect: () => void run(() => sendTest("workspace", row.id), true) },
        { label: row.is_active ? text(locale, "Turn off", "Ausschalten") : text(locale, "Turn on", "Einschalten"),
          onSelect: () => void run(() => saveSubscription("workspace", withActive(row, !row.is_active), row.id)) },
        { label: text(locale, "Remove…", "Entfernen…"), danger: true, onSelect: () => { setRemoveError(null); setRemoving(row); } },
      ]}
    />
  );
}

type ProblemAlertDialogsProps = Props & { alerts: ProblemAlertsState; workspaceName: (id: string | null) => string };

function RemoveAlertDialog({ row, alerts, workspaceName }: { row: NotificationSubscription } & Omit<ProblemAlertDialogsProps, keyof Props>) {
  const locale = useLocale();
  const { setRemoving, removeError, confirmRemove } = alerts;
  const channel = channelTypeText(locale, row.channel_type);
  const workspace = workspaceName(row.project_id);
  return (
    <ConfirmDialog
      title={text(locale, `Remove the ${channel} alert for ${workspace}?`, `Meldung per ${channel} für ${workspace} entfernen?`)}
      confirmLabel={text(locale, "Remove alert", "Meldung entfernen")}
      error={removeError ? alertProblemText(locale, removeError) : null}
      onCancel={() => setRemoving(null)}
      onConfirm={() => void confirmRemove()}
    >
      <span>
        {text(locale, "Problems in this Workspace are no longer sent to ", "Probleme in diesem Arbeitsbereich werden nicht mehr an ")}
        <code>{row.target}</code>{text(locale, ".", " gesendet.")}
      </span>
    </ConfirmDialog>
  );
}

function ProblemAlertDialogs({ channels, projects, alerts, workspaceName }: ProblemAlertDialogsProps) {
  const locale = useLocale();
  const { editing, setEditing, removing, save } = alerts;
  const addLabel = text(locale, "Add alert", "Meldung hinzufügen");
  return (
    <>
      {editing ? (
        <ProblemAlertForm
          key={editing === "new" ? "new" : editing.id}
          title={editing === "new" ? addLabel : text(locale, "Edit alert", "Meldung bearbeiten")}
          primaryLabel={editing === "new" ? addLabel : text(locale, "Save", "Speichern")}
          initial={editing === "new" ? null : editing}
          workspaces={projects}
          connections={channels}
          onClose={() => setEditing(null)}
          onSave={save}
        />
      ) : null}
      {removing ? <RemoveAlertDialog row={removing} alerts={alerts} workspaceName={workspaceName} /> : null}
    </>
  );
}

type AlertsTableProps = ProblemAlertDialogsProps & { rows: NotificationSubscription[]; onAdd: () => void };

function ProblemAlertsTable({ channels, alerts, workspaceName, rows, onAdd }: AlertsTableProps) {
  const locale = useLocale();
  const { all, error, editing, setEditing } = alerts;
  const connectionName = (row: NotificationSubscription) => {
    const channel = channelTypeText(locale, row.channel_type);
    if (row.channel_config_id == null) return text(locale, `Any active ${channel} channel`, `Jeder aktive Kanal für ${channel}`);
    return channels.find((item) => item.id === row.channel_config_id)?.name
      ?? `${text(locale, "Channel", "Kanal")} ${row.channel_config_id}`;
  };
  return (
    <DataTable<NotificationSubscription>
      label={text(locale, "Run and device problem alerts", "Meldungen zu Problemen mit Läufen und Geräten")}
      testId="problem-alerts-table"
      rows={rows}
      rowKey={(row) => row.id}
      loading={all === null && !error}
      loadingLabel={text(locale, "problem alerts", "Problemmeldungen")}
      onOpen={(row) => setEditing(row)}
      selectedKey={editing && editing !== "new" ? editing.id : null}
      empty={{
        text: text(locale, "No Workspace sends its problems to a channel yet.", "Noch kein Arbeitsbereich sendet seine Probleme an einen Kanal."),
        action: { label: text(locale, "Add alert", "Meldung hinzufügen"), onClick: onAdd },
      }}
      columns={problemAlertColumns(locale, channels, workspaceName, connectionName)}
      rowMenu={(row) => problemAlertMenu(locale, row, alerts, workspaceName)}
    />
  );
}

export function AdminProblemAlertsSection({ channels, projects }: Props) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const alerts = useProblemAlerts();
  const { all, error, testSent, setEditing } = alerts;

  const workspaceName = (id: string | null) => projects.find((project) => project.id === id)?.name
    ?? text(locale, "Unknown Workspace", "Unbekannter Arbeitsbereich");
  const rows = all ? workspaceProblemSubscriptions(all, (id) => workspaceName(id)) : [];

  const add = () => setEditing("new");
  const shared = { channels, projects, alerts, workspaceName };

  return (
    <div className="admin-channels__targets" data-testid="problem-alerts">
      <div className="admin-panel__section-header">
        <span>{text(locale, "Run and device problems (", "Probleme mit Läufen und Geräten (")}{rows.length})</span>
        <button type="button" className="admin-panel__action-btn" onClick={add} data-testid="problem-alert-add">
          {text(locale, "Add alert", "Meldung hinzufügen")}
        </button>
      </div>
      {error ? <div className="admin-panel__form-error" role="alert">{alertProblemText(locale, error)}</div> : null}
      {testSent ? <p className="alerts__notice" role="status" data-testid="alerts-notice">{testSentText(locale)}</p> : null}
      <ProblemAlertsTable {...shared} rows={rows} onAdd={add} />
      <div className="alerts__footer">
        <EmptyLine
          text={text(locale, "Webhooks can report each problem too, when it appears and when it clears.",
            "Webhooks können ebenfalls jedes Problem melden, wenn es auftritt und wenn es behoben ist.")}
          action={{ label: text(locale, "Open webhooks", "Webhooks öffnen"), onClick: () => openAdminTab("webhooks") }}
          testId="problem-alerts-webhooks"
        />
      </div>
      <ProblemAlertDialogs {...shared} />
    </div>
  );
}
