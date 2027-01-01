// Info, description and danger-zone sections of the role editor side panel.
import { useState, type ReactNode } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import type { AdminRoleRow } from "./identityTypes";

type RoleSectionProps = { role: AdminRoleRow; roleLoading: string | null };

function RoleInfoItem({ label, children, valueClass }: { label: string; children: ReactNode; valueClass: string }) {
  return (
    <div className="role-edit-panel__info-item">
      <span className="role-edit-panel__info-key">{label}</span>
      <span className={valueClass}>{children}</span>
    </div>
  );
}

export function RoleInfoSection({ role, permissionCount }: { role: AdminRoleRow; permissionCount: number }) {
  const locale = useLocale();
  const assignedLabel = t(locale, "Assigned users", "Zugewiesene Benutzer");
  const assignedUsers = Array.isArray(role.assigned_users) ? role.assigned_users : [];
  return (
    <section className="user-edit-panel__section">
      <p className="user-edit-panel__section-label">Info</p>
      <div className="role-edit-panel__info-grid">
        <RoleInfoItem label={t(locale, "Type", "Typ")} valueClass={`admin-panel__badge${role.is_core ? "" : " admin-panel__badge--active"}`}>
          {role.is_core ? t(locale, "core", "Integriert") : t(locale, "custom", "Benutzerdefiniert")}
        </RoleInfoItem>
        <RoleInfoItem label={assignedLabel} valueClass="role-edit-panel__info-val">{role.user_count}</RoleInfoItem>
        <RoleInfoItem label={t(locale, "Active permissions", "Aktive Berechtigungen")} valueClass="role-edit-panel__info-val">{permissionCount}</RoleInfoItem>
      </div>
      {assignedUsers.length > 0 && (
        <div className="role-edit-panel__users">
          <p className="user-edit-panel__section-label" style={{ marginBottom: "0.45rem" }}>
            {assignedLabel}
          </p>
          {assignedUsers.map((u) => (
            <div key={u.id} className="role-edit-panel__user-row">
              <strong>{u.username}</strong>
              <span>{u.email}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function RoleDescriptionSection({ role, roleLoading, onSaveDescription }: RoleSectionProps & {
  onSaveDescription: (role: AdminRoleRow, description: string) => void;
}) {
  const locale = useLocale();
  const [description, setDescription] = useState(role.description ?? "");
  return (
    <section className="user-edit-panel__section">
      <p className="user-edit-panel__section-label">{t(locale, "Description", "Beschreibung")}</p>
      <div className="user-edit-panel__row">
        <input
          className="user-edit-panel__select"
          value={description}
          aria-label={t(locale, "Role description", "Beschreibung der Rolle")}
          placeholder={t(locale, "Short description of this role's purpose", "Wofür ist diese Rolle da?")}
          onChange={(e) => setDescription(e.target.value)}
        />
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={() => onSaveDescription(role, description)}
          disabled={roleLoading === `update:${role.id}`}
        >
          {roleLoading === `update:${role.id}` ? t(locale, "Saving…", "Wird gespeichert…") : t(locale, "Save", "Speichern")}
        </button>
      </div>
    </section>
  );
}

export function RoleDangerZone({ role, roleLoading, onDelete }: RoleSectionProps & { onDelete: (role: AdminRoleRow) => void }) {
  const locale = useLocale();
  const canDelete = !role.is_core && role.user_count === 0;
  return (
    <section className="user-edit-panel__section">
      <p className="user-edit-panel__section-label">{t(locale, "Danger zone", "Gefahrenbereich")}</p>
      {role.user_count > 0 ? (
        <p className="admin-panel__hint">
          {t(locale,
            `This role has ${role.user_count} assigned user${role.user_count === 1 ? "" : "s"} and cannot be deleted. Remove all assignments first.`,
            `Diese Rolle ist ${role.user_count} ${role.user_count === 1 ? "Person" : "Personen"} zugewiesen und kann nicht gelöscht werden. Entfernen Sie zuerst alle Zuweisungen.`)}
        </p>
      ) : (
        <button
          type="button"
          className="admin-panel__danger-btn"
          onClick={() => onDelete(role)}
          disabled={!canDelete || roleLoading === `delete:${role.id}`}
        >
          {roleLoading === `delete:${role.id}` ? t(locale, "Deleting…", "Wird gelöscht…") : t(locale, "Delete role", "Rolle löschen")}
        </button>
      )}
    </section>
  );
}
