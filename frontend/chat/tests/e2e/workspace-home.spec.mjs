import { expect, test } from "@playwright/test";
import { ensureSignedIn } from "./helpers.mjs";

for (const width of [1440, 390]) {
  test(`Workspace home at ${width}px keeps links scoped and restores focus`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await ensureSignedIn(page);
    await page.goto("/chat?area=work");
    const trigger = page.getByRole("button", { name: "Workspace home", exact: true });
    await trigger.click();
    const home = page.getByTestId("workspace-home");
    await expect(home).toBeVisible();
    await expect(home.getByText("Recent conversations", { exact: true })).toBeVisible();
    await expect(home.getByText("Recent work", { exact: true })).toBeVisible();
    await page.context().grantPermissions(["clipboard-read", "clipboard-write"]);
    await home.getByRole("button", { name: "Copy workspace link" }).click();
    await expect(home.getByText("Link copied", { exact: false })).toBeVisible();
    const href = await page.evaluate(() => navigator.clipboard.readText());
    const id = new URL(href, page.url()).searchParams.get("workspace_id");
    expect(id).toBeTruthy();
    for (const link of await home.getByRole("link").all()) {
      expect(new URL(await link.getAttribute("href"), page.url()).searchParams.get("workspace_id")).toBe(id);
    }
    await page.keyboard.press("Escape");
    await expect(trigger).toBeFocused();
    await page.goto(href);
    await expect(home).toBeVisible();
    const refusal = await page.goto(href.replace(id, "unknown-workspace"));
    expect(refusal.status()).toBe(404);
    expect((await refusal.json()).detail.code).toBe("project_not_found");
    await expect(home.getByRole("link")).toHaveCount(0);
  });
}

test("an administrator can edit a workspace draft and explicitly discard it", async ({ page }) => {
  await ensureSignedIn(page);
  await page.goto("/chat?area=admin&tab=projects");
  await page.getByTestId("workspace-create").click();
  const drawer = page.getByTestId("workspace-create-panel");
  await drawer.getByRole("textbox", { name: /Name/ }).fill("Operations");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("alertdialog")).toBeVisible();
  await page.getByRole("button", { name: "Discard draft" }).click();
  await expect(drawer).toHaveCount(0);
  await page.getByTestId("workspace-create").click();
  await expect(drawer.getByRole("textbox", { name: /Name/ })).toHaveValue("");
});
