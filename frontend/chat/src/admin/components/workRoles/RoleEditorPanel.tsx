import { text as t, useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import { scopeText } from "./workRolesModel";
import { ErrorLine, RoleBadges } from "./WorkRolesParts";
import type { WorkFunction, WorkRole } from "./workRolesTypes";
import { useRoleEditor } from "./useRoleEditor";
import {
  RoleBasicsSection, RoleCommandRulesSection, RoleConnectionsSection, RoleEditorFooter, RoleFunctionsSection, RoleTrustedDialog, RoleTrustSection,
} from "./RoleEditorSections";

type Workspace = { id: string; name: string };

// The role editor (board 8): name, key on create, description, functions, write connections, command rules, the
// trusted switch (reason + confirm), active and delete. Trusted has its own endpoint and is never part of Save.
export function RoleEditorPanel({ role: initial, functions, workspaces, canEdit, defaultWorkspaceId = null, onClose, onSaved }: {
  role: WorkRole | null;
  functions: WorkFunction[];
  workspaces: Workspace[];
  canEdit: boolean;
  defaultWorkspaceId?: string | null;
  onClose: () => void;
  onSaved: (role: WorkRole | null) => void;
}) {
  const locale = useLocale();
  const editor = useRoleEditor(initial, defaultWorkspaceId, onClose, onSaved);
  const { creating, role } = editor;
  const readOnly = !canEdit;
  const part = { editor, readOnly };
  return (
    <SidePanel title={creating ? t(locale, "New role", "Neue Rolle") : role!.name}
      subtitle={creating ? t(locale, "A name plus the functions it may use.", "Ein Name plus die Funktionen, die sie nutzen darf.") : scopeText(role!.workspace_id, workspaces, locale)}
      onClose={onClose} footer={<RoleEditorFooter {...part} onClose={onClose} />} testId="role-editor">
      <div className="wr-form">
        {role ? <RoleBadges role={role} /> : null}
        <ErrorLine error={editor.error} />
        <RoleBasicsSection {...part} workspaces={workspaces} />
        <RoleFunctionsSection {...part} functions={functions} />
        <RoleConnectionsSection {...part} />
        <RoleCommandRulesSection {...part} />
        {role ? <RoleTrustSection {...part} role={role} /> : null}
      </div>

      {editor.trustedStep && role ? <RoleTrustedDialog editor={editor} role={role} /> : null}

      {editor.confirmDelete && role ? (
        <ConfirmDialog title={t(locale, `Delete ${role.name}?`, `${role.name} löschen?`)} confirmLabel={t(locale, "Delete role", "Rolle löschen")} busy={editor.busy} error={editor.deleteError}
          onCancel={() => editor.setConfirmDelete(false)} onConfirm={() => void editor.remove()}>
          <p>{t(locale, "The role disappears from every Workspace. A role that is still assigned cannot be deleted; revoke its assignments first.",
            "Die Rolle verschwindet aus jedem Arbeitsbereich. Eine noch zugewiesene Rolle kann nicht gelöscht werden; entziehen Sie zuerst ihre Zuweisungen.")}</p>
        </ConfirmDialog>
      ) : null}
    </SidePanel>
  );
}
