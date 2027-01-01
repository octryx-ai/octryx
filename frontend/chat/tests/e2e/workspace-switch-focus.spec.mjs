import { expect, test } from "@playwright/test";

import { ensureSignedIn } from "./helpers.mjs";

test.describe("desktop", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("the Workspace menu works from the keyboard and returns focus to its button", async ({ page }) => {
    await ensureSignedIn(page);
    await page.goto("/chat?area=work", { waitUntil: "domcontentloaded" });
    const root = page.getByTestId("global-workspace-switch").filter({ visible: true });
    const button = root.locator("[aria-haspopup=menu]");
    const items = root.getByRole("menuitemradio");

    await button.focus();
    await page.keyboard.press("Enter");
    await page.keyboard.press("Home");
    await expect(items.first()).toBeFocused();
    await page.keyboard.press("ArrowUp");
    await expect(items.last()).toBeFocused();
    await page.keyboard.press("ArrowDown");
    await expect(items.first()).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(items).toHaveCount(0);
    await expect(button).toBeFocused();

    await page.keyboard.press("Enter");
    await page.keyboard.press("Home");
    await page.keyboard.press("Enter");
    await expect(items).toHaveCount(0);
    await expect(button).toBeFocused();
  });
});

test.describe("phone", () => {
  test.use({ viewport: { width: 390, height: 844 }, serviceWorkers: "block" });

  // The phone app signs in with a paired device's credential, so its few start requests are answered here.
  test("the Workspace sheet keeps Tab inside and returns focus to the chip", async ({ page }) => {
    await page.route("**/api/v1/**", (route) => route.fulfill({ status: 404, json: { detail: "Not Found" } }));
    await page.route("**/api/v1/mobile/session", (route) => route.fulfill({ json: {
      user: { id: "u-1", name: "Alex" }, access_expires_in: 300,
      device: { id: "d-1", name: "Phone", login_expires_at: "2099-01-01T00:00:00Z", this_device: true },
    } }));
    await page.route("**/chat/api/bootstrap", (route) => route.fulfill({ json: {
      activeThreadGroups: [], projects: [{ id: "ws-a", name: "Alpha", isDefault: true }, { id: "ws-b", name: "Beta" }],
    } }));
    await page.goto("/m/", { waitUntil: "domcontentloaded" });
    const chip = page.getByTestId("m-workspace-chip");
    const sheet = page.getByRole("dialog", { name: "Workspace" });

    await chip.focus();
    await page.keyboard.press("Enter");
    await expect(sheet).toBeFocused();
    for (const key of ["Shift+Tab", "Tab", "Tab", "Tab", "Tab", "Tab", "Tab"]) {
      await page.keyboard.press(key);
      await expect(sheet.locator(":focus")).toHaveCount(1);
    }
    await page.keyboard.press("Escape");
    await expect(sheet).toHaveCount(0);
    await expect(chip).toBeFocused();

    await page.keyboard.press("Enter");
    await sheet.getByRole("option", { name: "Beta" }).press("Enter");
    await expect(sheet).toHaveCount(0);
    await expect(chip).toBeFocused();
    await expect(chip).toContainText("Beta");
  });
});
