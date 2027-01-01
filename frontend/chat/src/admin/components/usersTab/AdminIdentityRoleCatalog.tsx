import { AdminActionsHeader } from "../AdminActionsHeader";
import { useState } from "react";
import { EmptyLine } from "../../../layout/EmptyLine";
import { text as t, useLocale } from "../../../i18n/index";
import { roleDescription, rolePermissionsLabel } from "./identityPresentation";
import type { AdminRoleRow } from "./identityTypes";

function EditIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M4 13.75V16h2.25L14.9 7.35l-2.25-2.25L4 13.75Z" />
    </svg>
  );
}

type AdminIdentityRoleCatalogProps = {
  roles: AdminRoleRow[];
  onEditRole: (role: AdminRoleRow) => void;
};

function RoleRow({ role, onEditRole }: { role: AdminRoleRow; onEditRole: (role: AdminRoleRow) => void }) {
  const locale = useLocale();
  const description = roleDescription(role, locale);
  return (
    <tr>
      <td>
        <div className="role-catalog__name-cell">
          <strong>{role.name}</strong>
          <span
            className={`admin-panel__badge${role.is_core ? " admin-panel__badge--inactive" : " admin-panel__badge--active"}`}
          >
            {role.is_core ? t(locale, "Built-in", "Integriert") : t(locale, "Custom", "Benutzerdefiniert")}
          </span>
        </div>
      </td>
      <td className="admin-panel__cell--muted">
        {description || t(locale, "No description", "Keine Beschreibung")}
      </td>
      <td className="admin-panel__cell--muted">
        {role.user_count} {t(locale, role.user_count === 1 ? "user" : "users", "Benutzer")}
      </td>
      <td className="admin-panel__cell--muted">
        {rolePermissionsLabel(role, locale)}
      </td>
      <td className="admin-users__stack-action">
        <button
          type="button"
          className="admin-users__row-btn"
          title={t(locale, `Edit role ${role.name}`, `Rolle ${role.name} bearbeiten`)}
          aria-label={t(locale, `Edit role ${role.name}`, `Rolle ${role.name} bearbeiten`)}
          onClick={() => onEditRole(role)}
        >
          <EditIcon />
        </button>
      </td>
    </tr>
  );
}

export function AdminIdentityRoleCatalog({
  roles,
  onEditRole,
}: AdminIdentityRoleCatalogProps) {
  const locale = useLocale();
  const [query, setQuery] = useState("");
  const term = query.trim().toLowerCase();
  const shown = term ? roles.filter((role) => [
    role.name, roleDescription(role, locale), ...(role.permissions ?? []).map(({ resource, action }) => `${resource}:${action}`),
  ].some((value) => value.toLowerCase().includes(term))) : roles;
  return (
    <>
      <div className="admin-users__toolbar">
        <input type="search" className="admin-users__toolbar-input" value={query} onChange={(event) => setQuery(event.target.value)}
          aria-label={t(locale, "Search roles", "Rollen suchen")}
          placeholder={t(locale, "Search roles or permissions", "Rollen oder Berechtigungen suchen")} />
        <span role="status" className="admin-panel__hint">
          {t(locale, `${shown.length} of ${roles.length} platform roles`, `${shown.length} von ${roles.length} Plattformrollen`)}
        </span>
      </div>
      {term && !shown.length ? (
        <EmptyLine text={t(locale, "No matching roles.", "Keine passenden Rollen.")}
          action={{ label: t(locale, "Clear filters", "Filter zurücksetzen"), onClick: () => setQuery("") }} />
      ) : (
      <div className="admin-panel__table-wrap">
    <table className="admin-panel__table admin-users__role-table admin-users__stack-table">
      <thead>
        <tr>
          <th>{t(locale, "Role", "Rolle")}</th>
          <th>{t(locale, "Description", "Beschreibung")}</th>
          <th>{t(locale, "Users", "Benutzer")}</th>
          <th>{t(locale, "Permissions", "Berechtigungen")}</th>
          <AdminActionsHeader />
        </tr>
      </thead>
      <tbody>
        {shown.map((role) => <RoleRow key={role.id} role={role} onEditRole={onEditRole} />)}
      </tbody>
    </table>
      </div>
      )}
    </>
  );
}
