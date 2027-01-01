import { test, expect } from "@playwright/test";
import { ensureSignedIn, collectRuntimeErrors } from "./helpers.mjs";

test("engineering knowledge keeps its old links and opens inside Coding", async ({ page }) => {
  await ensureSignedIn(page);
  const errors = collectRuntimeErrors(page);
  await page.goto("/chat?area=knowledge&tab=knowledge");
  await expect(page).toHaveURL(/coding_view=knowledge/);
  await expect(page.locator(".knowledge-entry__summary")).toBeVisible();
  expect(new URL(page.url()).searchParams.has("tab")).toBe(false);
  await expect(page.locator('[data-entry="coding:knowledge"]')).toHaveAttribute("aria-current", "page");
  await page.reload();
  await expect(page.locator(".knowledge-entry__summary")).toBeVisible();
  expect(new URL(page.url()).searchParams.has("tab")).toBe(false);
  await page.locator('[data-entry="coding:map"]').click();
  await expect(page.locator(".code-map")).toBeVisible();
  await page.locator('[data-entry="coding:knowledge"]').click();
  await expect(page.locator(".knowledge-entry__summary")).toBeVisible();
  expect(new URL(page.url()).searchParams.has("tab")).toBe(false);
  await page.goBack();
  await expect(page.locator(".code-map")).toBeVisible();
  expect(errors).toEqual([]);
});
