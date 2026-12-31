import { assert, test, load, act, text, tick, noop, USERS, all, button, mount, user, role } from "./phase20platformSupport.mjs";

function delayed() {
  let finish;
  const promise = new Promise((resolve) => { finish = resolve; });
  return { promise, finish };
}

test("a key created after the editor closes cannot reach the next account or clear its draft", async () => {
  const { useAdminUserApiKeys } = load(USERS + "useAdminUserApiKeys.ts");
  const first = delayed();
  const request = async (url, init) => init?.method === "POST" ? first.promise : [{ id: url.includes("/u1/") ? "old" : "current" }];
  let keys;
  const view = await mount(() => { keys = useAdminUserApiKeys(request); return null; });
  await act(async () => keys.loadUserApiKeys(user()));
  act(() => { void keys.createApiKey({ preventDefault: noop }); });
  act(() => keys.closeApiKeyDialog());
  await act(async () => keys.loadUserApiKeys(user({ id: "u2" })));
  act(() => keys.setApiKeyName("next"));
  await act(async () => { first.finish({ id: "created", api_key: "obsolete" }); await tick(); });
  assert.equal(keys.apiKeyCreatedSecret, null);
  assert.equal(keys.apiKeyName, "next");
  assert.equal(keys.apiKeys.length, 1);
  assert.equal(keys.apiKeys[0].id, "current");
  act(() => view.unmount());
});

test("an earlier identity lookup and profile response cannot replace a different open account", async () => {
  const { useAdminUsersTabModel } = load(USERS + "useAdminUsersTabModel.ts");
  const identity = delayed();
  const profile = delayed();
  const users = [user(), user({ id: "u2" })];
  const readJson = async (url) => url.endsWith("/oidc-identities") ? url.includes("/u1/") ? identity.promise : [{ id: "new" }] : [];
  let model;
  const view = await mount(() => {
    model = useAdminUsersTabModel({ users, readJson, onUpdateUser: () => profile.promise, section: "users", ask: noop });
    return null;
  });
  await act(async () => model.openEditUser(users[0]));
  act(() => { void model.handleSaveProfile("u1", {}); });
  await act(async () => model.openEditUser(users[1]));
  await act(async () => { identity.finish([{ id: "old" }]); profile.finish(users[0]); await tick(); });
  assert.equal(model.oidcIdentities[0].id, "new");
  assert.equal(model.editingUser.id, "u2");
  act(() => view.unmount());
});

test("role search finds permissions and can recover from a miss", async () => {
  const { AdminIdentityRoleCatalog } = load(USERS + "AdminIdentityRoleCatalog.tsx");
  const view = await mount(AdminIdentityRoleCatalog, { roles: [role({ name: "first", permissions: [{ resource: "audit", action: "read" }] }),
    role({ id: "r2", name: "second" })], onEditRole: noop });
  const search = (value) => act(() => all(view, "input")[0].props.onChange({ target: { value } }));
  search(" AUDIT ");
  assert.match(text(view.root), /first/);
  assert.doesNotMatch(text(view.root), /second/);
  search("absent");
  act(() => button(view, "Clear filters").props.onClick());
  assert.match(text(view.root), /second/);
  act(() => view.unmount());
});

test("switching workspaces cannot relabel an earlier download, and the newest backup file wins", async () => {
  const { AdminBackupRestoreTab } = load("admin/components/AdminBackupRestoreTab.tsx");
  const readJson = async (url) => url.endsWith("/exports") ? { status: "completed", id: "job" } : { items: [] };
  const view = await mount(AdminBackupRestoreTab, { projects: [{ id: "p1", name: "First" }, { id: "p2", name: "Second" }], readJson });
  const choose = (value) => act(() => all(view, "select")[0].props.onChange({ target: { value } }));
  choose("p1");
  await act(async () => button(view, "Create backup").props.onClick());
  assert.match(text(view.root), /Download JSON/);
  choose("p2");
  assert.doesNotMatch(text(view.root), /Download JSON/);
  const first = delayed();
  const backup = (name) => JSON.stringify({ export_type: "admin_config_backup", project: { name } });
  const file = (name, read) => all(view, "input").find((node) => node.props.type === "file").props.onChange({ target: { files: [{ name, text: read }] } });
  act(() => file("old.json", () => first.promise));
  await act(async () => file("new.json", async () => backup("New")));
  await act(async () => { first.finish(backup("Old")); await tick(); });
  assert.match(text(view.root), /new.json/);
  assert.doesNotMatch(text(view.root), /old.json/);
  act(() => view.unmount());
});

test("restore needs an explicit confirmation with the exact target and restore scope", async () => {
  const { AdminBackupRestoreTab } = load("admin/components/AdminBackupRestoreTab.tsx");
  const imports = [];
  const readJson = async (url, options) => {
    if (url.endsWith("/imports")) imports.push(JSON.parse(options.body));
    return { items: [] };
  };
  const view = await mount(AdminBackupRestoreTab, { projects: [{ id: "p1", name: "Target" }], readJson });
  const file = { name: "settings.json", text: async () => JSON.stringify({ export_type: "admin_config_backup", project: { name: "Source" } }) };
  await act(async () => all(view, "input").find((item) => item.props.type === "file").props.onChange({ target: { files: [file] } }));
  act(() => all(view, "select")[1].props.onChange({ target: { value: "p1" } }));
  act(() => button(view, "Restore backup").props.onClick());
  assert.equal(imports.length, 0);
  assert.match(text(view.root), /Restore into Target\?/);
  assert.match(text(view.root), /configuration and description will be replaced/);
  act(() => button(view, "Cancel").props.onClick());
  assert.equal(imports.length, 0);
  act(() => button(view, "Restore backup").props.onClick());
  await act(async () => button(view, "Confirm restore").props.onClick());
  assert.equal(imports.length, 1);
  assert.deepEqual(imports[0].restore_sections, ["project_config"]);
  assert.equal(imports[0].target_project_id, "p1");
  assert.equal(imports[0].overwrite_skills, false);
  act(() => view.unmount());
});

test("missing security settings are unknown and never described as switched off", () => {
  const { readPlatformVersion } = load("admin/components/platform/platformVersionModel.ts");
  const info = readPlatformVersion({ configuration: { security_defaults: { status: "unknown" } } });
  assert.equal(info.security.debug, null);
  assert.equal(info.security.secureCookies, null);
});
