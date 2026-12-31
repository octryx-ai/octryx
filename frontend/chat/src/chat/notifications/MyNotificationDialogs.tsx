// The form and the confirmation of My settings › Notifications.
import { ConfirmDialog } from "../../features/confirm/ConfirmDialog";
import { ProblemAlertForm } from "../../features/notifications/ProblemAlertForm";
import { channelInfo, type AlertChannelInfo, type NotificationSubscription } from "../../features/notifications/problemAlertsModel";
import { alertProblemText, channelAlertsText, type AlertProblem } from "../../features/notifications/problemAlertsText";
import { text, useLocale, type Locale } from "../../i18n/index";

export function ChannelAlertForm({ info, subscription, onClose, onSave }: {
  info: AlertChannelInfo;
  subscription: NotificationSubscription | null;
  onClose: () => void;
  onSave: (target: string, channelConfigId: number | null) => Promise<string | null>;
}) {
  const locale = useLocale();
  const alerts = channelAlertsText(locale, info);
  return (
    <ProblemAlertForm
      title={alerts}
      fixedChannel={info.key}
      initial={subscription}
      primaryLabel={subscription ? text(locale, "Save", "Speichern") : text(locale, `Turn on ${alerts}`, `${alerts} einschalten`)}
      onClose={onClose}
      onSave={(draft) => onSave(draft.target, draft.channelConfigId)}
    />
  );
}

function removeTitle(locale: Locale, { channel_type: channel }: NotificationSubscription): string {
  const info = channelInfo(channel);
  const alerts = info ? channelAlertsText(locale, info) : text(locale, "these alerts", "Diese Benachrichtigungen");
  return text(locale, `Remove ${alerts}?`, `${alerts} entfernen?`);
}

export function RemoveAlertDialog({ subscription, problem, onCancel, onConfirm }: {
  subscription: NotificationSubscription; problem: AlertProblem | null; onCancel: () => void; onConfirm: () => void;
}) {
  const locale = useLocale();
  return (
    <ConfirmDialog
      title={removeTitle(locale, subscription)}
      confirmLabel={text(locale, "Remove", "Entfernen")}
      error={problem && alertProblemText(locale, problem)}
      onCancel={onCancel}
      onConfirm={onConfirm}
    >
      <span>
        {text(locale, "Problems are no longer sent to ", "Probleme werden nicht mehr gesendet an ")}
        <code>{subscription.target}</code>.
      </span>
    </ConfirmDialog>
  );
}
