import { useCallback, useEffect, useState } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { SubTabs } from "../../../features/settingsKit/SettingsKit";
import "../../../features/settingsKit/settingsKit.css";
import { ApprovalPolicyDrawer } from "./ApprovalPolicyDrawer";
import { ApprovalsTab, type Editing } from "./ApprovalsTab";
import type { ApprovalPolicy, ToolApprovals } from "./toolApprovalsModel";
import { readToolApprovals, workspaceApprovalBody } from "./toolApprovalsModel";

const PATH = "/api/v1/admin/tool-approvals";
type Tab = "approvals" | "mcp";

const TOOL_INVALID = "tool_approval_tool_invalid";

function saveProblemText(code: string, locale: Locale): string {
  const reasons: Record<string, string> = {
    tool_approval_risk_unknown: t(locale, "a risk is not known", "ein Risiko ist nicht bekannt"),
    [TOOL_INVALID]: t(locale, "a tool name is not valid", "ein Werkzeugname ist ungültig"),
    tool_approval_mode_invalid: t(locale, "the mode is not inherit or add", "der Modus ist weder Erben noch Ergänzen"),
  };
  return `${t(locale, "Not saved", "Nicht gespeichert")}: ${reasons[code] ?? t(locale, "the request was refused", "die Anfrage wurde abgelehnt")}.`;
}

/** The PUT of the platform default or of one Workspace's approvals; the answer is the whole page payload. */
function saveApproval(editing: Editing, mode: "inherit" | "add", policy: ApprovalPolicy) {
  return editing.kind === "default"
    ? readJson<unknown>(`${PATH}/default`, { method: "PUT", body: JSON.stringify(policy) })
    : readJson<unknown>(`${PATH}/workspaces/${encodeURIComponent(editing.row.id)}`, {
      method: "PUT", body: JSON.stringify(workspaceApprovalBody(mode, policy)),
    });
}

// Settings → Security → "Tool & approval policies": which tool calls stop and wait for a person —
// the platform default and each Workspace's additions — plus a read-only overview of the MCP servers each Workspace
// allows (declared in the Workspace's Connectors). Forbidden actions are Policies; who approves is the Approval rule.
export function ToolApprovalsPage() {
  const { openAdminTab } = useAdminNavigation();
  const locale = useLocale();
  const [data, setData] = useState<ToolApprovals | null>(null);
  const [problem, setProblem] = useState<"forbidden" | "failed" | null>(null);
  const [tab, setTab] = useState<Tab>("approvals");
  const [editing, setEditing] = useState<Editing | null>(null);
  const [busy, setBusy] = useState(false);
  // The refused save's code ("" when the server sent none).
  const [saveProblem, setSaveProblem] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(readToolApprovals(await readJson<unknown>(PATH)));
    } catch (error) {
      setProblem((error as { status?: number }).status === 403 ? "forbidden" : "failed");
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  if (problem) return <p className="sk-err" role="alert">{approvalLoadError(problem, locale)}</p>;
  if (!data) return <p className="sk-hint" role="status">{t(locale, "Loading tool approvals…", "Werkzeugfreigaben werden geladen…")}</p>;

  const save = async (mode: "inherit" | "add", policy: ApprovalPolicy) => {
    if (!editing) return;
    setBusy(true);
    setSaveProblem(null);
    try {
      setData(readToolApprovals(await saveApproval(editing, mode, policy)));
      setEditing(null);
    } catch (error) {
      setSaveProblem((error as { code?: string }).code ?? "");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="sk-page" data-testid="tool-approvals">
      <SubTabs value={tab} onChange={setTab} label={t(locale, "Tool & approval policies", "Werkzeuge und Freigaben")}
        tabs={[{ id: "approvals", label: t(locale, "Approvals", "Freigaben") }, { id: "mcp", label: t(locale, "MCP servers (overview)", "MCP-Server (Übersicht)") }]} />
      {tab === "approvals" ? (
        <ApprovalsTab data={data} onEdit={(next) => { setSaveProblem(null); setEditing(next); }} />
      ) : (
        <McpOverview mcp={data.mcp} onOpenServers={() => openAdminTab("mcp")} />
      )}
      {editing ? (
        <ApprovalPolicyDrawer title={editing.kind === "default" ? t(locale, "Platform default", "Plattformstandard") : editing.row.name} workspace={editing.kind === "workspace"}
          mode={editing.kind === "default" ? "add" : editing.row.mode} policy={editing.kind === "default" ? data.defaults : editing.row.own}
          defaults={data.defaults} risks={data.risks} tools={data.tools} busy={busy} problem={saveProblem === null ? null : saveProblemText(saveProblem, locale)}
          toolRefused={saveProblem === TOOL_INVALID}
          onClose={() => setEditing(null)} onSave={(mode, policy) => void save(mode, policy)} />
      ) : null}
    </div>
  );
}

function McpOverview({ mcp, onOpenServers }: { mcp: ToolApprovals["mcp"]; onOpenServers: () => void }) {
  const locale = useLocale();
  const workspace = t(locale, "Workspace", "Arbeitsbereich");
  return (
    <div className="sk-page">
      {mcp.servers.length === 0 ? (
        <p className="sk-hint">{t(locale, "No MCP server is registered.", "Kein MCP-Server registriert.")}{" "}
          <button type="button" className="sk-link" onClick={onOpenServers}>{t(locale, "Open MCP servers", "MCP-Server öffnen")}</button>
        </p>
      ) : (
        <table className="admin-panel__table sk-cards" data-testid="approval-mcp">
          <thead><tr><th>{workspace}</th>{mcp.servers.map((server) => <th key={server}>{server}</th>)}</tr></thead>
          <tbody>
            {mcp.workspaces.map((row) => (
              <tr key={row.id}>
                <td data-label={workspace}>{row.name}</td>
                {mcp.servers.map((server) => (
                  <td key={server} data-label={server}>
                    {row.servers[server] ? <span className="work-badge work-badge--active">{t(locale, "On", "Ein")}</span> : <span className="work-badge work-badge--neutral">{t(locale, "Off", "Aus")}</span>}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function approvalLoadError(problem: "forbidden" | "failed", locale: Locale) {
  return problem === "forbidden"
    ? t(locale, "Only platform admins can see tool approvals.", "Nur Plattform-Admins können Werkzeugfreigaben sehen.")
    : t(locale, "Tool approvals could not be loaded.", "Werkzeugfreigaben konnten nicht geladen werden.");
}
