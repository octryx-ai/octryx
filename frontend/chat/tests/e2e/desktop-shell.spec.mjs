import { expect, test } from "@playwright/test";
import { ensureSignedIn } from "./helpers.mjs";

test("desktop navigation stays available beside help and dismisses the account menu", async ({ page }) => {
  await ensureSignedIn(page);
  await page.goto("/chat?area=knowledge", { waitUntil: "domcontentloaded" });
  const bar = page.getByRole("navigation", { name: "Workspace areas" });
  const account = bar.getByRole("button", { name: "Account", exact: true });
  const menu = bar.locator(".profile-dropdown--rail");
  const help = page.getByTestId("page-help");
  for (const width of [981, 1131, 1280]) {
    await page.setViewportSize({ width, height: 720 });
    await expect(bar.locator(".global-workspace__name")).toBeVisible();
    await expect(account).toBeInViewport({ ratio: 1 });
    await bar.getByRole("button", { name: "Open page help" }).click();
    await expect(help).toBeVisible();
    await expect(account).toBeInViewport({ ratio: 1 });
    await account.click();
    await expect(menu).toBeVisible();
    await menu.getByText("Profile", { exact: true }).click({ trial: true });
    await page.keyboard.press("Escape");
    await expect(menu).toBeHidden();
    await expect(account).toBeFocused();
    await expect(help).toBeVisible();
    await bar.locator(".global-workspace__button").click();
    await page.keyboard.press("Escape");
    await expect(help).toBeVisible();
    await expect(bar.locator(".global-workspace__button")).toBeFocused();
    await account.click();
    await bar.locator(".area-rail__brand").click();
    await expect(menu).toBeHidden();
    await help.getByRole("button", { name: "Close help" }).click();
  }
});

test("the workspace settings link opens the selected overview and disappears in global scope", async ({ page }) => {
  await ensureSignedIn(page);
  await page.goto("/chat?area=work", { waitUntil: "domcontentloaded" });
  const bar = page.locator(".area-rail");
  const settings = bar.getByRole("link", { name: "Workspace settings" });
  const picker = bar.locator(".global-workspace__button");
  await expect(picker).toContainText("Private");
  await expect(settings).toHaveCount(0);
  await picker.click();
  await bar.getByRole("menuitemradio", { name: "default", exact: true }).click();
  await expect(settings).toBeVisible();
  const href = await settings.getAttribute("href");
  const id = new URL(href, page.url()).searchParams.get("workspace_id");
  expect(id).toBeTruthy();
  await settings.click();
  await expect(page.getByTestId("workspace-overview")).toBeVisible();
  await page.goBack();
  await picker.click();
  await expect(bar.getByTestId("global-workspace-item-" + id)).toHaveAttribute("aria-checked", "true");
  await bar.getByTestId("global-workspace-item-global").click();
  await expect(settings).toHaveCount(0);
});

test("Spec Studio scrolls inside the shell on short displays", async ({ page }) => {
  await ensureSignedIn(page);
  await page.setViewportSize({ width: 1131, height: 240 });
  await page.goto("/chat?area=work&work_view=spec_studio&run_id=missing", { waitUntil: "domcontentloaded" });
  const studio = page.getByTestId("spec-studio");
  await expect(studio).toBeVisible();
  await expect(studio).toHaveCSS("overflow-y", "auto");
  await expect(studio).toBeInViewport({ ratio: 0.99 });
});

test("compact workspace options fit the phone screen", async ({ page }) => {
  await ensureSignedIn(page);
  await page.goto("/chat?area=knowledge", { waitUntil: "domcontentloaded" });
  const trigger = page.locator(".compact-area-menu .global-workspace__button");
  for (const width of [320, 390, 768]) {
    await page.setViewportSize({ width, height: 740 });
    await expect(trigger).toBeInViewport({ ratio: 1 });
    await trigger.click();
    await expect(page.locator(".compact-area-menu .global-workspace__menu")).toBeInViewport({ ratio: 1 });
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();
  }
});

test("the chat sidebar shows the complete workspace and thread counts", async ({ page }) => {
  await ensureSignedIn(page);
  await page.goto("/chat?area=chat", { waitUntil: "domcontentloaded" });
  const counts = page.locator(".sidebar__section-meta");
  await expect(counts).toBeVisible();
  expect(await counts.evaluate(node => node.scrollWidth <= node.clientWidth && node.scrollHeight <= node.clientHeight)).toBe(true);
});
