import { expect, test } from "@playwright/test";
import { ensureSignedIn } from "./helpers.mjs";

test("find a repository across languages, keep scope, and return to the previous area", async ({ page }) => {
  await ensureSignedIn(page);
  await page.goto("/chat?area=knowledge&tab=knowledgeLibrary");
  const rail = page.locator(".area-rail");
  await rail.getByRole("button", { name: "Account", exact: true }).click();
  await rail.locator("select.language-select__control").selectOption("de");
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  const toggle = page.getByTestId("area-switcher");
  await toggle.click();
  const dialog = page.getByRole("dialog", { name: "Alle Bereiche" });
  await expect(dialog.locator("[data-area-item]")).toHaveCount(10);
  const scope = new URL(page.url()).searchParams.get("workspace_id");
  const search = dialog.getByRole("searchbox", { name: "Bereiche und Seiten suchen" });
  // The area already opens the knowledge search, so only its other pages are listed beside it.
  await search.fill("wissen");
  await expect(dialog.getByTestId("area-switcher-knowledge")).toBeVisible();
  await expect(dialog.locator('[data-page-id="knowledge.explore"]')).toBeVisible();
  await expect(dialog.locator('[data-page-id="knowledge.search"]')).toHaveCount(0);
  await search.fill("repositories");
  await expect(dialog.locator('[data-page-id="coding.repositories"]')).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/coding_view=repositories/);
  await expect(toggle).toBeFocused();
  if (scope) expect(new URL(page.url()).searchParams.get("workspace_id")).toBe(scope);
  await page.goBack();
  await expect(rail.locator('[aria-current="page"]')).toHaveAccessibleName("Wissen");
});

test("compact page search switches language without dismissing the active Workspace", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await ensureSignedIn(page);
  await page.goto("/chat?area=work");
  const menu = page.locator(".compact-area-menu");
  await menu.locator("summary").first().click();
  await menu.locator("select.language-select__control").selectOption("de");
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await menu.getByRole("searchbox").fill("Quellcode");
  const result = menu.locator('[data-page-id="coding.repositories"]');
  await expect(result).toHaveCSS("border-top-width", "0px");
  await expect(result).toHaveClass(/\bcompact-area-menu__item\b/);
  await result.click();
  await expect(page).toHaveURL(/coding_view=repositories/);
  await expect(menu.locator("summary").first()).toBeVisible();
  await expect(menu.locator("summary").first()).toBeFocused();
});
