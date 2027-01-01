import { text as t, useLocale } from "../../../i18n/index";
import type { FormEvent } from "react";

import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { AdminUserEditPanel } from "./AdminUserEditPanel";
import { AdminUserAccountsTable } from "./AdminUserAccountsTable";
import { AdminUserCreateForm } from "./AdminUserCreateForm";
import { useCreatedUser } from "./useCreatedUser";
import { CreatedUserNotice } from "./createdUserNotice";
import { EmptyLine } from "../../../layout/EmptyLine";
import type {
  AdminIdentityGroupRow,
  AdminUserApiKeyRow,
  AdminUserOidcIdentityRow,
  AdminUserRow,
} from "./identityTypes";

type AdminUserAccountsPanelProps = {
  users: AdminUserRow[];
  totalUsers: number;
  roleNames: string[];
  groups: AdminIdentityGroupRow[];
  currentUserId?: string;
  userQuery: string;
  userStatusFilter: "all" | "active" | "inactive";
  userActionError: string | null;
  userActionLoading: string | null;
  showCreateUser: boolean;
  newUsername: string;
  newEmail: string;
  newPassword: string;
  newDisplayName: string;
  newAccountType: string;
  newRole: string;
  formError: string | null;
  formLoading: boolean;
  editingUser: AdminUserRow | null;
  apiKeys: AdminUserApiKeyRow[];
  apiKeyName: string;
  apiKeyScopes: string;
  apiKeyExpiresAt: string;
  apiKeyCreatedSecret: string | null;
  apiKeyError: string | null;
  apiKeyLoading: string | null;
  oidcIdentities: AdminUserOidcIdentityRow[];
  oidcIdentityError: string | null;
  oidcIdentityLoading: boolean;
  setShowCreateUser: (value: boolean | ((value: boolean) => boolean)) => void;
  setUserQuery: (value: string) => void;
  setUserStatusFilter: (value: "all" | "active" | "inactive") => void;
  setNewUsername: (value: string) => void;
  setNewEmail: (value: string) => void;
  setNewPassword: (value: string) => void;
  setNewDisplayName: (value: string) => void;
  setNewAccountType: (value: string) => void;
  setNewRoles: (value: string) => void;
  setApiKeyName: (value: string) => void;
  setApiKeyScopes: (value: string) => void;
  setApiKeyExpiresAt: (value: string) => void;
  onCreateUser: (event: FormEvent<HTMLFormElement>) => void | Promise<void>;
  onEditUser: (user: AdminUserRow) => void;
  onCloseEditPanel: () => void;
  onSaveProfile: (
    userId: string,
    payload: {
      username: string;
      email: string;
      display_name: string;
      account_type: string;
    },
  ) => Promise<void>;
  onSaveRole: (userId: string, roles: string[]) => void | Promise<void>;
  onSaveGroups: (
    user: AdminUserRow,
    groupIds: string[],
  ) => void | Promise<boolean | void>;
  onResetPassword: (userId: string, password: string) => Promise<void>;
  onToggleUserStatus: (user: AdminUserRow) => void | Promise<void>;
  onCreateApiKey: (event: FormEvent) => void;
  onRevokeApiKey: (key: AdminUserApiKeyRow) => void;
};

// "New user" in the page header, and the section title with the shown and total counts.
function UserAccountsHeader({ shownUsers, totalUsers, onNewUser }: {
  shownUsers: number;
  totalUsers: number;
  onNewUser: () => void;
}) {
  const locale = useLocale();
  return (
    <>
      <AdminHeaderActions>
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          onClick={onNewUser}
          data-testid="user-create-open"
        >
          {t(locale, "New user", "Neuer Benutzer")}
        </button>
      </AdminHeaderActions>
      <div className="admin-panel__section-header">
        <span>
          {t(locale, "User accounts", "Benutzerkonten")} ({shownUsers}/{totalUsers})
        </span>
      </div>
    </>
  );
}

// Users exist, but the search or status filter hides them all.
function NoMatchingUsers({ onClearFilters }: { onClearFilters: () => void }) {
  const locale = useLocale();
  return (
    <EmptyLine
      text={t(locale, "No user accounts match these filters.", "Keine Benutzerkonten entsprechen diesen Filtern.")}
      action={{ label: t(locale, "Clear filters", "Filter zurücksetzen"), onClick: onClearFilters }}
      testId="users-filtered-empty"
    />
  );
}

// Search and the status filter above the table.
function UserAccountsToolbar({ userQuery, userStatusFilter, setUserQuery, setUserStatusFilter }: Pick<
  AdminUserAccountsPanelProps, "userQuery" | "userStatusFilter" | "setUserQuery" | "setUserStatusFilter"
>) {
  const locale = useLocale();
  return (
    <section className="admin-users__toolbar">
      <input
        className="admin-users__toolbar-input"
        value={userQuery}
        onChange={(e) => setUserQuery(e.target.value)}
        placeholder={t(locale, "Search users...", "Benutzer, Rollen oder Gruppen suchen")}
        aria-label={t(locale, "Search users", "Benutzer suchen")}
      />
      <select
        className="admin-users__toolbar-select"
        value={userStatusFilter}
        onChange={(e) =>
          setUserStatusFilter(e.target.value as "all" | "active" | "inactive")
        }
        aria-label={t(locale, "Filter user status", "Benutzerstatus filtern")}
      >
        <option value="all">{t(locale, "All users", "Alle Benutzer")}</option>
        <option value="active">{t(locale, "Active users", "Aktive Benutzer")}</option>
        <option value="inactive">{t(locale, "Inactive users", "Inaktive Benutzer")}</option>
      </select>
    </section>
  );
}

// The create form, with the panel's drafts and setters; submitting and closing are noted for the "created" notice.
function UserCreateSection({ creation, setShowCreateUser, onCreateUser, ...form }: AdminUserAccountsPanelProps & {
  creation: ReturnType<typeof useCreatedUser>;
}) {
  return (
    <AdminUserCreateForm
      {...form}
      onCreateUser={(event) => {
        creation.submitted();
        return onCreateUser(event);
      }}
      onClose={() => {
        creation.closed();
        setShowCreateUser(false);
      }}
    />
  );
}

// The edit panel of one user: profile, roles, groups, password, API keys and sign-in identities.
function UserEditSection({
  editingUser,
  roleNames,
  groups,
  apiKeys,
  apiKeyName,
  apiKeyScopes,
  apiKeyExpiresAt,
  apiKeyCreatedSecret,
  apiKeyError,
  apiKeyLoading,
  oidcIdentities,
  oidcIdentityError,
  oidcIdentityLoading,
  userActionError,
  userActionLoading,
  setApiKeyName,
  setApiKeyScopes,
  setApiKeyExpiresAt,
  onCloseEditPanel,
  onSaveProfile,
  onSaveRole,
  onSaveGroups,
  onResetPassword,
  onCreateApiKey,
  onRevokeApiKey,
}: AdminUserAccountsPanelProps & { editingUser: AdminUserRow }) {
  return (
    <AdminUserEditPanel
      user={editingUser}
      actionError={userActionError}
      roleNames={roleNames}
      groups={groups}
      apiKeys={apiKeys}
      apiKeyName={apiKeyName}
      apiKeyScopes={apiKeyScopes}
      apiKeyExpiresAt={apiKeyExpiresAt}
      apiKeyCreatedSecret={apiKeyCreatedSecret}
      apiKeyError={apiKeyError}
      apiKeyLoading={apiKeyLoading}
      oidcIdentities={oidcIdentities}
      oidcIdentityError={oidcIdentityError}
      oidcIdentityLoading={oidcIdentityLoading}
      userActionLoading={userActionLoading}
      setApiKeyName={setApiKeyName}
      setApiKeyScopes={setApiKeyScopes}
      setApiKeyExpiresAt={setApiKeyExpiresAt}
      onClose={onCloseEditPanel}
      onSaveProfile={onSaveProfile}
      onSaveRole={onSaveRole}
      onSaveGroups={onSaveGroups}
      onResetPassword={onResetPassword}
      onCreateApiKey={onCreateApiKey}
      onRevokeApiKey={onRevokeApiKey}
    />
  );
}

export function AdminUserAccountsPanel(props: AdminUserAccountsPanelProps) {
  const {
    users,
    totalUsers,
    groups,
    currentUserId,
    userActionError,
    userActionLoading,
    showCreateUser,
    editingUser,
    setShowCreateUser,
    onEditUser,
    onToggleUserStatus,
  } = props;
  const creation = useCreatedUser(props);
  const filtered = Boolean(props.userQuery.trim()) || props.userStatusFilter !== "all";
  const clearFilters = () => {
    props.setUserQuery("");
    props.setUserStatusFilter("all");
  };
  return (
    <div className="admin-users">
      <UserAccountsHeader
        shownUsers={users.length}
        totalUsers={totalUsers}
        onNewUser={() => {
          creation.dismiss();
          setShowCreateUser(true);
        }}
      />

      <UserAccountsToolbar {...props} />

      {userActionError && !editingUser ? (
        <div className="admin-panel__error" role="alert">{userActionError}</div>
      ) : null}
      <CreatedUserNotice created={creation.created} users={users} onClearFilters={clearFilters} />

      {showCreateUser ? <UserCreateSection {...props} creation={creation} /> : null}

      {users.length === 0 && filtered && totalUsers > 0 ? (
        <NoMatchingUsers onClearFilters={clearFilters} />
      ) : (
        <AdminUserAccountsTable
          users={users}
          groups={groups}
          currentUserId={currentUserId}
          createdUsername={creation.created}
          userActionLoading={userActionLoading}
          onEditUser={onEditUser}
          onToggleUserStatus={onToggleUserStatus}
        />
      )}

      {editingUser ? <UserEditSection {...props} editingUser={editingUser} /> : null}
    </div>
  );
}
