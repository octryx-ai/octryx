import { text as t, useLocale } from "../../../i18n/index";
import type { FormEvent } from "react";

import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { EmptyLine } from "../../../layout/EmptyLine";
import { AdminIdentityRoleCatalog } from "./AdminIdentityRoleCatalog";
import { AdminRoleEditPanel } from "./AdminRoleEditPanel";
import { IdentityCreatePanel } from "./IdentityCreatePanel";

import "./identityPages.css";
import type { AdminRolePermission, AdminRoleRow } from "./identityTypes";

type AdminRolesPanelProps = {
  roles: AdminRoleRow[];
  permissionCatalog: AdminRolePermission[];
  roleName: string;
  roleDescription: string;
  roleLoading: string | null;
  roleError: string | null;
  editingRole: AdminRoleRow | null;
  showCreateRole: boolean;
  setRoleName: (value: string) => void;
  setRoleDescription: (value: string) => void;
  setShowCreateRole: (value: boolean | ((value: boolean) => boolean)) => void;
  onCreateRole: (event: FormEvent) => void;
  onLoadRoles: () => void;
  onEditRole: (role: AdminRoleRow) => void;
  onCloseEditPanel: () => void;
  onDeleteRole: (role: AdminRoleRow) => void;
  onUpdateRoleDescription: (role: AdminRoleRow, description: string) => void;
  onUpdateRolePermissions: (
    role: AdminRoleRow,
    permissions: AdminRolePermission[],
  ) => void;
};

export function AdminRolesPanel({
  roles,
  permissionCatalog,
  roleName,
  roleDescription,
  roleLoading,
  roleError,
  editingRole,
  showCreateRole,
  setRoleName,
  setRoleDescription,
  setShowCreateRole,
  onCreateRole,
  onLoadRoles,
  onEditRole,
  onCloseEditPanel,
  onDeleteRole,
  onUpdateRoleDescription,
  onUpdateRolePermissions,
}: AdminRolesPanelProps) {
  // The open panel follows the saved row: the next permission is added to what is stored now.
  const openRole = editingRole ? roles.find((role) => role.id === editingRole.id) ?? editingRole : null;
  const unread = Boolean(roleError) && roles.length === 0 && !showCreateRole;
  const locale = useLocale();
  return (
    <div className="admin-users">
      <NewRoleAction onOpen={() => setShowCreateRole(true)} />
      <div className="admin-panel__section-header">
        <span>{t(locale, "Role catalog", "Rollenkatalog")}{unread ? "" : ` (${roles.length})`}</span>
      </div>

      {roleError && !unread && !showCreateRole && !openRole ? <div className="admin-panel__error" role="alert">{roleError}</div> : null}

      {showCreateRole ? (
        <IdentityCreatePanel title={t(locale, "New role", "Neue Rolle")} section={t(locale, "Role", "Rolle")} formId="admin-role-create-form" submitLabel={t(locale, "Create role", "Rolle erstellen")}
          busyLabel={t(locale, "Creating…", "Wird erstellt…")} busy={roleLoading === "create"} error={roleError} onSubmit={onCreateRole}
          onClose={() => setShowCreateRole(false)} testId="role-create-panel">
          <RoleCreateFields roleName={roleName} roleDescription={roleDescription} setRoleName={setRoleName}
            setRoleDescription={setRoleDescription} />
        </IdentityCreatePanel>
      ) : null}

      {unread ? (
        <EmptyLine text={t(locale, `The roles could not be confirmed. ${roleError}`, `Die Rollen konnten nicht bestätigt werden. ${roleError}`)} action={{ label: t(locale, "Try again", "Erneut versuchen"), onClick: onLoadRoles }} testId="roles-unread" />
      ) : <AdminIdentityRoleCatalog roles={roles} onEditRole={onEditRole} />}

      {openRole ? (
        <RoleEditor key={openRole.id} role={openRole} error={showCreateRole ? null : roleError} permissionCatalog={permissionCatalog} roleLoading={roleLoading} onCloseEditPanel={onCloseEditPanel}
          onDeleteRole={onDeleteRole} onUpdateRoleDescription={onUpdateRoleDescription} onUpdateRolePermissions={onUpdateRolePermissions} />
      ) : null}
    </div>
  );
}

// The page header's button that opens the create panel.
function NewRoleAction({ onOpen }: { onOpen: () => void }) {
  const locale = useLocale();
  return (
    <AdminHeaderActions>
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        onClick={onOpen}
        data-testid="role-create-open"
      >
        {t(locale, "+ New role", "+ Neue Rolle")}
      </button>
    </AdminHeaderActions>
  );
}

// The new role's name (lowercase key) and its one-line description.
function RoleCreateFields({ roleName, roleDescription, setRoleName, setRoleDescription }: {
  roleName: string;
  roleDescription: string;
  setRoleName: (value: string) => void;
  setRoleDescription: (value: string) => void;
}) {
  const locale = useLocale();
  return (
    <>
      <label className="admin-panel__field">
        <span>
          {t(locale, "Role name", "Rollenname")} <span className="admin-users__form-required" aria-hidden="true">*</span>
        </span>
        <input
          value={roleName}
          onChange={(e) => setRoleName(e.target.value)}
          required
          pattern="[a-z0-9_\-]+"
          title={t(locale, "Lowercase letters, digits, hyphens and underscores only", "Nur Kleinbuchstaben, Zahlen, Bindestriche und Unterstriche")}
        />
        <span className="admin-users__form-help">
          {t(locale, "Lowercase letters, digits, hyphens and underscores.", "Kleinbuchstaben, Zahlen, Bindestriche und Unterstriche.")}
        </span>
      </label>
      <label className="admin-panel__field">
        <span>{t(locale, "Description", "Beschreibung")}</span>
        <input
          value={roleDescription}
          onChange={(e) => setRoleDescription(e.target.value)}
        />
        <span className="admin-users__form-help">
          {t(locale, "One line on what this role allows.", "Was erlaubt diese Rolle?")}
        </span>
      </label>
    </>
  );
}

// The open role's edit panel; deleting the role also closes it.
function RoleEditor({ role, error, permissionCatalog, roleLoading, onCloseEditPanel, onDeleteRole, onUpdateRoleDescription, onUpdateRolePermissions }: {
  role: AdminRoleRow;
  error: string | null;
  permissionCatalog: AdminRolePermission[];
  roleLoading: string | null;
  onCloseEditPanel: () => void;
  onDeleteRole: (role: AdminRoleRow) => void;
  onUpdateRoleDescription: AdminRolesPanelProps["onUpdateRoleDescription"];
  onUpdateRolePermissions: AdminRolesPanelProps["onUpdateRolePermissions"];
}) {
  return (
    <AdminRoleEditPanel
      role={role}
      error={error}
      permissionCatalog={permissionCatalog}
      roleLoading={roleLoading}
      onClose={onCloseEditPanel}
      onSaveDescription={(role, desc) =>
        onUpdateRoleDescription(role, desc)
      }
      onSavePermissions={(role, perms) =>
        onUpdateRolePermissions(role, perms)
      }
      onDelete={(role) => {
        onDeleteRole(role);
        onCloseEditPanel();
      }}
    />
  );
}
