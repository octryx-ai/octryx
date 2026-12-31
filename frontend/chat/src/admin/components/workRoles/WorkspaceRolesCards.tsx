import type { ReactNode } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import { ToggleSwitch } from "../../../features/settingsKit/SettingsKit";
import { membersText, membersWithoutRoleText, subjectKindLabel, subjectLabel, type AssignmentRow } from "./workRolesModel";
import { Card, CheckRow, RoleChip } from "./WorkRolesParts";
import type { WorkRole, WorkspaceRoles } from "./workRolesTypes";
import { applyRevoke, applySwitch, type WorkspaceRolesModel } from "./useWorkspaceRoles";

type Part = { m: WorkspaceRolesModel; data: WorkspaceRoles; workspaceId: string; workspaceName: string };

export function RoleBasedToolsCard({ m, data }: Part) {
  const locale = useLocale();
  const on = data.settings.role_based_tools;
  const without = data.members_without_role;
  const title = t(locale, "Role-based tools", "Rollenbasierte Werkzeuge");
  return (
    <Card title={title} testId="role-based-tools"
      meta={on
        ? t(locale, "On: each member gets only the tools of their roles. A member without a role has no tools; platform admins are never limited.",
          "Ein: Jedes Mitglied erhält nur die Werkzeuge seiner Rollen. Ein Mitglied ohne Rolle hat keine Werkzeuge; Plattform-Admins werden nie eingeschränkt.")
        : t(locale, "Off: roles are shown but do not limit tools yet. Turn it on once everyone who needs tools has a role.",
          "Aus: Rollen werden angezeigt, schränken Werkzeuge aber noch nicht ein. Schalten Sie es ein, sobald alle, die Werkzeuge brauchen, eine Rolle haben.")}
      actions={<ToggleSwitch on={on} label={title} disabled={!data.can_edit || m.busy} testId="role-based-tools-switch"
        onChange={(next) => { m.setSwitchError(null); m.setSwitchStep(next); }} />}>
      <p className={without.length ? "wr-notice" : "wr-notice wr-notice--neutral"} data-testid="members-without-role">
        {membersWithoutRoleText(without, on, locale)}
      </p>
      {data.can_edit ? null : <p className="wr-hint">{t(locale, "Only a Workspace admin or someone with the function “Assign roles” can change this.",
        "Nur ein Arbeitsbereichs-Admin oder jemand mit der Funktion „Rollen zuweisen“ kann dies ändern.")}</p>}
    </Card>
  );
}

function assignmentColumns({ m, data, workspaceName }: Part, locale: Locale): DataTableColumn<AssignmentRow>[] {
  const roleById = new Map<string, WorkRole>(data.roles.map((role) => [role.id, role]));
  const providerName = (id: string | null) => (id ? m.providers.find((p) => p.id === id)?.name ?? null : null);
  const openRevoke = (row: AssignmentRow) => {
    m.setRevokeError(null);
    m.setRevokeIds(row.assignments.map((a) => a.id));
    m.setRevoking(row);
  };
  return [
    { key: "who", header: t(locale, "Who", "Wer"), minWidth: "14rem", render: (row) => (
      <span className="wr-name">
        <span className="wr-name__title">{subjectLabel(row.subject)}</span>
        <span className="wr-name__sub">{subjectKindLabel(row.subject, "provider_id" in row.subject ? providerName(row.subject.provider_id) : null, locale)}</span>
      </span>
    ) },
    { key: "roles", header: t(locale, `Roles in ${workspaceName}`, `Rollen in ${workspaceName}`), grow: true, render: (row) => (
      <span className="wr-chips">
        {row.assignments.map((a) => <RoleChip key={a.id} name={a.role_name} trusted={roleById.get(a.role_id)?.trusted ?? false} />)}
      </span>
    ) },
    { key: "members", header: t(locale, "Members", "Mitglieder"), nowrap: true, render: (row) => <span className="wr-muted">{membersText(row.subject, row.members, locale)}</span> },
    { key: "actions", header: "", nowrap: true, align: "end", render: (row) => (
      <span className="wr-row-actions">
        {row.subject.kind === "user" ? (
          <button type="button" className="ds-btn ds-btn--sm" onClick={() => m.setPreview({ id: (row.subject as { user_id: string }).user_id, label: subjectLabel(row.subject) })}>
            {t(locale, "Preview", "Vorschau")}
          </button>
        ) : null}
        {data.can_edit ? <button type="button" className="ds-btn ds-btn--sm" data-testid={`revoke-${row.key}`} onClick={() => openRevoke(row)}>{t(locale, "Revoke", "Entziehen")}</button> : null}
      </span>
    ) },
  ];
}

export function AssignmentsCard(props: Part & { rows: AssignmentRow[]; workspaceSelect?: ReactNode; primaryAssign: boolean }) {
  const { m, data, workspaceName, rows, workspaceSelect, primaryAssign } = props;
  const locale = useLocale();
  return (
    <Card title={t(locale, "Assignments", "Zuweisungen")} testId="role-assignments"
      meta={<span className="wr-assign-title">{workspaceSelect ?? <>in {workspaceName}</>}</span>}
      actions={data.can_edit ? (
        <>
          <button type="button" className="ds-btn" data-testid="assign-sso" onClick={() => m.setAssign("sso")}>{t(locale, "Assign SSO group or role", "SSO-Gruppe oder -Rolle zuweisen")}</button>
          <button type="button" className={`ds-btn${primaryAssign ? " ds-btn--primary" : ""}`} data-testid="assign-person"
            onClick={() => m.setAssign("person")}>{t(locale, "Assign person", "Person zuweisen")}</button>
        </>
      ) : null}>
      <DataTable<AssignmentRow>
        label={t(locale, "Role assignments", "Rollenzuweisungen")} testId="role-assignments-table" rows={rows} rowKey={(row) => row.key}
        empty={{ text: t(locale, "Nobody holds a role in this Workspace yet.", "In diesem Arbeitsbereich hat noch niemand eine Rolle.") }}
        columns={assignmentColumns(props, locale)}
      />
      <div className="wr-preview-row">
        <label className="wr-field wr-preview-row">
          <span>{t(locale, "What a member gets", "Was ein Mitglied erhält")}</span>
          <select value={m.previewPick} data-testid="preview-member" onChange={(event) => m.setPreviewPick(event.target.value)}>
            <option value="">{t(locale, "Choose a member", "Mitglied auswählen")}</option>
            {m.people.map((person) => <option key={person.id} value={person.id}>{person.label}</option>)}
          </select>
        </label>
        <button type="button" className="ds-btn" disabled={!m.previewPick} data-testid="preview-open"
          onClick={() => m.setPreview(m.people.find((p) => p.id === m.previewPick) ?? null)}>{t(locale, "Show effective permission", "Wirksame Berechtigung anzeigen")}</button>
      </div>
      <p className="wr-hint">{t(locale,
        "A person gets every role from all lines that apply. SSO membership is read at each sign-in; leave the group in the identity provider and the role is gone at the next sign-in.",
        "Eine Person erhält alle Rollen aus allen zutreffenden Zeilen. Die SSO-Mitgliedschaft wird bei jeder Anmeldung gelesen; wer die Gruppe im Identitätsanbieter verlässt, verliert die Rolle bei der nächsten Anmeldung.")}</p>
    </Card>
  );
}

export function SwitchDialog({ m, data, workspaceId, workspaceName }: Part) {
  const locale = useLocale();
  const switchStep = m.switchStep;
  const without = data.members_without_role;
  return (
    <ConfirmDialog title={switchStep
      ? t(locale, `Turn on Role-based tools in ${workspaceName}?`, `Rollenbasierte Werkzeuge in ${workspaceName} einschalten?`)
      : t(locale, `Turn off Role-based tools in ${workspaceName}?`, `Rollenbasierte Werkzeuge in ${workspaceName} ausschalten?`)}
      tone="neutral" confirmLabel={switchStep ? t(locale, "Turn on", "Einschalten") : t(locale, "Turn off", "Ausschalten")} busy={m.busy} error={m.switchError}
      onCancel={() => m.setSwitchStep(null)} onConfirm={() => void applySwitch(m, workspaceId, data)}>
      {switchStep ? (
        <>
          <p>{t(locale, "Each member then gets only the tools of their roles, in the chat and in the client.",
            "Jedes Mitglied erhält dann nur die Werkzeuge seiner Rollen, im Chat und im Client.")}</p>
          <p className={without.length ? "wr-notice" : "wr-notice wr-notice--neutral"}>{membersWithoutRoleText(without, false, locale)}</p>
        </>
      ) : <p>{t(locale, "Roles stop limiting tools; every member gets the Workspace's tools again.",
        "Rollen schränken Werkzeuge nicht mehr ein; jedes Mitglied erhält wieder die Werkzeuge des Arbeitsbereichs.")}</p>}
    </ConfirmDialog>
  );
}

export function RevokeDialog({ m, workspaceId, workspaceName, revoking }: Omit<Part, "data"> & { revoking: AssignmentRow }) {
  const locale = useLocale();
  const { revokeIds, setRevokeIds } = m;
  const who = subjectLabel(revoking.subject);
  const roleName = revoking.assignments[0]?.role_name ?? "";
  return (
    <ConfirmDialog title={t(locale, `Revoke roles of ${who}?`, `Rollen von ${who} entziehen?`)} confirmLabel={t(locale, "Revoke", "Entziehen")} busy={m.busy} error={m.revokeError}
      confirmDisabled={!revokeIds.length} onCancel={() => m.setRevoking(null)} onConfirm={() => void applyRevoke(m, workspaceId)}>
      {revoking.assignments.length > 1 ? (
        <div className="wr-checks">
          {revoking.assignments.map((a) => (
            <CheckRow key={a.id} checked={revokeIds.includes(a.id)} title={a.role_name}
              onChange={(next) => setRevokeIds(next ? [...revokeIds, a.id] : revokeIds.filter((id) => id !== a.id))} />
          ))}
        </div>
      ) : <p>{t(locale, `${roleName} no longer applies to ${who} in ${workspaceName}.`, `${roleName} gilt dann in ${workspaceName} nicht mehr für ${who}.`)}</p>}
    </ConfirmDialog>
  );
}
