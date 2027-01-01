import { useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { issueEventSecret, pluginEventsPath, type PluginInstall } from "../../../features/plugins/pluginsApi";
import { pluginErrorView } from "./pluginsModel";

// The events a plugin may push into this Workspace's flows, and its event secret: issued here, shown once, replaced by
// a new one; switching the plugin off deletes it.
export function PluginEventSecret({ install, canEdit }: { install: PluginInstall; canEdit: boolean }) {
  const locale = useLocale();
  const [secret, setSecret] = useState<string | null>(null);
  const isSet = Boolean(secret) || Boolean(install.event_secret_set);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const issue = async () => {
    if (isSet && !window.confirm(t(locale, "Replace the event secret? The current one stops at once; the plugin needs the new one.",
      "Ereignis-Geheimnis ersetzen? Das aktuelle gilt sofort nicht mehr; das Plugin benötigt das neue."))) return;
    setBusy(true);
    setError(null);
    try {
      setSecret((await issueEventSecret(install.id)).event_secret);
    } catch (failure) {
      setError(pluginErrorView(failure, locale).text);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="plg-stack" data-testid="plugin-event-secret">
      <ul className="plg-list">
        {(install.triggers ?? []).map((trigger) => (
          <li key={trigger.type} className="plg-item plg-item--row">
            <span className="plg-item__name">{trigger.title}</span>
            <code className="plg-mono plg-muted">{`plugin:${install.plugin}:${trigger.type}`}</code>
          </li>
        ))}
      </ul>
      <p className="plg-muted">{t(locale, "The plugin sends them to", "Das Plugin sendet sie an")} <code className="plg-mono">{pluginEventsPath(install.id)}</code>
        {t(locale, ", signed with this Workspace's event secret.", ", signiert mit dem Ereignis-Geheimnis dieses Workspace.")}</p>
      {secret ? (
        <p data-testid="plugin-event-secret-value">{t(locale, "Event secret, shown only now:", "Ereignis-Geheimnis, nur jetzt sichtbar:")} <code className="plg-mono">{secret}</code></p>
      ) : null}
      {canEdit ? (
        <button type="button" className="admin-panel__button" disabled={busy} onClick={issue}>
          {isSet ? t(locale, "Replace the event secret", "Ereignis-Geheimnis ersetzen")
            : t(locale, "Issue an event secret", "Ereignis-Geheimnis ausstellen")}
        </button>
      ) : null}
      {error ? <p className="plg-error" role="alert">{error}</p> : null}
    </div>
  );
}
