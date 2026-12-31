// Agents & workflows → Agents: Workspace agents and built-ins with their capability ceiling,
// default workflow, scope and use. Opening an agent shows its page (settings, steps, revision, test); built-ins listed for orientation only have no page.
import { useEffect, useMemo, useState, type KeyboardEvent } from "react";

import { Badge, ClassBadge } from "../agentsWorkflows/awBadges";
import { ActiveFilters, LoadProblem } from "../agentsWorkflows/ListFeedback";
import { useRemembered, useReturnPlace } from "../agentsWorkflows/rememberedState";
import { classText } from "../agentsWorkflows/workflows/workflowsText";
import { useLocale } from "../../../i18n/index";
import { agentsWords } from "./agentsOverviewText";
import "../agentsWorkflows/agentsWorkflows.css";
import "../../../features/settingsKit/adminChannels.css";
import {
  EMPTY_OVERVIEW,
  agentRows,
  filterAgentRows,
  readAgentsOverview,
  workspaceFirst,
  type AgentRow,
  type AgentsOverview,
  type OverviewAgent,
} from "./agentsOverviewModel";

type ReadJsonFn = <T>(input: RequestInfo, init?: RequestInit) => Promise<T>;

type AgentsOverviewPageProps = {
  ctx: Record<string, unknown>;
};

/** Search, capability filter and "New agent". */
function AgentsToolbar({ query, setQuery, ceiling, setCeiling, onNew }: {
  query: string;
  setQuery: (value: string) => void;
  ceiling: string;
  setCeiling: (value: string) => void;
  onNew: () => void;
}) {
  const locale = useLocale();
  const words = agentsWords(locale);
  return (
    <div className="aw-toolbar">
      <input className="admin-users__toolbar-input" value={query} aria-label={words.search}
        placeholder={words.search} onChange={(event) => setQuery(event.target.value)} />
      <select className="admin-users__toolbar-select" value={ceiling} aria-label={words.ceiling}
        onChange={(event) => setCeiling(event.target.value)}>
        <option value="">{words.anyCapability}</option>
        <option value="read_only">{classText(locale, "read_only")}</option>
        <option value="change">{classText(locale, "change")}</option>
        <option value="deliver">{classText(locale, "deliver")}</option>
      </select>
      <span className="aw-toolbar__spacer" />
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
        onClick={onNew}>
        {words.newAgent}
      </button>
    </div>
  );
}

/** Workspace agents open their page by click or Enter; built-in rows have no page. */
function AgentsTable({ rows, usageWindowDays, open, onRowKey }: {
  rows: AgentRow[];
  usageWindowDays: number;
  open: (id: string | null) => void;
  onRowKey: (event: KeyboardEvent, id: string | null) => void;
}) {
  const locale = useLocale();
  const words = agentsWords(locale);
  return (
    <table className="admin-panel__table aw-cards aw-table">
      <thead>
        <tr>
          <th>{words.agent}</th><th>{words.ceiling}</th><th>{words.defaultWorkflow}</th><th>{words.scope}</th>
          <th>{words.usedDays(usageWindowDays)}</th><th>{words.status}</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id ?? `builtin-${row.name}`} tabIndex={row.id ? 0 : undefined}
            className={row.id ? undefined : "aw-row-static"}
            onClick={row.id ? () => open(row.id) : undefined}
            onKeyDown={row.id ? (event) => onRowKey(event, row.id) : undefined}
            data-testid={row.id ? `agent-row-${row.id}` : undefined}>
            <td data-l={words.agent}><div className="aw-name">{row.name}</div><div className="aw-sub">{row.description}</div></td>
            <td data-l={words.ceilingShort}><ClassBadge value={row.ceiling} label={classText(locale, row.ceiling)} /></td>
            <td data-l={words.defaultWorkflow} className="aw-mono">{row.defaultWorkflow}</td>
            <td data-l={words.scope}>{row.scope}</td>
            <td data-l={words.used}>{row.used ?? "–"}</td>
            <td data-l={words.status}>
              <Badge kind={row.status[1]}>{row.status[0]}</Badge>
              {row.id ? null : <div className="aw-sub">{words.noPage}</div>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Usage and built-in agents; read again when the number of agents changes or on reload. */
function useAgentsOverview(readJson: ReadJsonFn | undefined, agentCount: number) {
  // null until the overview answers: use is then unknown, never zero.
  const [loaded, setLoaded] = useState<AgentsOverview | null>(null);
  // The server's reason ("" when it gave none); null while nothing failed.
  const [problem, setProblem] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!readJson) return undefined;
    let alive = true;
    readJson<unknown>("/admin/chat/api/panel/agents/overview").then(
      (raw) => { if (alive) { setLoaded(readAgentsOverview(raw)); setProblem(null); } },
      (error) => { if (alive) { setLoaded(null); setProblem((error as Error | null)?.message || ""); } },
    );
    return () => { alive = false; };
  }, [readJson, agentCount, attempt]);

  return { loaded, problem, reload: () => setAttempt((current) => current + 1) };
}

/** What sharing, "built-in" and the ceiling mean. */
function AgentsHint() {
  if (useLocale() === "de") {
    return (
      <p className="admin-panel__hint">
        Agenten werden im Arbeitsbereich geteilt (nicht je Besitzer). <b>Integrierte</b> Agenten gehören zur Plattform und
        können nicht gelöscht werden. Ein Agent erteilt nie Berechtigungen: Seine Fähigkeit ist eine <b>Obergrenze</b>, der
        Workflow bestimmt die Klasse, und die Richtlinien bestimmen, was verboten ist.
      </p>
    );
  }
  return (
    <p className="admin-panel__hint">
      Agents are shared in their Workspace (not per owner). <b>Built-in</b> agents ship with the platform and
      cannot be deleted. An agent never grants permissions: its capability is a <b>ceiling</b>, the workflow
      decides the class, Policies decide what is forbidden.
    </p>
  );
}

export function AgentsOverviewPage({ ctx }: AgentsOverviewPageProps) {
  const locale = useLocale();
  const words = agentsWords(locale);
  const { agentBuilderMeta, handleOpenAgentForm, panelAgents, projects, readJson, setSelectedAgentPanelId } =
    ctx as Record<string, any>;
  const [query, setQuery] = useRemembered("agents.query", "");
  const [ceiling, setCeiling] = useRemembered("agents.ceiling", "");
  const agents: OverviewAgent[] = useMemo(() => (Array.isArray(panelAgents) ? panelAgents : []), [panelAgents]);
  const projectOptions = Array.isArray(agentBuilderMeta?.projects) ? agentBuilderMeta.projects : projects || [];

  const { loaded, problem, reload } = useAgentsOverview(readJson, agents.length);
  const overview = loaded ?? EMPTY_OVERVIEW;
  const listed = agentRows(agents, overview, projectOptions, words).map((row) => (loaded ? row : { ...row, used: null }));
  const rows = filterAgentRows(workspaceFirst(listed), query, ceiling);
  const keepPlace = useReturnPlace("agents", rows.length > 0);
  const open = (id: string | null) => {
    if (!id) return;
    keepPlace(`agent-row-${id}`);
    setSelectedAgentPanelId(id);
  };
  const onRowKey = (event: KeyboardEvent, id: string | null) => {
    if (event.key === "Enter") open(id);
  };

  return (
    <div className="aw-page" data-testid="agents-overview">
      <AgentsToolbar query={query} setQuery={setQuery} ceiling={ceiling} setCeiling={setCeiling}
        onNew={() => handleOpenAgentForm(null)} />
      {problem !== null ? (
        <LoadProblem testId="agents-overview-error" onReload={reload}
          text={words.overviewProblem(problem || words.requestFailed)} />
      ) : null}
      {ceiling ? (
        <ActiveFilters shown={rows.length} total={listed.length} noun={words.noun} onReset={() => { setQuery(""); setCeiling(""); }}
          labels={[...(query.trim() ? [words.searchFilter(query.trim())] : []), classText(locale, ceiling)]} />
      ) : null}
      {rows.length === 0 ? (
        <div className="admin-panel__empty-state">{words.noMatch}</div>
      ) : (
        <AgentsTable rows={rows} usageWindowDays={overview.usageWindowDays} open={open} onRowKey={onRowKey} />
      )}
      <AgentsHint />
    </div>
  );
}
