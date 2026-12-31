import { useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { rotateMcpToken, type PluginInstall } from "../../../features/plugins/pluginsApi";
import { pluginErrorView } from "./pluginsModel";

// The token this Workspace's calls to the plugin's MCP servers carry: issued when the plugin is switched on, shown
// once, replaced here; switching the plugin off deletes it.
export function PluginMcpToken({ install, canEdit, issued }: { install: PluginInstall; canEdit: boolean; issued?: string | null }) {
  const locale = useLocale();
  const [token, setToken] = useState<string | null>(issued ?? null);
  const isSet = Boolean(token) || Boolean(install.mcp_token_set);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const replace = async () => {
    if (isSet && !window.confirm(t(locale, "Replace the MCP token? The current one stops at once; the companion service needs the new one.",
      "MCP-Token ersetzen? Das aktuelle gilt sofort nicht mehr; der Begleitdienst benötigt das neue."))) return;
    setBusy(true);
    setError(null);
    try {
      setToken((await rotateMcpToken(install.plugin, install.workspace_id ?? "")).mcp_token);
    } catch (failure) {
      setError(pluginErrorView(failure, locale).text);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="plg-stack" data-testid="plugin-mcp-token">
      <p className="plg-muted">{t(locale,
        "The plugin's companion service answers only calls with this Workspace's token. Put it into the service's configuration; another Workspace has its own.",
        "Der Begleitdienst des Plugins beantwortet nur Aufrufe mit dem Token dieses Workspace. Tragen Sie es in die Konfiguration des Dienstes ein; jeder Workspace hat ein eigenes.")}</p>
      {token ? (
        <p data-testid="plugin-mcp-token-value">{t(locale, "MCP token, shown only now:", "MCP-Token, nur jetzt sichtbar:")} <code className="plg-mono">{token}</code></p>
      ) : isSet ? null : <p className="plg-muted">{t(locale, "No token: the plugin's tools refuse until one is issued.",
        "Kein Token: Die Tools des Plugins verweigern den Dienst, bis eines ausgestellt ist.")}</p>}
      {canEdit ? (
        <button type="button" className="admin-panel__button" disabled={busy} onClick={replace}>
          {isSet ? t(locale, "Replace the MCP token", "MCP-Token ersetzen") : t(locale, "Issue an MCP token", "MCP-Token ausstellen")}
        </button>
      ) : null}
      {error ? <p className="plg-error" role="alert">{error}</p> : null}
    </div>
  );
}
