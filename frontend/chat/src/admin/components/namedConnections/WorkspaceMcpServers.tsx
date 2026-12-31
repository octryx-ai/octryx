import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { useMcpServerAllowance, useMcpServerRows, type ReadJson } from "./useWorkspaceMcpServers";
import "./namedConnections.css";

type Props = {
  projectId: string;
  readJson: ReadJson;
};

// The MCP servers this Workspace can use, next to its connectors' named connections. Registration,
// connection and secrets stay under Admin › Connections › MCP servers; here the Workspace allows a server (runtime WP S6:
// deny-by-default, written into the Workspace's MCP policy). A failed listing shows nothing.
export function WorkspaceMcpServers({ projectId, readJson }: Props) {
  const { openAdminTab } = useAdminNavigation();
  const { allowed, error, toggle } = useMcpServerAllowance(projectId, readJson);
  const rows = useMcpServerRows(projectId, readJson);

  if (rows === null) return null;
  return (
    <section className="admin-panel__stack admin-panel__stack--compact" data-testid="workspace-mcp-servers">
      <div className="admin-panel__section-header">
        <div>
          <span>MCP servers ({rows.length})</span>
          {/* The explanation is in the Workspaces help; here only for assistive technology. */}
          <p className="ds-sr-only">
            MCP servers are registered, connected and bound to secrets under Admin › Connections › MCP servers. A server
            is usable here only after this Workspace allows it.
          </p>
        </div>
        <button type="button" className="admin-panel__action-btn" onClick={() => openAdminTab("mcp")}>
          Manage MCP servers
        </button>
      </div>
      {rows.length === 0 ? (
        <p className="admin-panel__hint">No MCP server is registered for this Workspace or the platform.</p>
      ) : (
        <ul className="named-connections__list">
          {rows.map((row) => (
            <li key={row.key} className="named-connections__row" data-testid="workspace-mcp-server">
              <strong>{row.name}</strong> · {row.scope} · {row.transport} · {row.status}
              {row.key in allowed ? (
                <label className="admin-panel__checkbox">
                  <input type="checkbox" checked={allowed[row.key]} data-testid="workspace-mcp-allow"
                    onChange={(event) => void toggle(row.key, event.target.checked)} />
                  Allowed in this Workspace
                </label>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {error ? <p className="admin-panel__error" role="alert">{error}</p> : null}
    </section>
  );
}
