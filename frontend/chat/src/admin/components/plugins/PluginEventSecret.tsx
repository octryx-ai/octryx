import { useState } from "react";

import { issueEventSecret, pluginEventsPath, type PluginInstall } from "./pluginsApi";
import { pluginErrorView } from "./pluginsModel";

// The events a plugin may push into this Workspace's flows, and its event secret: issued here, shown once, replaced by
// a new one; switching the plugin off deletes it.
export function PluginEventSecret({ install, canEdit }: { install: PluginInstall; canEdit: boolean }) {
  const [secret, setSecret] = useState<string | null>(null);
  const isSet = Boolean(secret) || Boolean(install.event_secret_set);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const issue = async () => {
    if (isSet && !window.confirm("Replace the event secret? The current one stops at once; the plugin needs the new one.")) return;
    setBusy(true);
    setError(null);
    try {
      setSecret((await issueEventSecret(install.id)).event_secret);
    } catch (failure) {
      setError(pluginErrorView(failure).text);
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
      <p className="plg-muted">The plugin sends them to <code className="plg-mono">{pluginEventsPath(install.id)}</code>, signed with
        this Workspace's event secret.</p>
      {secret ? (
        <p data-testid="plugin-event-secret-value">Event secret, shown only now: <code className="plg-mono">{secret}</code></p>
      ) : null}
      {canEdit ? (
        <button type="button" className="admin-panel__button" disabled={busy} onClick={issue}>
          {isSet ? "Replace the event secret" : "Issue an event secret"}
        </button>
      ) : null}
      {error ? <p className="plg-error" role="alert">{error}</p> : null}
    </div>
  );
}
