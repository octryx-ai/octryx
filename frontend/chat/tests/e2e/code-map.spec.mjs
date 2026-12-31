import { expect, test } from "@playwright/test";
import { collectRuntimeErrors, ensureSignedIn } from "./helpers.mjs";

for (const width of [390, 1440]) {
  test(`the Code map opens the current workspace at ${width}px and fetches only its catalog`, async ({page}) => {
    await page.setViewportSize({width, height:844});
    await ensureSignedIn(page);
    const created = await page.request.post("/api/v1/projects", {data:{name:"Code map " + width + " " + Date.now()}});
    expect(created.ok()).toBeTruthy();
    const {id} = await created.json();
    const errors = collectRuntimeErrors(page);
    const catalogs = [];
    page.on("request", request => {
      const path = new URL(request.url()).pathname;
      if (path.endsWith("/code-graph/repositories")) catalogs.push(path);
    });
    await page.goto("/chat?area=coding&coding_view=map&workspace_id=" + id);
    await expect(page.locator(".code-map")).toBeVisible();
    await expect(page.locator(".code-map")).toContainText("No repositories are visible");
    expect(catalogs.length).toBeGreaterThan(0);
    expect([...new Set(catalogs)]).toEqual(["/api/v1/workspaces/" + id + "/repositories/code-graph/repositories"]);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
    expect(errors).toEqual([]);
    if (process.env.OCTRYX_UI_CAPTURE) await page.screenshot({path: process.env.OCTRYX_UI_CAPTURE + "/code-map-" + width + ".png"});
  });
}
