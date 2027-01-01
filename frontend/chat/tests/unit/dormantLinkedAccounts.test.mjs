// A linked account whose connector is gone: a neutral row that can only be unlinked, by its opaque id.
import assert from "node:assert/strict";
import { test } from "node:test";
import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

const ANSWER = {
  user: { id: "u1", username: "dev", display_name: "Dev" }, workspaces: [{ id: "w1", name: "Demo" }],
  accounts: [], dormant_accounts: [{ id: "row-1", identifier: "alice" }, { id: "" }, null],
  platforms: [{ platform: "github", label: "GitHub", identifier_kind: "username", description: "Login" }],
};

test("a dormant account shows a neutral name in both languages and only unlinks", async () => {
  const removed = [];
  const store = load("i18n/index.ts");
  const { LinkedAccountsPanel } = load("features/profile/LinkedAccountsPanel.tsx", {
    index: store,
    linkedAccountsApi: {
      loadLinkedAccounts: async () => ANSWER, saveLinkedAccount: noop, verifyLinkedAccount: noop,
      removeLinkedAccount: async (...call) => { removed.push(call); },
    },
    installedConnectors: { useInstalledConnectors: () => ({
      status: "ready", retry: noop, native: [{ key: "github", label: "GitHub", knowledge: false, tools: 1 }] }) },
  });
  const view = await render(LinkedAccountsPanel, { userId: "me", ownAccounts: true });
  const rows = () => view.root.findAllByProps({ "data-testid": "linked-account-row-1" });
  const labels = () => rows()[0].findAllByType("button").map(text);
  const press = (label) => act(async () => {
    rows()[0].findAllByType("button").find((node) => text(node) === label).props.onClick();
  });
  assert.equal(view.root.findAllByProps({ className: "linked-accounts__row" }).length, 2);
  assert.match(text(rows()[0]), /Unavailable account.*alice/);
  assert.deepEqual(labels(), ["Unlink"]);
  await act(async () => { store.setLocale("de"); });
  assert.match(text(rows()[0]), /Nicht verfügbares Konto/);
  await act(async () => { store.setLocale("en"); });
  await press("Unlink");
  await press("Confirm unlink");
  assert.deepEqual(removed, [["me", "row-1"]]);
  assert.equal(rows().length, 0);
  assert.equal(text(view.root.findByProps({ className: "linked-accounts__notice" })), "Unavailable account unlinked.");
  act(() => view.unmount());
});
