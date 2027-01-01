import { OpsRefresh } from "./OpsRefresh";
import { useOpsText, statusText } from "./opsText";
import { Badge, Segmented, WorkspaceSelect, type ProjectOption } from "./obUi";
import { formatDuration, formatMoney, formatTime } from "./obFormat";
import { listClass, openRowProps } from "./obRows";
import { ResetFilters } from "./obList";
import { outcomeLabel, outcomeTone, RUN_OUTCOMES, RUN_SOURCES, RUN_WINDOWS, toolsLabel, windowLabel, type RunRow } from "./runsModel";
import type { RunsPageState } from "./useRunsPage";

function CostCell({ row }: { row: RunRow }) {
  const t = useOpsText();
  if (row.cost_state === "unpriced") return <Badge tone="attention">{t("! unpriced", "! ohne Preis")}</Badge>;
  if (row.cost_state === "not_billed") return <span className="ob-muted">{t("seat", "Lizenz")}</span>;
  return <>{formatMoney(row.cost)}</>;
}

// Search, Workspace, source, outcome and window; every filter change goes back to page 1.
export function RunsToolbar({ state, projects }: { state: RunsPageState; projects: ProjectOption[] }) {
  const t = useOpsText();
  const { view, change, reset, filtered, list } = state;
  return (
    <div className="ob-toolbar">
      <input
        className="admin-users__toolbar-input"
        type="search"
        aria-label={t("Search runs", "Läufe durchsuchen")}
        placeholder={t("Search user, agent, workflow", "Benutzer, Agent oder Workflow suchen")}
        value={view.query}
        onChange={(event) => change({ query: event.target.value })}
      />
      <WorkspaceSelect projects={projects} value={view.workspaceId} onChange={(workspaceId) => change({ workspaceId })} />
      <select
        className="admin-users__toolbar-select"
        aria-label={t("Source", "Quelle")}
        value={view.source}
        onChange={(event) => change({ source: event.target.value })}
      >
        <option value="">{t("All sources", "Alle Quellen")}</option>
        {RUN_SOURCES.map((item) => (
          <option key={item} value={item}>{statusText(item)}</option>
        ))}
      </select>
      <select
        className="admin-users__toolbar-select"
        aria-label={t("Outcome", "Ergebnis")}
        value={view.outcome}
        onChange={(event) => change({ outcome: event.target.value })}
      >
        <option value="">{t("All outcomes", "Alle Ergebnisse")}</option>
        {RUN_OUTCOMES.map((item) => (
          <option key={item} value={item}>{outcomeLabel(item)}</option>
        ))}
      </select>
      <Segmented label={t("Window", "Zeitraum")} options={RUN_WINDOWS.map((item) => ({ ...item, label: t(item.label, item.value === 168 ? "7 T." : `${item.value} Std.`) }))} value={view.windowHours} onChange={(windowHours) => change({ windowHours })} />
      <OpsRefresh busy={list.loading} onRefresh={() => void list.reload()} />
      {/* With no hit the empty row offers the reset. */}
      <ResetFilters shown={filtered && Boolean(list.data?.items.length)} onReset={reset} />
    </div>
  );
}

// One row per run; a row opens the run drawer.
export function RunsTable({ state, onOpen }: { state: RunsPageState; onOpen: (row: RunRow) => void }) {
  const t = useOpsText();
  const { list: { data, current }, filtered, reset } = state;
  return (
    <table className={listClass(current)} aria-label={t("Runs", "Läufe")} aria-busy={!current}>
      <thead>
        <tr>
          <th>{t("Time", "Zeit")}</th>
          <th>{t("Workspace · user", "Workspace · Benutzer")}</th>
          <th>{t("Agent / workflow", "Agent / Workflow")}</th>
          <th>{t("Source", "Quelle")}</th>
          <th>{t("Outcome", "Ergebnis")}</th>
          <th className="ob-num">{t("Tools", "Werkzeuge")}</th>
          <th className="ob-num">{t("Duration", "Dauer")}</th>
          <th className="ob-num">{t("Cost", "Kosten")}</th>
        </tr>
      </thead>
      <tbody>
        {(data?.items ?? []).map((row) => (
          <tr key={row.run_key} {...openRowProps(row.run_key, () => onOpen(row))}>
            <td data-label={t("Time", "Zeit")}>{formatTime(row.time)}</td>
            <td data-label={t("Workspace · user", "Workspace · Benutzer")}>
              <div>
                <div className="ob-name">{row.workspace_name ?? t("No Workspace", "Kein Workspace")}</div>
                <div className="ob-sub">{row.user_name ?? "–"}</div>
              </div>
            </td>
            <td data-label={t("Agent / workflow", "Agent / Workflow")}>{row.agent_label ?? "Chat"}</td>
            <td data-label={t("Source", "Quelle")}><Badge tone="neutral">{statusText(row.source)}</Badge></td>
            <td data-label={t("Outcome", "Ergebnis")}><Badge tone={outcomeTone(row.outcome)}>{outcomeLabel(row.outcome)}</Badge></td>
            <td data-label={t("Tools", "Werkzeuge")} className="ob-num">{toolsLabel(row)}</td>
            <td data-label={t("Duration", "Dauer")} className="ob-num">{formatDuration(row.duration_ms)}</td>
            <td data-label={t("Cost", "Kosten")} className="ob-num"><CostCell row={row} /></td>
          </tr>
        ))}
        {data && current && !data.items.length ? (
          <tr>
            <td colSpan={8} className="admin-panel__cell--muted ob-empty">
              {filtered ? t("No runs match these filters in ", "Keine passenden Läufe in ") : t("No runs in ", "Keine Läufe in ")}{windowLabel(data.window_hours)}.{" "}
              <ResetFilters shown={filtered} onReset={reset} />
            </td>
          </tr>
        ) : null}
      </tbody>
    </table>
  );
}
