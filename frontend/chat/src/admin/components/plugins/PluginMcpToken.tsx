import { useState } from "react";

import { rotateMcpToken, type PluginInstall } from "./pluginsApi";
import { pluginErrorView } from "./pluginsModel";

// The token this Workspace's calls to the plugin's MCP servers carry: issued when the plugin is switched on, shown
// once, replaced here; switching the plugin off deletes it.
export function PluginMcpToken({ install, canEdit, issued }: { install: PluginInstall; canEdit: boolean; issued?: string | null }) {
  const [token, setToken] = useState<string | null>(issued ?? null);
  const isSet = Boolean(token) || Boolean(install.mcp_token_set);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const replace = async () => {
    if (isSet && !window.confirm("Replace the MCP token? The current one stops at once; the companion service needs the new one.")) return;
    setBusy(true);
    setError(null);
    try {
      setToken((await rotateMcpToken(install.plugin, install.workspace_id ?? "")).mcp_token);
    } catch (failure) {
      setError(pluginErrorView(failure).text);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="plg-stack" data-testid="plugin-mcp-token">
      <p className="plg-muted">The plugin's companion service answers only calls with this Workspace's token. Put it
        into the service's configuration; another Workspace has its own.</p>
      {token ? (
        <p data-testid="plugin-mcp-token-value">MCP token, shown only now: <code className="plg-mono">{token}</code></p>
      ) : isSet ? null : <p className="plg-muted">No token: the plugin's tools refuse until one is issued.</p>}
      {canEdit ? (
        <button type="button" className="admin-panel__button" disabled={busy} onClick={replace}>
          {isSet ? "Replace the MCP token" : "Issue an MCP token"}
        </button>
      ) : null}
      {error ? <p className="plg-error" role="alert">{error}</p> : null}
    </div>
  );
}
