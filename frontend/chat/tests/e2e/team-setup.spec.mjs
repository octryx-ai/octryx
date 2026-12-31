import { expect, test } from "@playwright/test";

import { collectRuntimeErrors } from "./helpers.mjs";

test("the first chat guide preserves the workspace across workspace settings on a phone", async ({ page }) => {
  const errors = collectRuntimeErrors(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/chat?area=help&tab=setup");
  const guide = page.getByTestId("setup-guide");
  await expect(guide.locator(":scope > .setup-guide__body > ol > li")).toHaveCount(3);
  const extra = guide.locator("details.setup-guide__optional");
  if ((await extra.getAttribute("open")) === null) await extra.locator("summary").click();
  await expect(extra.locator("li")).toHaveCount(4);
  const models = guide.locator('[data-step="models"] a');
  const id = new URL(await models.getAttribute("href"), page.url()).searchParams.get("workspace_id");
  expect(id).toBeTruthy();
  await guide.locator('[data-step="workspace"] a').click();
  await page.getByTestId("back-to-setup").click();
  await expect(guide).toBeVisible();
  expect(new URL(page.url()).searchParams.get("workspace_id")).toBe(id);
  await expect(guide.locator('[data-step="workspace"]')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect(errors).toEqual([]);
});
