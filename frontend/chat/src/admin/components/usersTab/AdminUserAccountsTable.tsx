import { text as t, useLocale } from "../../../i18n/index";
import type { AdminIdentityGroupRow, AdminUserRow } from "./identityTypes";

import "./identityPages.css";
import { ActionMenu } from "../../../features/workflowSurfaces/ActionMenu";
import { isCreatedUser } from "./useCreatedUser";
import { userDisplayName } from "./userDisplayName";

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

type AdminUserAccountsTableProps = {
  users: AdminUserRow[];
  groups: AdminIdentityGroupRow[];
  currentUserId?: string;
  // The user created last: their row is marked.
  createdUsername?: string | null;
  userActionLoading: string | null;
  onEditUser: (user: AdminUserRow) => void;
  onToggleUserStatus: (user: AdminUserRow) => void | Promise<void>;
};

/** The first two names and how many more there are; the cell's title carries all of them. */
function summarizeNames(names: string[]): string {
  if (names.length === 0) return "—";
  const shown = names.slice(0, 2).join(", ");
  return names.length > 2 ? `${shown} +${names.length - 2}` : shown;
}

type UserRowActionsProps = { user: AdminUserRow } & Pick<
  AdminUserAccountsTableProps,
  "userActionLoading" | "onEditUser" | "onToggleUserStatus"
>;

function UserRowActions({ user, userActionLoading, onEditUser, onToggleUserStatus }: UserRowActionsProps) {
  const locale = useLocale();
  return (
    <div className="admin-users__row-actions">
      <button
        type="button"
        className="admin-users__row-btn"
        title={t(locale, "Edit user", "Benutzer bearbeiten")}
        aria-label={t(locale, `Edit user ${userDisplayName(user)}`, `Benutzer ${userDisplayName(user)} bearbeiten`)}
        onClick={() => onEditUser(user)}
      >
        <EditIcon />
      </button>
      {/* Deactivate sits in the row's ⋯ menu. */}
      <ActionMenu row={{ objectName: userDisplayName(user) }} items={[
        { label: user.is_active ? t(locale, "Deactivate", "Deaktivieren") : t(locale, "Reactivate", "Reaktivieren"), danger: user.is_active,
          disabled: userActionLoading === `status:${user.id}`, onSelect: () => void onToggleUserStatus(user) },
      ]} />
    </div>
  );
}

function UserAccountRow({ user, isSelf, created, ...actions }: UserRowActionsProps & { isSelf: boolean; created: boolean }) {
  const locale = useLocale();
  const groupNames = user.groups.map((group) => group.name);
  return (
    <tr
      className={user.is_active ? "" : "admin-panel__row--inactive"}
      data-created={created || undefined}
    >
      <td className="admin-users__identity-cell">
        <strong>{user.username}</strong>
        {user.account_type === "technical" ? (
          <span className="admin-panel__badge admin-users__type-badge">{t(locale, "Technical", "Technisch")}</span>
        ) : null}
        <div className="admin-panel__cell--muted">
          {user.display_name && user.display_name !== user.username ? `${user.display_name} · ` : ""}
          {user.email}
        </div>
      </td>
      <td className="admin-panel__cell--muted" data-label={t(locale, "Roles", "Rollen")} title={user.roles.join(", ") || undefined}>
        {summarizeNames(user.roles)}
      </td>
      <td className="admin-panel__cell--muted" data-label={t(locale, "Groups", "Gruppen")} title={groupNames.join(", ") || undefined}>
        {summarizeNames(groupNames)}
      </td>
      <td>
        <span
          className={`admin-panel__badge ${user.is_active ? "admin-panel__badge--active" : "admin-panel__badge--inactive"}`}
        >
          {user.is_active ? t(locale, "Active", "Aktiv") : t(locale, "Inactive", "Inaktiv")}
        </span>
      </td>
      <td>
        {isSelf ? (
          <span className="admin-users__self-badge">{t(locale, "You", "Sie")}</span>
        ) : (
          <UserRowActions user={user} {...actions} />
        )}
      </td>
    </tr>
  );
}

export function AdminUserAccountsTable({
  users,
  currentUserId,
  createdUsername = null,
  userActionLoading,
  onEditUser,
  onToggleUserStatus,
}: AdminUserAccountsTableProps) {
  const locale = useLocale();
  return (
    <div className="admin-panel__table-wrap">
    <table className="admin-panel__table admin-users__accounts-table">
      <thead>
        <tr>
          <th>{t(locale, "User", "Benutzer")}</th>
          <th>{t(locale, "Roles", "Rollen")}</th>
          <th>{t(locale, "Groups", "Gruppen")}</th>
          <th>{t(locale, "Status", "Status")}</th>
          <th><span className="admin-users__sr-only">{t(locale, "Actions", "Aktionen")}</span></th>
        </tr>
      </thead>
      <tbody>
        {users.map((user) => (
          <UserAccountRow
            key={user.id}
            user={user}
            isSelf={currentUserId !== undefined && user.id === currentUserId}
            created={isCreatedUser(user, createdUsername)}
            userActionLoading={userActionLoading}
            onEditUser={onEditUser}
            onToggleUserStatus={onToggleUserStatus}
          />
        ))}
      </tbody>
    </table>
    </div>
  );
}
