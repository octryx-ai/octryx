import { assert, test, loadStubbed, load, act, byTestId, text, tick, noop, USERS, all, button, alerts, dialog, plain, mount, rerender, user, accountsProps, role, rolesProps, boxes, group, groupsProps, provider, draft, providersProps, loadProviders, createForm, access, device } from "./phase20platformSupport.mjs";

test("a user row shows every role and names its Edit button", async () => {
  const { AdminUserAccountsTable } = load(`${USERS}AdminUserAccountsTable.tsx`);
  const view = await mount(AdminUserAccountsTable, { users: [user({ roles: ["viewer", "operator", "auditor"] })], groups: [],
    userActionLoading: null, onEditUser: noop, onToggleUserStatus: noop });
  assert.match(text(view.root), /viewer, operator \+1/);
  assert.equal(all(view, "button").filter((node) => node.props["aria-label"] === "Edit user Ada").length, 1);
  act(() => view.unmount());
});

test("filters without a match offer to clear both of them", async () => {
  const { AdminUserAccountsPanel } = load(`${USERS}AdminUserAccountsPanel.tsx`);
  const set = [];
  const view = await mount(AdminUserAccountsPanel, accountsProps({ users: [], totalUsers: 4, userQuery: "zz", userStatusFilter: "inactive",
    setUserQuery: (value) => set.push(value), setUserStatusFilter: (value) => set.push(value) }));
  assert.match(text(view.root), /No user accounts match these filters\./);
  act(() => button(view, "Clear filters").props.onClick());
  assert.deepEqual(set, ["", "all"]);
  act(() => view.unmount());
});

test("a created user is confirmed and marked; one hidden by the filter says so; a refused or cancelled one is not", async () => {
  const { AdminUserAccountsPanel } = load(`${USERS}AdminUserAccountsPanel.tsx`);
  const open = accountsProps({ showCreateUser: true, newUsername: "grace" });
  const submit = (view) => act(async () => {
    view.root.findAll((node) => node.type === "form" && node.props.id === "admin-user-create-form")[0].props.onSubmit({ preventDefault: noop });
  });
  const view = await mount(AdminUserAccountsPanel, open);
  await submit(view);
  await rerender(view, AdminUserAccountsPanel, { ...open, formError: "Username is taken" });
  assert.equal(byTestId(view, "user-created").length, 0);
  await submit(view);
  await rerender(view, AdminUserAccountsPanel, accountsProps({ users: [user(), user({ id: "u2", username: "grace" })], totalUsers: 2 }));
  assert.match(text(byTestId(view, "user-created")[0]), /User grace created\./);
  assert.equal(all(view, "tr").filter((node) => node.props["data-created"]).length, 1);
  await rerender(view, AdminUserAccountsPanel, accountsProps({ totalUsers: 2, userQuery: "ada" }));
  assert.match(text(byTestId(view, "user-created")[0]), /hidden by the current filters/);
  act(() => view.unmount());

  const cancelled = await mount(AdminUserAccountsPanel, open);
  await submit(cancelled);
  await act(async () => button(cancelled, "Cancel").props.onClick());
  await rerender(cancelled, AdminUserAccountsPanel, accountsProps({ totalUsers: 2 }));
  assert.equal(byTestId(cancelled, "user-created").length, 0);
  act(() => cancelled.unmount());
});

test("a refused role, profile or group change stays in the user panel with its reason", async () => {
  const { AdminUserAccountsPanel } = load(`${USERS}AdminUserAccountsPanel.tsx`);
  const props = accountsProps({ editingUser: user(), onSaveRole: async () => { throw new Error("The last administrator keeps this role"); },
    onSaveProfile: async () => { throw new Error("Email is in use"); }, onSaveGroups: async () => false });
  const view = await mount(AdminUserAccountsPanel, props);
  const section = (title) => view.root.findAll((node) => node.props.className === "user-edit-panel__section" && text(node).startsWith(title))[0];
  const save = (title) => section(title).findAll((node) => node.type === "button" && text(node) === "Save")[0];
  await act(async () => save("Roles").props.onClick());
  assert.match(text(section("Roles")), /The last administrator keeps this role/);
  await act(async () => section("Profile").findAll((node) => node.type === "form")[0].props.onSubmit({ preventDefault: noop }));
  assert.match(text(section("Profile")), /Email is in use/);
  await act(async () => save("Groups").props.onClick());
  await rerender(view, AdminUserAccountsPanel, { ...props, userActionError: "Group is inactive" });
  assert.match(text(section("Groups")), /Group is inactive/);
  assert.equal(view.root.findAll((node) => typeof node.type === "string" && node.props.role === "dialog").length, 1, "a real dialog: Escape and focus");
  act(() => view.unmount());
});

test("a successful role change says Saved", async () => {
  const { AdminUserAccountsPanel } = load(`${USERS}AdminUserAccountsPanel.tsx`);
  const view = await mount(AdminUserAccountsPanel, accountsProps({ editingUser: user(), onSaveRole: async () => {} }));
  const section = () => view.root.findAll((node) => node.props.className === "user-edit-panel__section" && text(node).startsWith("Roles"))[0];
  await act(async () => section().findAll((node) => node.type === "button" && text(node) === "Save")[0].props.onClick());
  assert.match(text(section()), /Saved/);
  act(() => view.unmount());
});

test("the user requests report a refusal to their caller, never in a browser alert", async () => {
  const shown = [];
  const requests = load("admin/hooks/adminUserRequests.ts", { alert: (message) => shown.push(message) });
  const args = { readJson: async () => { throw new Error("Refused"); }, setUsers: noop };
  await assert.rejects(requests.changeUserRoles(args, "u1", ["viewer"]), /Refused/);
  await assert.rejects(requests.updateUser(args, "u1", {}), /Refused/);
  await assert.rejects(requests.resetUserPassword(args, "u1", "invented-value"), /Refused/);
  assert.deepEqual(shown, []);
});

test("a second permission keeps the first: the open role follows the saved row", async () => {
  const { AdminRolesPanel } = load(`${USERS}AdminRolesPanel.tsx`);
  const saved = [];
  const props = rolesProps({ onUpdateRolePermissions: (_role, permissions) => saved.push(plain(permissions)) });
  const view = await mount(AdminRolesPanel, props);
  await act(async () => boxes(view)[0].props.onChange({ target: { checked: true } }));
  await rerender(view, AdminRolesPanel, { ...props, roles: [role({ permissions: saved[0] })] });
  await act(async () => boxes(view)[1].props.onChange({ target: { checked: true } }));
  assert.deepEqual(saved[1], [{ resource: "audit", action: "read" }, { resource: "auth", action: "login" }]);
  act(() => view.unmount());
});

test("a permission of an assigned role names the people it reaches before it is saved", async () => {
  const { AdminRolesPanel } = load(`${USERS}AdminRolesPanel.tsx`);
  const saved = [];
  const assigned = role({ user_count: 3 });
  const view = await mount(AdminRolesPanel, rolesProps({ roles: [assigned], editingRole: assigned, roleError: "Refused",
    onUpdateRolePermissions: (_role, permissions) => saved.push(plain(permissions)) }));
  assert.deepEqual(alerts(view), ["Refused"], "the refusal shows in the open panel, once");
  await act(async () => boxes(view)[0].props.onChange({ target: { checked: true } }));
  assert.equal(saved.length, 0);
  assert.match(text(dialog(view)), /3 assigned users across the platform/);
  await act(async () => button(view, "Cancel").props.onClick());
  assert.equal(saved.length, 0);
  await act(async () => boxes(view)[0].props.onChange({ target: { checked: true } }));
  await act(async () => button(view, "Grant permission").props.onClick());
  assert.deepEqual(saved, [[{ resource: "auth", action: "login" }]]);
  assert.equal(dialog(view), undefined);
  act(() => view.unmount());
});

test("leaving the role description does not save it; Save does", async () => {
  const { RoleDescriptionSection } = load(`${USERS}adminRoleEditSections.tsx`);
  const saved = [];
  const view = await mount(RoleDescriptionSection, { role: role(), roleLoading: null, onSaveDescription: (_role, value) => saved.push(value) });
  const input = all(view, "input")[0];
  assert.equal(input.props.onBlur, undefined);
  await act(async () => input.props.onChange({ target: { value: "Reads the audit log" } }));
  await act(async () => button(view, "Save").props.onClick());
  assert.deepEqual(saved, ["Reads the audit log"]);
  act(() => view.unmount());
});

test("deactivating a group names its members first, and the panel then shows the saved status", async () => {
  const { AdminGroupsPanel } = load(`${USERS}AdminGroupsPanel.tsx`);
  const toggled = [];
  const props = groupsProps({ onToggleGroup: (row) => toggled.push(row.id) });
  const view = await mount(AdminGroupsPanel, props);
  await act(async () => button(view, "Deactivate").props.onClick());
  assert.deepEqual(toggled, []);
  assert.match(text(dialog(view)), /2 members across the platform/);
  await act(async () => button(view, "Deactivate Ops").props.onClick());
  assert.deepEqual(toggled, ["g1"]);
  await rerender(view, AdminGroupsPanel, { ...props, groups: [group({ is_active: false })] });
  assert.ok(button(view, "Reactivate"), "the open panel follows the saved row");
  await rerender(view, AdminGroupsPanel, { ...props, groupError: "Refused" });
  assert.deepEqual(alerts(view), ["Refused"]);
  act(() => view.unmount());
});

test("groups that could not be read are not called empty and can be read again", async () => {
  const { AdminGroupsPanel } = load(`${USERS}AdminGroupsPanel.tsx`);
  let retries = 0;
  const view = await mount(AdminGroupsPanel, groupsProps({ groups: [], editingGroup: null, groupError: "Offline", onRefresh: () => { retries += 1; } }));
  assert.doesNotMatch(text(view.root), /No groups yet|Groups \(0\)/);
  act(() => button(view, "Try again").props.onClick());
  assert.equal(retries, 1);
  act(() => view.unmount());
});

test("a refused provider registration keeps the dialog and its values; an accepted one opens the mappings", async () => {
  const Panel = loadProviders();
  let answer = null;
  const props = providersProps({ onCreateProvider: async () => answer });
  const view = await mount(Panel, props);
  await act(async () => byTestId(view, "oidc-provider-create-open")[0].props.onClick());
  await act(async () => createForm(view).findAll((node) => node.type === "input")[0].props.onChange({ target: { value: "Kept name" } }));
  await act(async () => createForm(view).props.onSubmit({ preventDefault: noop }));
  await rerender(view, Panel, { ...props, error: "Issuer unreachable" });
  assert.equal(createForm(view).findAll((node) => node.type === "input")[0].props.value, "Kept name");
  assert.deepEqual(alerts(view), ["Issuer unreachable"]);
  answer = "p1";
  await act(async () => createForm(view).props.onSubmit({ preventDefault: noop }));
  assert.equal(createForm(view), undefined);
  assert.ok(byTestId(view, "oidc-provider-save").length > 0);
  act(() => view.unmount());
});

test("an incomplete mapping is marked and nothing is sent; a complete one saves and says so", async () => {
  const Panel = loadProviders();
  const saved = [];
  const props = providersProps({ drafts: { p1: draft({ groupRoleMappings: [{ external: "ext-ops", targets: [] }] }) },
    onSave: async (row) => { saved.push(row.id); return true; } });
  const view = await mount(Panel, props);
  await act(async () => all(view, "tr").find((node) => node.props["data-row-key"] === "p1").props.onClick());
  await act(async () => byTestId(view, "oidc-provider-save")[0].props.onClick());
  assert.deepEqual(saved, []);
  assert.match(text(view.root), /Nothing was saved\./);
  assert.equal(all(view, "input").filter((node) => node.props["aria-invalid"] === true).length, 1);
  await rerender(view, Panel, { ...props, drafts: { p1: draft({ groupRoleMappings: [{ external: "ext-ops", targets: ["viewer"] }] }) } });
  await act(async () => byTestId(view, "oidc-provider-save")[0].props.onClick());
  assert.deepEqual(saved, ["p1"]);
  assert.match(text(view.root), /Sign-in settings saved\./);
  await rerender(view, Panel, { ...props, drafts: { p1: draft({ isActive: false }) } });
  assert.match(text(view.root), /turns this sign-in off/);
  act(() => view.unmount());
});

test("the provider requests tell their caller whether they worked", async () => {
  const { createProvider, saveProvider } = load(`${USERS}identityProviderRequests.ts`);
  const setters = { setProviders: noop, setProviderDrafts: noop, setProviderLoading: noop, setProviderError: noop };
  const payload = { name: "n", issuerUrl: "", discoveryUrl: "", clientId: "", clientSecret: "", scopes: "" };
  const refuse = async () => { throw new Error("no"); };
  const fullDraft = draft();
  assert.equal(await createProvider(async () => provider({ id: "p9" }), payload, setters), "p9");
  assert.equal(await createProvider(refuse, payload, setters), null);
  assert.equal(await saveProvider(async () => provider(), provider(), fullDraft, setters), true);
  assert.equal(await saveProvider(refuse, provider(), fullDraft, setters), false);
});

test("the access check names the cause, status first, and finds one person", async () => {
  const { AdminEffectiveAccessPanel } = loadStubbed(`${USERS}AdminEffectiveAccessPanel.tsx`, [], {}, { "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: noop }) } });
  const rows = [access("ada"), access("bob", { is_active: false }, { can_use_chat: false }), access("cleo", {}, { can_use_chat: false })];
  const view = await mount(AdminEffectiveAccessPanel, { rows, loading: false, error: null, onRefresh: noop });
  const row = (name) => all(view, "tr").find((node) => text(node).startsWith(name));
  assert.match(text(row("bob")), /The account is inactive\./);
  assert.match(text(row("cleo")), /No assigned role allows chat\./);
  assert.match(text(row("ada")), /Harbor · member/);
  await act(async () => view.root.findAll((node) => node.type === "input")[0].props.onChange({ target: { value: "CLEO" } }));
  assert.equal(all(view, "tr").length, 2);
  assert.match(text(view.root), /Access check \(1\/3\)/);
  act(() => view.unmount());
});

test("a failed access check says unknown, never blocked, and offers another try", async () => {
  const { AdminEffectiveAccessPanel } = loadStubbed(`${USERS}AdminEffectiveAccessPanel.tsx`, [], {}, { "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: noop }) } });
  let retries = 0;
  const view = await mount(AdminEffectiveAccessPanel, { rows: [access("ada", {}, { can_use_chat: false })], loading: false, error: "Timeout", onRefresh: () => { retries += 1; } });
  assert.match(text(view.root), /Access unknown/);
  assert.doesNotMatch(text(view.root), /blocked/);
  act(() => button(view, "Try again").props.onClick());
  assert.equal(retries, 1);
  act(() => view.unmount());
});

test("devices sort by activity, filter by person and state, and survive a failed reload after a confirmed revoke", async () => {
  let listed = [device("old", { last_seen_at: "2026-01-01T00:00:00Z" }), device("never"), device("live", { connected: true, owner_name: "bob" }),
    device("recent", { last_seen_at: "2026-06-01T00:00:00Z" })];
  let refuse = true;
  const api = { loadAdminDevices: async () => { if (!listed) throw new Error("offline"); return { items: listed }; },
    adminRevokeDevice: async () => { if (refuse) throw new Error("no"); listed = null; },
    loadLoginValidity: async () => ({ validity: "90d" }), saveLoginValidity: async () => ({ validity: "90d" }) };
  const { AdminDevicesList } = loadStubbed("features/devices/AdminDevicesList.tsx", [], {}, { "/devicesApi": api });
  const view = await mount(AdminDevicesList);
  const keys = () => all(view, "tr").map((node) => node.props["data-row-key"]).filter(Boolean);
  const control = (label) => view.root.findAll((node) => typeof node.type === "string" && node.props["aria-label"] === label)[0];
  assert.deepEqual(keys(), ["live", "recent", "old", "never"]);
  await act(async () => control("Search devices or people").props.onChange({ target: { value: "BOB" } }));
  assert.deepEqual(keys(), ["live"]);
  await act(async () => control("Filter device state").props.onChange({ target: { value: "revoked" } }));
  assert.match(text(view.root), /No devices match these filters\./);
  await act(async () => control("Filter device state").props.onChange({ target: { value: "all" } }));
  await act(async () => all(view, "tr").find((node) => node.props["data-row-key"] === "live").props.onClick());
  await act(async () => button(view, "Revoke…").props.onClick());
  await act(async () => all(view, "textarea")[0].props.onChange({ target: { value: "Lost" } }));
  await act(async () => button(view, "Revoke live").props.onClick());
  assert.match(text(all(view, "table")[0]), /Online/, "a refused revoke changes nothing");
  refuse = false;
  await act(async () => button(view, "Revoke live").props.onClick());
  await tick();
  assert.deepEqual(keys(), ["live"], "the filtered list stays");
  assert.match(text(all(view, "table")[0]), /Revoked/);
  assert.equal(byTestId(view, "admin-devices-error").length > 0, true);
  act(() => view.unmount());
});

test("an unreadable server keeps the client version, and attention comes before the parts", async () => {
  const health = { status: "degraded", version: "2.4.0", summary: { degraded_components: ["worker"] } };
  const page = (server) => loadStubbed("admin/components/platform/PlatformVersionPage.tsx", [], {}, {
    "/platformApi": { loadPlatformHealth: server, loadClientVersion: async () => ({ version: "0.9.3" }) },
    "/adminNavigation": { useAdminNavigation: () => ({ openAdminTab: noop }) },
  }).PlatformVersionPage;
  const failed = await mount(page(async () => { throw new Error("503"); }));
  assert.match(text(failed.root), /could not be read/);
  assert.match(text(failed.root), /octryx-claude client0\.9\.3Available/);
  assert.match(text(failed.root), /Octryx server—Not available/);
  act(() => failed.unmount());
  const ok = await mount(page(async () => health));
  const shown = text(ok.root);
  assert.ok(shown.indexOf("needs attention.") < shown.indexOf("Octryx server"));
  act(() => ok.unmount());
});
