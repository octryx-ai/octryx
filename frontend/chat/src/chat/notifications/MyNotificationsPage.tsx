import { useCallback, useEffect, useState } from "react";

import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { text, useLocale, type Locale } from "../../i18n/index";
import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { PageHeader } from "../../layout/PageHeader";
import { StatusLabel } from "../../layout/StatusLabel";
import { loadSubscriptions, removeSubscription, saveSubscription, sendTest } from "../../features/notifications/problemAlertsApi";
import {
  ALERT_CHANNELS,
  channelInfo,
  personalChannelOn,
  personalProblemSubscription,
  problemSubscriptionRequest,
  withActive,
  type AlertChannel,
  type AlertChannelInfo,
  type NotificationSubscription,
} from "../../features/notifications/problemAlertsModel";
import {
  alertChannelText,
  alertProblem,
  alertProblemText,
  channelAlertsText,
  problemEventText,
  testSentText,
  type AlertProblem,
} from "../../features/notifications/problemAlertsText";
import { ChannelAlertForm, RemoveAlertDialog } from "./MyNotificationDialogs";
import "../../features/notifications/problemAlerts.css";

// My settings › Notifications: how the signed-in person hears about run and device problems. In-app (the bell, the
// companion and the phone) is always on; email, Slack and Teams are the person's own notification subscriptions to
// problem.raised. Each is its own switch: the global channel preferences gate only "*" subscriptions and
// are never touched here.

type Row = { key: "in_app" } | { key: AlertChannel; info: AlertChannelInfo; subscription: NotificationSubscription | null };

export function MyNotificationsPage() {
  const locale = useLocale();
  const state = useMyNotifications();
  const { subscriptions, problem, testSent, busy, editing, setEditing, removing, setRemoving, removeProblem, setRemoveProblem,
    subscriptionOf } = state;
  const { toggle, save, test, confirmRemove } = notificationActions(state);
  const editingInfo = editing ? channelInfo(editing) : null;
  const eventLabel = problemEventText(locale);

  return (
    <>
      <div className="admin-panel__header">
        <PageHeader eyebrow={text(locale, "My settings", "Meine Einstellungen")}
          title={text(locale, "Notifications", "Benachrichtigungen")}
          purpose={text(locale, "How you hear about runs and device jobs that are stuck or failed.",
            "Wie Sie von Läufen und Geräteaufträgen erfahren, die hängen oder fehlgeschlagen sind.")} />
      </div>
      <div className="admin-panel__body">
        <div className="admin-panel__stack">
          {problem ? <p className="work-area__error" role="alert">{alertProblemText(locale, problem)}</p> : null}
          {testSent ? <p className="alerts__notice" role="status" data-testid="alerts-notice">{testSentText(locale)}</p> : null}
          <section className="admin-panel__card my-alerts" data-testid="my-problem-alerts">
            <div className="admin-panel__section-header"><span>{eventLabel}</span></div>
            <DataTable<Row>
              label={eventLabel}
              testId="my-problem-alerts-table"
              rows={channelRows(subscriptionOf)}
              rowKey={(row) => row.key}
              loading={subscriptions === null && !problem}
              loadingLabel="alert settings"
              columns={channelColumns(locale, busy, toggle)}
              rowMenu={(row) => (row.key === "in_app"
                ? null
                : channelMenu(locale, row, { setEditing, test, setRemoveProblem, setRemoving }))}
            />
          </section>
        </div>
      </div>
      {editingInfo ? (
        <ChannelAlertForm
          info={editingInfo}
          subscription={subscriptionOf(editingInfo.key)}
          onClose={() => setEditing(null)}
          onSave={(target, channelConfigId) => save(editingInfo.key, target, channelConfigId)}
        />
      ) : null}
      {removing ? (
        <RemoveAlertDialog
          subscription={removing}
          problem={removeProblem}
          onCancel={() => setRemoving(null)}
          onConfirm={() => void confirmRemove()}
        />
      ) : null}
    </>
  );
}

// The person's own subscriptions, loaded once, and the page's switches, form and confirmation state.
function useMyNotifications() {
  const [subscriptions, setSubscriptions] = useState<NotificationSubscription[] | null>(null);
  const [problem, setProblem] = useState<AlertProblem | null>(null);
  const [testSent, setTestSent] = useState(false);
  const [busy, setBusy] = useState<AlertChannel | null>(null);
  const [editing, setEditing] = useState<AlertChannel | null>(null);
  const [removing, setRemoving] = useState<NotificationSubscription | null>(null);
  const [removeProblem, setRemoveProblem] = useState<AlertProblem | null>(null);

  const reload = useCallback(async () => {
    setSubscriptions(await loadSubscriptions("personal"));
  }, []);

  useEffect(() => {
    reload().catch((reason) => setProblem(alertProblem(reason)));
  }, [reload]);

  const subscriptionOf = (channel: AlertChannel) => personalProblemSubscription(subscriptions ?? [], channel);
  return { subscriptions, problem, setProblem, testSent, setTestSent, busy, setBusy, editing, setEditing, removing, setRemoving,
    removeProblem, setRemoveProblem, reload, subscriptionOf };
}

function notificationActions({ subscriptionOf, setEditing, setBusy, setProblem, setTestSent, reload, removing, setRemoving,
  setRemoveProblem }: ReturnType<typeof useMyNotifications>) {
  const toggle = async (channel: AlertChannel) => {
    const subscription = subscriptionOf(channel);
    if (!subscription) { setEditing(channel); return; }
    setBusy(channel);
    setProblem(null);
    setTestSent(false);
    try {
      await saveSubscription("personal", withActive(subscription, !subscription.is_active), subscription.id);
      await reload();
    } catch (reason) {
      setProblem(alertProblem(reason));
    } finally {
      setBusy(null);
    }
  };

  // Resolves null when saved, else the server's message for the form ("" when it gave none).
  const save = async (channel: AlertChannel, target: string, channelConfigId: number | null): Promise<string | null> => {
    const subscription = subscriptionOf(channel);
    try {
      const body = problemSubscriptionRequest(
        { channel, target, projectId: subscription?.project_id ?? null, channelConfigId, active: true },
        subscription,
      );
      await saveSubscription("personal", body, subscription?.id);
      await reload();
      return null;
    } catch (reason) {
      return alertProblem(reason).detail ?? "";
    }
  };

  const test = async (subscription: NotificationSubscription) => {
    setProblem(null);
    setTestSent(false);
    try {
      await sendTest("personal", subscription.id);
      setTestSent(true);
    } catch (reason) {
      setProblem(alertProblem(reason));
    }
  };

  const confirmRemove = async () => {
    if (!removing) return;
    setRemoveProblem(null);
    try {
      await removeSubscription("personal", removing.id);
      setRemoving(null);
      await reload();
    } catch (reason) {
      setRemoveProblem(alertProblem(reason));
    }
  };

  return { toggle, save, test, confirmRemove };
}

type ChannelRow = Exclude<Row, { key: "in_app" }>;

function channelRows(subscriptionOf: (channel: AlertChannel) => NotificationSubscription | null): Row[] {
  return [
    { key: "in_app" },
    ...ALERT_CHANNELS.map((info) => ({ key: info.key, info, subscription: subscriptionOf(info.key) })),
  ];
}

// problemAlerts.css places these columns by position when a phone shows each channel as a block.
function channelColumns(
  locale: Locale, busy: AlertChannel | null, toggle: (channel: AlertChannel) => Promise<void>,
): DataTableColumn<Row>[] {
  const targetHeader = text(locale, "Sends to", "Geht an");
  return [
    { key: "channel", header: text(locale, "Channel", "Kanal"), nowrap: true,
      render: (row) => (row.key === "in_app" ? text(locale, "In app", "In der App") : alertChannelText(locale, row.info)) },
    { key: "covers", header: text(locale, "What arrives", "Was ankommt"), grow: true,
      render: (row) => (row.key === "in_app"
        ? text(locale, "Problems with your runs and device jobs, in the bell and on your phone",
          "Probleme mit Ihren Läufen und Geräteaufträgen, in der Glocke und auf Ihrem Telefon")
        : text(locale, "Problems in your runs and in the Workspaces you administer",
          "Probleme in Ihren Läufen und in den Arbeitsbereichen, die Sie verwalten")) },
    { key: "target", header: targetHeader, clip: "18rem",
      render: (row) => (
        <span className="my-alerts__target" data-label={targetHeader}>
          {row.key === "in_app"
            ? "Octryx"
            : row.subscription
              ? <span className="alerts__target" title={row.subscription.target}>{row.subscription.target}</span>
              : <span className="alerts__muted">{text(locale, "Not set up", "Nicht eingerichtet")}</span>}
        </span>
      ) },
    { key: "state", header: text(locale, "On", "Ein"), nowrap: true, align: "end",
      render: (row) => (row.key === "in_app"
        ? <StatusLabel label={text(locale, "Always on", "Immer ein")} tone="neutral" />
        : <ChannelSwitch label={channelAlertsText(locale, row.info)}
            on={personalChannelOn(row.subscription)}
            busy={busy === row.key} onToggle={() => void toggle(row.key)} />) },
  ];
}

function channelMenu(locale: Locale, { key, info, subscription }: ChannelRow, { setEditing, test, setRemoveProblem, setRemoving }: {
  setEditing: (channel: AlertChannel) => void;
  test: (subscription: NotificationSubscription) => Promise<void>;
  setRemoveProblem: (problem: AlertProblem | null) => void;
  setRemoving: (subscription: NotificationSubscription | null) => void;
}) {
  const edit = {
    label: subscription ? text(locale, "Change where it goes…", "Ziel ändern…") : text(locale, "Set up…", "Einrichten…"),
    onSelect: () => setEditing(key),
  };
  return (
    <ActionMenu
      row={{ objectName: channelAlertsText(locale, info) }}
      items={subscription ? [
        edit,
        { label: text(locale, "Send test", "Test senden"), onSelect: () => void test(subscription) },
        { label: text(locale, "Remove…", "Entfernen…"), danger: true,
          onSelect: () => { setRemoveProblem(null); setRemoving(subscription); } },
      ] : [edit]}
    />
  );
}

function ChannelSwitch({ label, on, busy, onToggle }: { label: string; on: boolean; busy: boolean; onToggle: () => void }) {
  return (
    <span
      className={`toggle-switch ${on ? "toggle-switch--on" : ""}`}
      role="switch"
      aria-checked={on}
      aria-label={label}
      aria-disabled={busy}
      tabIndex={0}
      onClick={() => { if (!busy) onToggle(); }}
      onKeyDown={(event) => {
        if (event.key === " " || event.key === "Enter") {
          event.preventDefault();
          if (!busy) onToggle();
        }
      }}
    />
  );
}
