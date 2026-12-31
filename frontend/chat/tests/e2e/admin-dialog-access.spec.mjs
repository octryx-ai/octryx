import { expect, test } from "@playwright/test";
import { ensureSignedIn } from "./helpers.mjs";

for (const locale of ["en", "de"]) {
  const de = locale === "de";
  test(`channel setup is labelled and returns focus in ${locale}`, async ({ page }) => {
    await page.setViewportSize({ width: de ? 390 : 1440, height: 900 });
    await page.addInitScript(value => localStorage.setItem("octryx.locale", value), locale);
    await ensureSignedIn(page);
    await page.goto("/chat?area=admin&tab=channels");
    const add = page.getByTestId("channel-add");
    await add.focus();
    await add.press("Enter");
    const picker = page.getByTestId("channel-catalog-panel");
    const template = picker.getByRole("button", { name: /Telegram Bot/ });
    await template.press("Enter");
    const panel = page.getByTestId("channel-config-panel");
    await expect(panel).toBeFocused();
    await expect(panel.getByLabel(de ? "Kanalname" : "Channel name")).toHaveValue("Telegram Bot");
    await expect(panel.getByLabel(de ? "Arbeitsbereich" : "Workspace", { exact: true })).toBeVisible();
    await expect(panel.getByText(de ? "Nur auf Nachrichten antworten, die den Bot erwähnen."
      : "Only respond to messages that mention the bot")).toBeVisible();
    const toggle = panel.getByRole("switch", { name: de ? "Kanal aktivieren" : "Enable channel" });
    await toggle.press("Space");
    await expect(toggle).toBeChecked();
    await toggle.press("Enter");
    await expect(toggle).not.toBeChecked();
    const senders = panel.getByPlaceholder(de ? "Werte, durch Kommas getrennt" : "comma-separated values").first();
    await senders.pressSequentially("123,456");
    await expect(senders).toHaveValue("123,456");
    await panel.getByRole("button", { name: de ? "JSON anzeigen" : "Show raw JSON" }).click();
    await expect(panel.getByLabel(de ? "Konfiguration als JSON" : "Configuration JSON")).toBeVisible();
    const config = JSON.parse(await panel.locator("textarea").inputValue());
    expect(Object.values(config)).toContainEqual(["123", "456"]);
    await page.keyboard.press("Escape");
    await expect(add).toBeFocused();
  });

  test(`prompt detail keeps keyboard focus in ${locale}`, async ({ page }) => {
    await page.addInitScript(value => localStorage.setItem("octryx.locale", value), locale);
    await ensureSignedIn(page);
    await page.goto("/chat?area=admin&tab=promptCatalog");
    const group = page.locator(".pc-group").first();
    await group.locator("summary").press("Enter");
    const open = group.locator(".pc-open:visible").first();
    await open.focus();
    await open.press("Enter");
    const drawer = page.locator(".ws-drawer");
    await expect(drawer).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(drawer.getByRole("button", { name: de ? "Schliessen" : "Close", exact: true }).first()).toBeFocused();
    await page.keyboard.press("Shift+Tab");
    await expect(drawer.locator(":focus")).toHaveCount(1);
    await page.keyboard.press("Escape");
    await expect(open).toBeFocused();
    await open.press("Enter");
    await expect(drawer).toBeVisible();
    const bounds = await drawer.boundingBox();
    await page.mouse.move(bounds.x + 60, bounds.y + 32);
    await page.mouse.down();
    await page.mouse.move(bounds.x - 10, bounds.y + 32);
    await page.mouse.up();
    await expect(drawer).toBeVisible();
    await page.mouse.click(bounds.x - 10, bounds.y + 32);
    await expect(open).toBeFocused();
  });
}
