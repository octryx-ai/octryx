import { useState } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import { SidePanel } from "../../../layout/SidePanel";
import type { AdminRolePermission, AdminRoleRow } from "./identityTypes";
import { ShieldIcon } from "./adminRoleEditIcons";
import { RoleDangerZone, RoleDescriptionSection, RoleInfoSection } from "./adminRoleEditSections";
import { SectionNote } from "./userEditPanelParts";

type AdminRoleEditPanelProps = {
  role: AdminRoleRow;
  permissionCatalog: AdminRolePermission[];
  roleLoading: string | null;
  onClose: () => void;
  onSaveDescription: (role: AdminRoleRow, description: string) => void;
  onSavePermissions: (
    role: AdminRoleRow,
    permissions: AdminRolePermission[],
  ) => void;
  onDelete: (role: AdminRoleRow) => void;
  // The last refused change; the panel shows it, not the page behind.
  error?: string | null;
};

type RolePermissionsProps = {
  role: AdminRoleRow;
  permissions: AdminRolePermission[];
  permissionCatalog: AdminRolePermission[];
  roleLoading: string | null;
  onToggle: (permission: AdminRolePermission, checked: boolean) => void;
};

function PermissionChip({ perm, role, permissions, roleLoading, onToggle }: Omit<RolePermissionsProps, "permissionCatalog"> & {
  perm: AdminRolePermission;
}) {
  const locale = useLocale();
  const checked = permissions.some(
    (p) => p.resource === perm.resource && p.action === perm.action,
  );
  return (
    <label
      className={`role-edit-panel__perm-chip${checked ? " role-edit-panel__perm-chip--on" : ""}${role.is_core ? " role-edit-panel__perm-chip--locked" : ""}`}
    >
      <input
        type="checkbox"
        checked={checked}
        disabled={role.is_core || roleLoading === `permissions:${role.id}`}
        onChange={(e) => onToggle(perm, e.target.checked)}
      />
      {perm.action}
      {perm.enforced === false ? (
        <span className="admin-policy-chip admin-policy-chip--secondary" title={t(locale, "Can be granted, but no check in the platform reads it yet.",
          "Kann erteilt werden, wird aber noch von keiner Prüfung der Plattform ausgewertet.")}>
          {t(locale, "Not enforced yet", "Noch nicht durchgesetzt")}
        </span>
      ) : null}
    </label>
  );
}

function RolePermissionsSection(props: RolePermissionsProps) {
  const locale = useLocale();
  const { role, permissionCatalog, roleLoading } = props;
  const enforced = permissionCatalog.filter((perm) => perm.enforced !== false).length;
  const groupedPermissions = permissionCatalog.reduce<
    Record<string, AdminRolePermission[]>
  >((acc, p) => {
    acc[p.resource] = [...(acc[p.resource] ?? []), p];
    return acc;
  }, {});
  return (
    <section className="user-edit-panel__section">
      <div className="role-edit-panel__perm-header">
        <p className="user-edit-panel__section-label" style={{ margin: 0 }}>
          {t(locale, "Permissions", "Berechtigungen")}
        </p>
        {role.is_core && (
          <span className="role-edit-panel__locked-note">
            <ShieldIcon /> {t(locale, "Core role — permissions are protected", "Integrierte Rolle – Berechtigungen sind geschützt")}
          </span>
        )}
      </div>
      {roleLoading === `permissions:${role.id}` && (
        <p className="admin-panel__cell--muted" style={{ fontSize: "var(--ds-text-xs)", marginTop: "0.4rem" }}>
          {t(locale, "Saving…", "Wird gespeichert…")}
        </p>
      )}
      {permissionCatalog.some((perm) => perm.enforced === false) ? (
        <p className="admin-panel__hint">
          {t(locale, `${enforced} of ${permissionCatalog.length} permissions are checked by the platform today; the ones marked`,
            `Die Plattform prüft heute ${enforced} von ${permissionCatalog.length} Berechtigungen. Die mit`)}{" "}
          <b>{t(locale, "Not enforced yet", "Noch nicht durchgesetzt")}</b>{" "}
          {t(locale, "can be granted but have no effect yet.", "markierten können erteilt werden, haben aber noch keine Wirkung.")}
        </p>
      ) : null}
      <div className="role-edit-panel__perm-groups">
        {Object.entries(groupedPermissions).map(([resource, resourcePerms]) => (
          <div key={resource} className="role-edit-panel__perm-group">
            <p className="role-edit-panel__perm-resource">{resource}</p>
            <div className="role-edit-panel__perm-actions">
              {resourcePerms.map((perm) => <PermissionChip key={`${perm.resource}:${perm.action}`} perm={perm} {...props} />)}
            </div>
          </div>
        ))}
        {permissionCatalog.length === 0 && (
          <p className="admin-panel__cell--muted" style={{ fontSize: "var(--ds-text-sm)" }}>
            {t(locale, "No permissions defined in catalog.", "Im Katalog sind keine Berechtigungen definiert.")}
          </p>
        )}
      </div>
    </section>
  );
}

export function AdminRoleEditPanel({
  role,
  permissionCatalog,
  roleLoading,
  onClose,
  onSaveDescription,
  onSavePermissions,
  onDelete,
  error = null,
}: AdminRoleEditPanelProps) {
  const locale = useLocale();
  const kind = role.is_core ? t(locale, "Core role", "Integrierte Rolle") : t(locale, "Custom role", "Benutzerdefinierte Rolle");
  const permissions = Array.isArray(role.permissions) ? role.permissions : [];
  const [pending, setPending] = useState<{ permission: AdminRolePermission; checked: boolean } | null>(null);

  const savePermission = (
    permission: AdminRolePermission,
    checked: boolean,
  ) => {
    const next = new Map(
      permissions.map((p) => [`${p.resource}:${p.action}`, p]),
    );
    const key = `${permission.resource}:${permission.action}`;
    if (checked) next.set(key, { resource: permission.resource, action: permission.action });
    else next.delete(key);
    onSavePermissions(
      role,
      Array.from(next.values()).sort((a, b) =>
        `${a.resource}:${a.action}`.localeCompare(`${b.resource}:${b.action}`),
      ),
    );
  };

  // A role nobody holds changes at once; one with assigned users names its reach first.
  const togglePermission = (permission: AdminRolePermission, checked: boolean) => {
    if (role.user_count > 0) setPending({ permission, checked });
    else savePermission(permission, checked);
  };

  return (
    <SidePanel title={role.name} subtitle={kind} onClose={onClose} testId="role-edit-panel">
      <SectionNote note={error ? { tone: "error", text: error } : null} />
      <RoleInfoSection role={role} permissionCount={permissions.length} />
      <RoleDescriptionSection role={role} roleLoading={roleLoading} onSaveDescription={onSaveDescription} />
      <RolePermissionsSection role={role} permissions={permissions} permissionCatalog={permissionCatalog}
        roleLoading={roleLoading} onToggle={togglePermission} />
      {!role.is_core && <RoleDangerZone role={role} roleLoading={roleLoading} onDelete={onDelete} />}
      {pending ? (
        <PermissionConfirm role={role} permission={pending.permission} grant={pending.checked} onCancel={() => setPending(null)}
          onConfirm={() => {
            setPending(null);
            savePermission(pending.permission, pending.checked);
          }} />
      ) : null}
    </SidePanel>
  );
}

function PermissionConfirm({ role, permission, grant, onConfirm, onCancel }: {
  role: AdminRoleRow;
  permission: AdminRolePermission;
  grant: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const locale = useLocale();
  const name = `${permission.resource} · ${permission.action}`;
  const title = grant
    ? t(locale, `Grant ${name} to ${role.name}?`, `${name} für ${role.name} erteilen?`)
    : t(locale, `Remove ${name} from ${role.name}?`, `${name} von ${role.name} entfernen?`);
  return (
    <ConfirmDialog title={title} tone={grant ? "neutral" : "danger"} onConfirm={onConfirm} onCancel={onCancel}
      confirmLabel={grant ? t(locale, "Grant permission", "Berechtigung erteilen") : t(locale, "Remove permission", "Berechtigung entfernen")}>
      <p>
        {t(locale, `This changes the role for ${role.user_count} assigned user${role.user_count === 1 ? "" : "s"} across the platform.`,
          `Das ändert die Rolle plattformweit für ${role.user_count} zugewiesene ${role.user_count === 1 ? "Person" : "Personen"}.`)}
        {grant ? "" : t(locale, " Anyone who holds the permission through another role keeps it.",
          " Wer die Berechtigung über eine andere Rolle hat, behält sie.")}
      </p>
    </ConfirmDialog>
  );
}
