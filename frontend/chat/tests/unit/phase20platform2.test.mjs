import * as i18n from "../../src/i18n/index.ts";
import { assert, test, createElement, loadStubbed, load, act, text, noop, USERS, all, button, alerts, dialog, mount, rerender } from "./phase20platformSupport.mjs";

// --- Changes, plugins and branding ------------------------------------------------------------------------------------

test("a change log that could not be read is not called empty and can be read again", async () => {
  let fail = true;
  const api = { listFunctions: async () => [], loadAudit: async () => { if (fail) throw new Error("Offline"); return { events: [], next_before: null }; } };
  const { WorkRolesAuditPage } = loadStubbed("admin/components/workRoles/WorkRolesAuditPage.tsx", [], {}, { "./workRolesApi": api });
  const view = await mount(WorkRolesAuditPage);
  assert.doesNotMatch(text(view.root), /No change yet/);
  fail = false;
  await act(async () => button(view, "Try again").props.onClick());
  assert.match(text(view.root), /No change yet/);
  act(() => view.unmount());
});

test("plugins that could not be read can be read again", async () => {
  let calls = 0;
  const api = { listAvailable: async () => { calls += 1; throw new Error("Down"); }, loadImageReport: async () => null, switchPlugin: noop };
  const { PluginsPage } = loadStubbed("admin/components/plugins/PluginsPage.tsx", ["./AvailablePluginList", "./PluginDetailPanel", "./PluginImageReport",
    "./PluginSettingsForm"], {}, { "/pluginsApi": api, "/i18n/index": i18n });
  const view = await mount(PluginsPage, { mode: "platform", workspaces: [], isPlatformAdmin: false });
  try {
    await act(async () => i18n.setLocale("de"));
    assert.match(text(view.root), /Erneut versuchen/);
    assert.equal(calls, 1, "switching languages must not reload plugins");
  } finally {
    await act(async () => i18n.setLocale("en"));
  }
  await act(async () => button(view, "Try again").props.onClick());
  assert.equal(calls, 2);
  act(() => view.unmount());
});

test("a backup history that could not be read is not called empty and can be read again", async () => {
  let fail = true;
  const readJson = async () => { if (fail) throw new Error("Down"); return { items: [] }; };
  const { AdminBackupRestoreTab } = load("admin/components/AdminBackupRestoreTab.tsx");
  const view = await mount(AdminBackupRestoreTab, { projects: [], readJson });
  assert.match(text(view.root), /The history could not be read\./);
  assert.doesNotMatch(text(view.root), /No backup or restore yet/);
  fail = false;
  await act(async () => button(view, "Try again").props.onClick());
  assert.match(text(view.root), /No backup or restore yet/);
  act(() => view.unmount());
});

test("Password sign-in asks before it is turned off while the SSO providers are unknown", async () => {
  const saved = [];
  const { SignInPasswordCard } = loadStubbed(`${USERS}SignInPasswordCard.tsx`, [], {}, {
    "/adminPanelHelpers": { readJson: async () => ({ auth_oidc_only: false }) },
    "./signInRestriction": { saveSignInRestriction: async (_read, next) => { saved.push(next); return { state: "saved", effective: next }; },
      signInEffectiveLabel: () => ({ text: "Allowed" }) },
    "/SettingsKit": { ToggleRow: ({ onChange }) => createElement("button", { id: "sso-only", onClick: () => onChange(true) }) },
  });
  const view = await mount(SignInPasswordCard, { activeSsoProviders: null });
  await act(async () => all(view, "button").find((node) => node.props.id === "sso-only").props.onClick());
  assert.deepEqual(saved, []);
  assert.match(text(dialog(view)), /could not be confirmed\. Turning this on blocks every password sign-in/);
  await act(async () => button(view, "Turn on anyway").props.onClick());
  assert.deepEqual(saved, [true]);
  act(() => view.unmount());
});

test("a logo that does not load is named at its field while the preview keeps the last good one", async () => {
  const { AdminBrandingTab } = load("admin/components/AdminBrandingTab.tsx");
  const props = (logo) => ({ ctx: { brandingConfig: { app_name: "Example", logo_url: logo, logo_svg: "" }, setBrandingConfig: noop, brandingFormError: null,
    brandingFormSaved: false, brandingFormLoading: false, onSaveBranding: noop } });
  const view = await mount(AdminBrandingTab, props("https://example.test/good.png"));
  await act(async () => all(view, "img")[0].props.onLoad());
  await rerender(view, AdminBrandingTab, props("https://example.test/bad.png"));
  await act(async () => all(view, "img")[0].props.onError());
  assert.equal(all(view, "img")[0].props.src, "https://example.test/good.png");
  assert.match(alerts(view).join(" "), /This logo could not be loaded/);
  await rerender(view, AdminBrandingTab, props("https://example.test/other.png"));
  assert.equal(all(view, "img")[0].props.src, "https://example.test/other.png");
  assert.deepEqual(alerts(view), []);
  act(() => view.unmount());
});

test("device policy reports a failed save while keeping the loaded values and clears it on retry", async () => {
  const policy = { project_id: "workspace", enabled: true, can_edit: true, approval_timeout_s: 300 };
  let refuse = true;
  const api = {
    loadDeviceRunsPolicy: async () => policy,
    saveDeviceRunsPolicy: async (_, patch) => {
      if (refuse) throw new Error("Down");
      return { ...policy, ...patch };
    },
  };
  const { DeviceRunsPolicyCard } = loadStubbed("features/devices/DeviceRunsPolicyCard.tsx", [], {}, { "./devicesApi": api });
  const view = await mount(DeviceRunsPolicyCard, { projectId: policy.project_id });
  const timeout = () => view.root.findAllByType("label").find((label) => text(label).includes("Approval timeout")).findByType("select");
  const change = () => act(async () => timeout().props.onChange({ target: { value: "120" } }));
  await change();
  assert.equal(timeout().props.value, 300);
  assert.deepEqual(alerts(view), ["The change could not be saved."]);
  refuse = false;
  await change();
  assert.equal(timeout().props.value, 120);
  assert.deepEqual(alerts(view), []);
  act(() => view.unmount());
});
