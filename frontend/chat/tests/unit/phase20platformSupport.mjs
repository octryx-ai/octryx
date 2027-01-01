// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/phase20platform.test.mjs
//
// Platform admin, identities and users: a change names its platform-wide reach first, a failed request keeps what was
// typed or already shown, and an unread list is never presented as an empty one. Requests are stubs; names invented.
import assert from "node:assert/strict";

import { test } from "node:test";

import { createElement } from "react";

import TestRenderer from "react-test-renderer";

import { loadStubbed } from "./adminGuardStubLoader.mjs";

import { load } from "./adminPartsLoader.mjs";

import { act, byTestId, text, tick } from "./settingsRenderHarness.mjs";

const noop = () => {};

const USERS = "admin/components/usersTab/";

const all = (view, type) => view.root.findAll((node) => node.type === type);

const button = (view, label) => all(view, "button").find((node) => text(node) === label);

const alerts = (view) => view.root.findAll((node) => typeof node.type === "string" && node.props.role === "alert").map(text);

const dialog = (view) => view.root.findAll((node) => node.props.role === "alertdialog")[0];

const plain = (value) => JSON.parse(JSON.stringify(value));

async function mount(Component, props = {}) {
  let view;
  await act(async () => { view = TestRenderer.create(createElement(Component, props)); });
  await tick();
  return view;
}

const rerender = (view, Component, props) => act(async () => { view.update(createElement(Component, props)); });

// --- Users ----------------------------------------------------------------------------------------------------------

const user = (patch = {}) => ({ id: "u1", username: "ada", email: "ada@example.test", display_name: "Ada", account_type: "human",
  is_active: true, roles: ["viewer"], groups: [], ...patch });

const accountsProps = (patch = {}) => ({
  users: [user()], totalUsers: 1, roleNames: ["viewer", "operator"], groups: [], currentUserId: "me", userQuery: "", userStatusFilter: "all",
  userActionError: null, userActionLoading: null, showCreateUser: false, newUsername: "", newEmail: "", newPassword: "", newDisplayName: "",
  newAccountType: "human", newRole: "viewer", formError: null, formLoading: false, editingUser: null, apiKeys: [], apiKeyName: "",
  apiKeyScopes: "", apiKeyExpiresAt: "", apiKeyCreatedSecret: null, apiKeyError: null, apiKeyLoading: null, oidcIdentities: [],
  oidcIdentityError: null, oidcIdentityLoading: false, setShowCreateUser: noop, setUserQuery: noop, setUserStatusFilter: noop,
  setNewUsername: noop, setNewEmail: noop, setNewPassword: noop, setNewDisplayName: noop, setNewAccountType: noop, setNewRoles: noop,
  setApiKeyName: noop, setApiKeyScopes: noop, setApiKeyExpiresAt: noop, onCreateUser: noop, onEditUser: noop, onCloseEditPanel: noop,
  onSaveProfile: async () => {}, onSaveRole: noop, onSaveGroups: noop, onResetPassword: async () => {}, onToggleUserStatus: noop,
  onCreateApiKey: noop, onRevokeApiKey: noop, ...patch,
});

// --- Platform roles and groups ----------------------------------------------------------------------------------------

const role = (patch = {}) => ({ id: "r1", name: "auditor", description: "Reads", is_core: false, user_count: 0, permissions: [], assigned_users: [], ...patch });

const CATALOG = [{ resource: "auth", action: "login" }, { resource: "audit", action: "read" }];

const rolesProps = (patch = {}) => ({ roles: [role()], permissionCatalog: CATALOG, roleName: "", roleDescription: "", roleLoading: null, roleError: null,
  editingRole: role(), showCreateRole: false, setRoleName: noop, setRoleDescription: noop, setShowCreateRole: noop, onCreateRole: noop,
  onLoadRoles: noop, onEditRole: noop, onCloseEditPanel: noop, onDeleteRole: noop, onUpdateRoleDescription: noop, onUpdateRolePermissions: noop, ...patch });

const boxes = (view) => all(view, "input").filter((node) => node.props.type === "checkbox");

const group = (patch = {}) => ({ id: "g1", name: "Ops", description: "", is_active: true, rls_attributes: [], member_count: 2, created_at: null, ...patch });

const groupsProps = (patch = {}) => ({ groups: [group()], groupName: "", groupDescription: "", groupError: null, groupLoading: null, editingGroup: group(),
  showCreateGroup: false, setGroupName: noop, setGroupDescription: noop, setShowCreateGroup: noop, onCreateGroup: noop, onRefresh: noop,
  onEditGroup: noop, onCloseEditPanel: noop, onUpdateGroup: noop, onToggleGroup: noop, onDeleteGroup: noop, ...patch });

// --- Sign-in ----------------------------------------------------------------------------------------------------------

const provider = (patch = {}) => ({ id: "p1", name: "Example SSO", providerType: "oidc", issuerUrl: "https://idp.example.test", isActive: true, autoProvisionUsers: true, ...patch });

const draft = (patch = {}) => ({ name: "Example SSO", providerType: "oidc", issuerUrl: "", discoveryUrl: "", clientId: "", scopes: "", claimMappings: {},
  groupRoleMappings: [], groupGroupMappings: [], defaultRoles: new Set(), defaultGroupIds: new Set(), autoProvisionUsers: true, isActive: true, ...patch });

const providersProps = (patch = {}) => ({ providers: [provider()], drafts: { p1: draft() }, roles: [], groups: [], loading: null, error: null,
  onRefresh: noop, onCreateProvider: noop, onUpdateDraft: noop, onSave: noop, ...patch });

const loadProviders = () => loadStubbed(`${USERS}AdminIdentityProvidersPanel.tsx`, ["/SignInPasswordCard", "/AdminSsoSetupGuide", "/AdminHeaderSlot"]).AdminIdentityProvidersPanel;

const createForm = (view) => all(view, "form").find((node) => node.props.id === "oidc-provider-create-form");

// --- Access check -----------------------------------------------------------------------------------------------------

const access = (name, patch = {}, effective = {}) => ({ user: { id: name, username: name, email: `${name}@example.test`, display_name: "", is_active: true, ...patch },
  roles: ["viewer"], groups: [], permissions: [], assigned_projects: [{ id: "w1", name: "Harbor", role: "member" }], rules: [],
  effective: { can_use_chat: true, can_open_admin_panel: false, visible_project_count: 1, assigned_project_count: 1, ...effective } });

// --- Devices and version ----------------------------------------------------------------------------------------------

const device = (id, patch = {}) => ({ id, name: id, os: "linux", status: "active", owner_name: "ada", connected: false, last_seen_at: null, ...patch });

export { assert, test, createElement, loadStubbed, load, act, byTestId, text, tick, noop, USERS, all, button, alerts, dialog, plain, mount, rerender, user, accountsProps, role, rolesProps, boxes, group, groupsProps, provider, draft, providersProps, loadProviders, createForm, access, device };
