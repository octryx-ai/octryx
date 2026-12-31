import { expect, test } from "@playwright/test";
import { ensureSignedIn } from "./helpers.mjs";

test("return to Chat keeps the conversation after reload", async ({ page }) => {
  await ensureSignedIn(page);
  const created = await page.request.post("/api/v1/sessions", { data: {} });
  expect(created.ok()).toBeTruthy();
  const { id } = await created.json();
  await page.goto("/chat?session_id=" + id);
  const rail = page.locator(".area-rail");
  const selected = page.locator(".thread-card[aria-current]");
  await expect(selected).toBeVisible();
  await rail.getByRole("button", { name: "Knowledge", exact: true }).click();
  await expect(page).toHaveURL(/area=knowledge/);
  await rail.getByRole("button", { name: "Chat", exact: true }).click();
  await expect(page).toHaveURL(new RegExp("session_id=" + id));
  await page.reload();
  await expect(selected).toBeVisible();
  expect(new URL(page.url()).searchParams.get("session_id")).toBe(id);
});

test("Back and Forward restore a page inside Work", async ({ page }) => {
  await page.setViewportSize({width: 390, height: 844});
  await ensureSignedIn(page);
  const menu = page.locator(".compact-area-menu");
  for (const name of ["Work items", "Plans"]) {
    await menu.locator("summary").first().click();
    await menu.getByRole("button", {name, exact:true}).click();
    await expect(page.getByRole("heading", {level:1, name, exact:true})).toBeVisible();
  }
  await page.goBack();
  await expect(page).toHaveURL(/work_view=board/);
  await expect(page.getByRole("heading", {level:1, name:"Work items"})).toBeVisible();
  await page.goForward();
  await expect(page).toHaveURL(/work_view=plans/);
  await expect(page.getByRole("heading", {level:1, name:"Plans"})).toBeVisible();
});

test("Chat respects a workspace selected while exploring Knowledge", async ({ page }) => {
  await ensureSignedIn(page);
  const ids = [];
  const name = "Workspace switch " + Date.now();
  for (const suffix of ["A", "B"]) {
    const result = await page.request.post("/api/v1/projects", {data:{name:name + suffix}});
    expect(result.ok()).toBeTruthy();
    ids.push((await result.json()).id);
  }
  const session = await page.request.post("/api/v1/sessions", {data:{project_id:ids[0]}});
  expect(session.ok()).toBeTruthy();
  const { id } = await session.json();
  await page.goto("/chat?session_id=" + id + "&workspace_id=" + ids[0]);
  const rail = page.locator(".area-rail");
  await expect(page.locator(".thread-card[aria-current]")).toBeVisible();
  await rail.getByRole("button", {name:"Knowledge",exact:true}).click();
  const picker = rail.getByTestId("global-workspace-switch");
  const trigger = picker.locator("[aria-haspopup=menu]");
  await trigger.click();
  await picker.getByRole("menuitemradio").filter({hasText:name+"B"}).click();
  await expect(trigger).toContainText(name+"B");
  await rail.getByRole("button", {name:"Chat",exact:true}).click();
  await expect(page.getByRole("textbox", {name:/Message Octryx/i})).toBeVisible();
  await expect(trigger).toContainText(name+"B");
  await expect(page).not.toHaveURL(new RegExp(id));
  await page.reload();
  await expect(trigger).toContainText(name+"B");
});
