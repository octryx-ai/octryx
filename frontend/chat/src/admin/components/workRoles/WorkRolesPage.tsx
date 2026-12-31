import { useCallback, useEffect, useState, type ReactNode } from "react";

import { getLocale, text as t, useLocale } from "../../../i18n/index";
import { DataTable } from "../../../layout/DataTable";
import { useActiveWorkspace } from "../../../features/workspace/useActiveWorkspace";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { RoleEditorPanel } from "./RoleEditorPanel";
import { SsoMappingCards } from "./SsoMappingCard";
import { WorkspaceRolesSection } from "./WorkspaceRolesSection";
import { listFunctions, listRoles } from "./workRolesApi";
import { errorView, matrixRows, scopeText, type ErrorView, type MatrixRow } from "./workRolesModel";
import { Card, ErrorLine, RoleBadges } from "./WorkRolesParts";
import type { WorkFunction, WorkRole } from "./workRolesTypes";
import "./workRoles.css";

type Workspace = { id: string; name: string };

// Admin › People & sign-in › Roles & functions › Roles (board 8 "Global › People & roles"): the role × function
// matrix with "New role", the SSO mapping per identity provider and the assignments of one Workspace.
export function WorkRolesPage({ projects, isAdmin }: { projects: Workspace[]; isAdmin: boolean }) {
  const locale = useLocale();
  const [roles, setRoles] = useState<WorkRole[] | null>(null);
  const [functions, setFunctions] = useState<WorkFunction[]>([]);
  const [error, setError] = useState<ErrorView | null>(null);
  const [editing, setEditing] = useState<WorkRole | "new" | null>(null);
  const [workspaceId, setWorkspaceId] = useActiveWorkspace(projects);
  const [assignmentsKey, setAssignmentsKey] = useState(0);

  const load = useCallback(async () => {
    try {
      const [nextRoles, nextFunctions] = await Promise.all([listRoles(), listFunctions()]);
      setRoles(nextRoles);
      setFunctions(nextFunctions);
      setError(null);
    } catch (failure) {
      const spoken = getLocale();
      setRoles([]);
      setError(errorView(failure, t(spoken, "The roles could not be loaded.", "Die Rollen konnten nicht geladen werden."), spoken));
    }
  }, []);
  useEffect(() => { void load(); }, [load]);

  const workspace = projects.find((p) => p.id === workspaceId) ?? projects[0] ?? null;

  return (
    <div className="wr-page" data-testid="work-roles-page">
      {isAdmin ? (
        <AdminHeaderActions>
          <button type="button" className="ds-btn ds-btn--primary" data-testid="new-role" onClick={() => setEditing("new")}>{t(locale, "New role", "Neue Rolle")}</button>
        </AdminHeaderActions>
      ) : null}
      <ErrorLine error={error} />

      <RoleMatrixCard roles={roles} functions={functions} projects={projects} isAdmin={isAdmin} editing={editing}
        setEditing={setEditing} />

      <SsoMappingCards canEdit={isAdmin} />

      {workspace ? (
        <WorkspaceRolesSection key={`${workspace.id}:${assignmentsKey}`} workspaceId={workspace.id} workspaceName={workspace.name} primaryAssign={false}
          workspaceSelect={<WorkspaceSelect projects={projects} value={workspace.id} onSelect={setWorkspaceId} />} />
      ) : (
        <Card title={t(locale, "Assignments", "Zuweisungen")}>
          <p className="ds-empty">{t(locale, "Create a Workspace to assign roles in it.", "Legen Sie einen Arbeitsbereich an, um darin Rollen zuzuweisen.")}</p>
        </Card>
      )}

      {editing ? (
        <RoleEditorPanel key={editing === "new" ? "new" : editing.id} role={editing === "new" ? null : editing} functions={functions} workspaces={projects} canEdit={isAdmin}
          onClose={() => setEditing(null)}
          onSaved={() => { void load(); setAssignmentsKey((k) => k + 1); }} />
      ) : null}
    </div>
  );
}

// Which Workspace the assignments section shows.
function WorkspaceSelect({ projects, value, onSelect }: { projects: Workspace[]; value: string; onSelect: (id: string) => void }) {
  const locale = useLocale();
  return (
    <>
      <span>in</span>
      <select className="wr-input" aria-label={t(locale, "Workspace", "Arbeitsbereich")} value={value} data-testid="roles-workspace" onChange={(event) => onSelect(event.target.value)}>
        {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
      </select>
    </>
  );
}

// The role × function matrix: a row per role (opens its editor), a column per function.
function RoleMatrixCard({ roles, functions, projects, isAdmin, editing, setEditing }: {
  roles: WorkRole[] | null;
  functions: WorkFunction[];
  projects: Workspace[];
  isAdmin: boolean;
  editing: WorkRole | "new" | null;
  setEditing: (next: WorkRole | "new" | null) => void;
}) {
  const locale = useLocale();
  const rows = roles ? matrixRows(roles, functions) : [];
  const cell = (row: MatrixRow, content: ReactNode) => <span className={row.muted ? "wr-is-muted" : undefined}>{content}</span>;

  return (
    <Card title={t(locale, "Roles and their functions", "Rollen und ihre Funktionen")} testId="role-matrix"
      meta={t(locale, "A role is a name plus the functions it may use. Define roles once; assign them in each Workspace to people, SSO groups or SSO roles.",
        "Eine Rolle ist ein Name plus die Funktionen, die sie nutzen darf. Rollen werden einmal definiert und in jedem Arbeitsbereich Personen, SSO-Gruppen oder SSO-Rollen zugewiesen.")}>
      <div className="wr-matrix">
        <DataTable<MatrixRow>
          label={t(locale, "Roles and functions", "Rollen und Funktionen")} rows={rows} rowKey={(row) => row.role.id} loading={roles === null}
          loadingLabel={t(locale, "roles", "Rollen")}
          onOpen={(row) => setEditing(row.role)} selectedKey={editing && editing !== "new" ? editing.id : null}
          empty={{ text: t(locale, "No role yet.", "Noch keine Rolle."),
            action: isAdmin ? { label: t(locale, "New role", "Neue Rolle"), onClick: () => setEditing("new") } : undefined }}
          columns={[
            { key: "role", header: t(locale, "Role", "Rolle"), minWidth: "15rem", grow: true, render: (row) => cell(row, (
              <span className="wr-name">
                <span className="wr-name__line"><span className="wr-name__title">{row.role.name}</span><RoleBadges role={row.role} /></span>
                <span className="wr-name__sub">
                  {scopeText(row.role.workspace_id, projects, locale)} · {row.role.assignment_count} {row.role.assignment_count === 1
                    ? t(locale, "assignment", "Zuweisung") : t(locale, "assignments", "Zuweisungen")}
                </span>
              </span>
            )) },
            ...functions.map((fn, index) => ({
              key: fn.key, header: fn.name, width: "6.5rem",
              render: (row: MatrixRow) => cell(row, row.cells[index]
                ? <span className="wr-tick" aria-label={t(locale, "Yes", "Ja")}>✓</span>
                : <span className="wr-tick wr-tick--no" aria-label={t(locale, "No", "Nein")}>·</span>),
            })),
          ]}
        />
      </div>
      <p className="wr-hint">
        {t(locale,
          "“Decide as product owner” is a function, not a role: every role with it may answer readiness and ship decisions. Built-in roles cannot lose the functions that keep a Workspace manageable.",
          "„Als Product Owner entscheiden“ ist eine Funktion, keine Rolle: Jede Rolle mit ihr darf Entscheidungen zu Bereitschaft und Auslieferung beantworten. Eingebaute Rollen können die Funktionen nicht verlieren, die einen Arbeitsbereich verwaltbar halten.")}
      </p>
    </Card>
  );
}
