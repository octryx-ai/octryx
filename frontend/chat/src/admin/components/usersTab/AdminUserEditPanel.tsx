// Admin user edit panel: profile, roles, groups, password, linked accounts, SSO identities and API keys of one user.
import { AdminUserApiKeysSection } from "./AdminUserApiKeysSection";
import { AdminUserGroupsSection } from "./AdminUserGroupsSection";
import { AdminUserOidcIdentitiesPanel } from "./AdminUserOidcIdentitiesPanel";
import { AdminUserProfileSection } from "./AdminUserProfileSection";
import { LinkedAccountsPanel } from "../../../features/profile/LinkedAccountsPanel";
import { AdminUserPasswordSection, AdminUserRolesSection } from "./adminUserEditSections";
import { createAdminUserEditHandlers, useAdminUserEditState } from "./adminUserEditState";
import type { AdminUserEditPanelProps } from "./adminUserEditTypes";
import { SidePanel } from "../../../layout/SidePanel";

function apiKeySectionProps(props: AdminUserEditPanelProps) {
  const { apiKeys, apiKeyName, apiKeyScopes, apiKeyExpiresAt, apiKeyCreatedSecret, apiKeyError, apiKeyLoading,
    setApiKeyName, setApiKeyScopes, setApiKeyExpiresAt, onCreateApiKey, onRevokeApiKey } = props;
  return { apiKeys, apiKeyName, apiKeyScopes, apiKeyExpiresAt, apiKeyCreatedSecret, apiKeyError, apiKeyLoading,
    setApiKeyName, setApiKeyScopes, setApiKeyExpiresAt, onCreateApiKey, onRevokeApiKey };
}

export function AdminUserEditPanel(props: AdminUserEditPanelProps) {
  const { user, roleNames, groups, oidcIdentities, oidcIdentityError, oidcIdentityLoading, onClose } = props;
  const s = useAdminUserEditState(user);

  if (!user) return null;

  const roleOptions = Array.from(new Set([...roleNames, ...s.selectedRoles])).map(
    (name) => ({ id: name, name }),
  );
  const { handleSaveProfile, handleSaveRole, handleSaveGroups, handleResetPassword } = createAdminUserEditHandlers(user, s, props);

  // A refused group change arrives as the page's action error; it is shown at the groups it belongs to.
  const groupsNote = s.notes.groups?.tone === "error" && props.actionError ? { ...s.notes.groups, text: props.actionError } : s.notes.groups;

  return (
    <SidePanel title={user.username} subtitle="Edit user" onClose={onClose} testId="user-edit-panel">
      <AdminUserProfileSection
        username={s.username} setUsername={s.setUsername} email={s.email} setEmail={s.setEmail}
        displayName={s.displayName} setDisplayName={s.setDisplayName}
        accountType={s.accountType} setAccountType={s.setAccountType}
        note={s.notes.profile} profileSaving={Boolean(s.saving.profile)} handleSaveProfile={handleSaveProfile}
      />
      <AdminUserRolesSection roleOptions={roleOptions} selectedRoles={s.selectedRoles} setSelectedRoles={s.setSelectedRoles}
        note={s.notes.roles} roleSaving={Boolean(s.saving.roles)} onSave={() => void handleSaveRole()} />
      <AdminUserGroupsSection
        groups={groups} selectedGroupIds={s.selectedGroupIds} setSelectedGroupIds={s.setSelectedGroupIds}
        note={groupsNote} groupsSaving={Boolean(s.saving.groups)} onSave={() => void handleSaveGroups()}
      />
      <AdminUserPasswordSection newPassword={s.newPassword} setNewPassword={s.setNewPassword} note={s.notes.password}
        pwSaving={Boolean(s.saving.password)} onSubmit={(e) => void handleResetPassword(e)} />
      <LinkedAccountsPanel key={user.id} userId={user.id} ownAccounts={false} />
      <AdminUserOidcIdentitiesPanel
        identities={oidcIdentities}
        loading={oidcIdentityLoading}
        error={oidcIdentityError}
      />
      <AdminUserApiKeysSection {...apiKeySectionProps(props)} />
    </SidePanel>
  );
}
