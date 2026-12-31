import { expect, test } from "@playwright/test";
import { collectRuntimeErrors, ensureSignedIn } from "./helpers.mjs";

test("platform roles filter locally and the mobile backup preview requires a target", async ({ page }, testInfo) => {
  const errors = collectRuntimeErrors(page);
  const imports = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/imports")) imports.push(request.url());
  });
  await ensureSignedIn(page);
  await page.goto("/chat?area=admin&tab=identityRoles");
  const search = page.getByRole("searchbox", { name: "Search roles", exact: true });
  await expect(search).toBeVisible();
  await expect(page.locator(".admin-users__role-table tbody tr").first()).toBeVisible();
  await search.fill("missing-role-for-filter-test");
  await expect(page.getByText("No matching roles.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Clear filters", exact: true }).click();
  await expect(search).toHaveValue("");
  await page.screenshot({ path: testInfo.outputPath("platform-roles.png") });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.evaluate(() => localStorage.setItem("octryx.locale", "de"));
  await page.goto("/chat?area=admin&tab=backupRestore");
  await expect(page).toHaveTitle(/.+/);
  const card = page.getByRole("region", { name: "Sicherung wiederherstellen" });
  await card.locator('input[type="file"]').setInputFiles({
    name: "settings.json", mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify({ export_type: "admin_config_backup", project: { name: "Example" } })),
  });
  await expect(card.locator(".backup-restore__preview")).toContainText("settings.json");
  await expect(card.getByRole("button", { name: "Sicherung wiederherstellen", exact: true })).toBeDisabled();
  await card.locator(".backup-restore__preview").scrollIntoViewIfNeeded();
  await expect(card.locator(".backup-restore__preview")).toBeInViewport();
  await page.screenshot({ path: testInfo.outputPath("backup-mobile.png") });
  await expect(page.locator("vite-error-overlay")).toHaveCount(0);
  expect(imports).toEqual([]);
  expect(errors).toEqual([]);
});

test("account actions and all identity views are reachable on a phone", async ({page}, info) => {
  await page.setViewportSize({width: 360, height: 810});
  await ensureSignedIn(page);
  await page.goto("/chat?area=admin&tab=users");
  const picker = page.getByTestId("admin-entry-views-select");
  await expect(picker).toBeVisible();
  await expect(page.getByTestId("admin-entry-views")).toHaveCount(0);
  const table = page.locator(".admin-users__accounts-table");
  await expect(table.locator("tbody tr").first()).toBeVisible();
  expect(await table.evaluate((el) => el.scrollWidth <= el.parentElement.clientWidth + 1)).toBe(true);
  await expect(table.locator("tbody tr").first().locator("td").last()).toBeInViewport();
  expect(await table.locator("tbody tr").evaluateAll(rows => rows.every(row => {
    const [name, roles] = row.cells;
    return name.scrollHeight <= name.clientHeight + 1 && name.getBoundingClientRect().bottom <= roles.getBoundingClientRect().top;
  }))).toBe(true);
  await page.screenshot({path: info.outputPath("accounts-phone.png")});
  await picker.selectOption("roles");
  await expect(page.getByRole("searchbox", {name: "Search roles", exact: true})).toBeVisible();
});
