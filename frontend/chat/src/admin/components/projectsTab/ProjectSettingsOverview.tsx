import { useEffect, useState, type ReactNode } from "react";

import type { AdminProjectQuality } from "../../types/projectQualityTypes";
import type { ListSpec } from "../../../foundry/contracts";
import { StandardList } from "../../../foundry/StandardList";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { loadWorkspaceClassification } from "../../../features/dataClassification/dataClassificationApi";
import { levelLabel, readWorkspaceClassification, sourceText } from "../../../features/dataClassification/dataClassificationModel";
import { readWorkspaceModels } from "../workspaceModels/workspaceModelsModel";
import { readMcpServers } from "../../../features/workspaceSettings/workspaceSettingsModel";
import { connectorsApi } from "../../../features/workspaceKnowledge/connectorsApi";
import { StatusLabel } from "../../../layout/StatusLabel";
import "./workspaceList.css";
import { deriveProjectNextSteps, deriveWorkspaceSetupSteps } from "./projectSettingsNextSteps";
import type { ProjectNextStep, SetupStepState, WorkspaceSetupStep } from "./projectSettingsNextSteps";
import { loadRepositorySources } from "../../../features/projectsTab/repositories/workspaceRepositoriesApi";
import { projectSettingsSectionLabel, type ProjectSettingsTab } from "../../../features/projectsTab/projectSettingsSections";
import { SEAT_CARD_LABEL } from "../../../features/agents/agentsFocus";
import { workspaceSectionHref } from "../../../features/projectsTab/workspaceSettingsLink";

type Problem = "denied" | "missing" | "failed";
// One read: its value, or why there is none. A refusal is a permission, not an error.
type Fact<T> = { value: T; problem: null } | { value: null; problem: Problem };
type Glance = {
  level: Fact<{ label: string; origin: string }>;
  models: Fact<{ names: string[]; origin: string }>;
  servers: Fact<string[]>;
  knowledgeRepositories: Fact<number>;
  accessEntries: Fact<number>;
  connectors: Fact<{ total: number; synced: number }>;
};

const PROBLEM_TEXT: Record<Problem, string> = { denied: "No access", missing: "Not available", failed: "Not loaded" };
const count = (value: unknown) => (Array.isArray(value) ? value.length : 0);

function problemOf(error: unknown): Problem {
  const status = (error as { status?: unknown } | null)?.status;
  if (status === 401 || status === 403) return "denied";
  return status === 404 ? "missing" : "failed";
}

async function fact<T, R>(request: Promise<T>, read: (payload: T) => R | null): Promise<Fact<R>> {
  try {
    const value = read(await request);
    return value === null ? { value: null, problem: "failed" } : { value, problem: null };
  } catch (error) {
    return { value: null, problem: problemOf(error) };
  }
}

async function loadGlance(projectId: string): Promise<Glance> {
  const base = `/api/v1/admin/workspaces/${encodeURIComponent(projectId)}`;
  const [level, models, servers, knowledgeRepositories, accessEntries, connectors] = await Promise.all([
    fact(loadWorkspaceClassification(projectId), (payload) => {
      const view = readWorkspaceClassification(payload);
      return view ? { label: view.effective ? levelLabel(view.levels, view.effective) : "No level", origin: sourceText(view) } : null;
    }),
    fact(readJson<unknown>(`${base}/models`), (payload) => {
      const view = readWorkspaceModels(payload);
      return view ? {
        names: view.models.filter((row) => row.allowed).map((row) => row.label),
        origin: view.contract.mode === "selected" ? "Selected in this Workspace" : "Platform: every model cleared for the level",
      } : null;
    }),
    fact(readJson<unknown>(`${base}/mcp-servers`), (payload) =>
      readMcpServers(payload)?.filter((server) => server.allowed).map((server) => server.name) ?? null),
    fact(loadRepositorySources(projectId), (sources) => sources.length),
    fact(readJson<Record<string, unknown> | null>(`/admin/chat/api/panel/projects/${encodeURIComponent(projectId)}/access`), (view) =>
      (view ? count(view.assignments) + count(view.group_assignments) + count(view.role_assignments) : null)),
    fact(connectorsApi.list(projectId), ({ connectors: items = [] }) =>
      ({ total: items.length, synced: items.filter((item) => item.last_run?.state === "completed").length })),
  ]);
  return { level, models, servers, knowledgeRepositories, accessEntries, connectors };
}

// The values of one Workspace: another Workspace's answer is never shown, also not for one frame. A retry keeps
// the loaded values on screen.
function useGlance(projectId: string) {
  const [loaded, setLoaded] = useState<{ projectId: string; attempt: number; glance: Glance } | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    void loadGlance(projectId).then((glance) => { if (current) setLoaded({ projectId, attempt, glance }); });
    return () => { current = false; };
  }, [projectId, attempt]);
  const own = loaded?.projectId === projectId ? loaded : null;
  return { glance: own?.glance ?? null, loading: own?.attempt !== attempt, retry: () => setAttempt((value) => value + 1) };
}

// Every step that is not proven done looks the same: an open circle, counted as open.
const SETUP_MARK: Record<SetupStepState, string> = { done: "✓", open: "○", unknown: "○" };
const SETUP_STATE_LABEL: Record<SetupStepState, string> = { done: "Done", open: "Open", unknown: "Open" };

const SHOWN_NAMES = 3;
function names(values: string[], none: string): string {
  if (!values.length) return none;
  const more = values.length - SHOWN_NAMES;
  return `${values.slice(0, SHOWN_NAMES).join(", ")}${more > 0 ? ` +${more} more` : ""}`;
}

type Row = { name: string; value: ReactNode; origin?: string };
const COLUMNS: ListSpec<Row>["columns"] = [
  { id: "setting", label: "Setting", cell: (row) => row.name },
  { id: "value", label: "Value", cell: (row) => row.value },
];
const EFFECTIVE_LIST: ListSpec<Row> = {
  title: "In effect here", empty: "Nothing is in effect.", keyOf: (row) => row.name,
  columns: [...COLUMNS, { id: "origin", label: "Source", cell: (row) => row.origin || "–" }],
};
const LOCAL_LIST: ListSpec<Row> = {
  title: "Set in this Workspace", empty: "Nothing is set.", keyOf: (row) => row.name, columns: COLUMNS,
};

function failedText(facts: [string, Fact<unknown> | undefined][]): string | undefined {
  const failed = facts.filter(([, item]) => item?.problem === "failed").map(([label]) => label);
  return failed.length ? `Could not be loaded: ${failed.join(", ")}.` : undefined;
}

type OpenLink = (section: ProjectSettingsTab, children: ReactNode) => ReactNode;

// A loaded value links to the section that declares it; a refused one is plain text, not a way into a refusal.
function factValue<T>(item: Fact<T> | undefined, show: (value: T) => ReactNode): ReactNode {
  if (!item) return "…";
  return item.problem === null ? show(item.value) : PROBLEM_TEXT[item.problem];
}

function effectiveRows(project: AdminProjectQuality, glance: Glance | null, link: OpenLink): Row[] {
  return [
    { name: "Level", value: factValue(glance?.level, (level) => link("rules", level.label)), origin: glance?.level.value?.origin },
    { name: "Models", value: factValue(glance?.models, (models) => link("models", names(models.names, "None allowed"))),
      origin: glance?.models.value?.origin },
    { name: "MCP servers", value: factValue(glance?.servers, (servers) => link("connectors", names(servers, "None"))),
      origin: glance?.servers.value?.length ? "Allowed in this Workspace" : undefined },
    { name: "Rules", value: link("rules", "Everything that limits this Workspace"), origin: "Platform and Workspace" },
    { name: "Seats", origin: "Level and Workspace", value: (
      <a className="sk-link" href={workspaceSectionHref(project.id, "classification")} data-testid="workspace-seat-card-link">{SEAT_CARD_LABEL}</a>
    ) },
  ];
}

function localRows(project: AdminProjectQuality, glance: Glance | null, link: OpenLink): Row[] {
  const repositories = project.code_repositories || [];
  const indexed = repositories.filter((item) => item.last_index_status === "ready").length;
  return [
    { name: "Status", value: `${project.is_active ? "Active" : "Inactive"}${project.is_system ? " · protected system Workspace" : ""}` },
    { name: "Description", value: project.description || "–" },
    { name: "Access", value: factValue(glance?.accessEntries, (total) =>
      link("access", `${total} ${total === 1 ? "assignment" : "assignments"}`)) },
    { name: "Code repositories", value: link("repositories", repositories.length ? `${repositories.length} (${indexed} indexed)` : "None") },
    { name: "Knowledge repositories", value: factValue(glance?.knowledgeRepositories, (total) => link("repositories", total || "None")) },
    { name: "Knowledge connectors", value: factValue(glance?.connectors, ({ total, synced }) =>
      link("knowledge", total ? `${total} (${synced} synced)` : "None")) },
  ];
}

function SetupSection({ setup, link }: { setup: WorkspaceSetupStep[]; link: OpenLink }) {
  const openSetup = setup.filter((step) => step.state !== "done").length;
  return (
    <section className="workspace-overview__section" aria-label="Set up this Workspace" data-testid="workspace-setup">
      <div className="workspace-overview__head">
        <h3 className="workspace-overview__title">Set up this Workspace</h3>
        <StatusLabel label={openSetup ? `${openSetup} open` : "Done"} tone="neutral" />
      </div>
      <ol className="workspace-setup">
        {setup.map((step) => (
          <li key={step.key} className={`workspace-setup__step workspace-setup__step--${step.state}`} data-state={step.state}>
            <span className="workspace-setup__mark" aria-label={SETUP_STATE_LABEL[step.state]}>{SETUP_MARK[step.state]}</span>
            {link(step.section, step.title)}
          </li>
        ))}
      </ol>
    </section>
  );
}

function NextStepsSection({ steps, link }: { steps: ProjectNextStep[]; link: OpenLink }) {
  return (
    <section className="workspace-overview__section" aria-label="Also">
      <h3 className="workspace-overview__title">Also</h3>
      <ul className="sk-checks">
        {steps.map((step) => (
          <li key={step.key} className="is-info">
            <span>
              <b>{step.title}.</b> {step.detail}{" "}
              {step.section ? link(step.section, `Open ${projectSettingsSectionLabel(step.section).toLowerCase()}`) : null}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

// Workspace → Overview: what applies here and where it comes from, apart from what this Workspace sets itself. Each
// line links to the section that declares it, plus the open setup steps from the payload.
// Code repositories (what Coding works in) and Knowledge repositories (git sources synced into Knowledge) are
// counted separately, so a Workspace with only Knowledge repositories is not reported as having none.
export function ProjectSettingsOverview({ project, onOpenSection }: {
  project: AdminProjectQuality;
  onOpenSection: (section: ProjectSettingsTab) => void;
}) {
  const { glance, loading, retry } = useGlance(project.id);
  const steps = deriveProjectNextSteps(project, glance?.knowledgeRepositories.value ?? null);
  const setup = glance ? deriveWorkspaceSetupSteps({
    accessEntries: glance.accessEntries.value, connectors: glance.connectors.value?.total ?? null,
    syncedSources: glance.connectors.value?.synced ?? null, allowedModels: glance.models.value?.names.length ?? null,
  }) : null;
  const link: OpenLink = (section, children) => (
    <button type="button" className="sk-link" onClick={() => onOpenSection(section)}>{children}</button>
  );

  return (
    <div className="sk-wsec workspace-overview" data-testid="workspace-overview">
      <section className="workspace-overview__section" aria-labelledby="workspace-glance-title">
        <h3 id="workspace-glance-title" className="workspace-overview__title">At a glance</h3>
        <div className="workspace-overview__lists" data-testid="workspace-glance">
          <div data-testid="workspace-effective">
            <StandardList spec={EFFECTIVE_LIST} rows={effectiveRows(project, glance, link)} loading={loading} onRetry={retry}
              error={failedText([["Level", glance?.level], ["Models", glance?.models], ["MCP servers", glance?.servers]])} />
          </div>
          <div data-testid="workspace-local">
            <StandardList spec={LOCAL_LIST} rows={localRows(project, glance, link)} loading={loading} onRetry={retry}
              error={failedText([["Access", glance?.accessEntries], ["Knowledge repositories", glance?.knowledgeRepositories],
                ["Knowledge connectors", glance?.connectors]])} />
          </div>
        </div>
      </section>
      {setup ? <SetupSection setup={setup} link={link} /> : null}
      {steps.length ? <NextStepsSection steps={steps} link={link} /> : null}
    </div>
  );
}
