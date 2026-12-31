import { expect, test } from "@playwright/test";
import { collectRuntimeErrors, ensureSignedIn } from "./helpers.mjs";

const pages = [
  ["knowledge", "knowledgeLibrary"], ["knowledge", "knowledgeRelationships"],
  ["work", "runs"], ["workflows", "workflowList"], ["operations", "observabilityOverview"],
  ["admin", "users"],
];

// A 1280 × 800 window at 200% browser zoom has a layout viewport of 640 × 400 CSS pixels.
for (const [width, height, theme] of [[640, 400, "light"], [320, 640, "dark"]]) {
  test(`a long workspace name leaves navigation usable at ${width} CSS pixels`, async ({ page }) => {
    const errors = collectRuntimeErrors(page);
    await page.setViewportSize({ width, height });
    await page.addInitScript((value) => localStorage.setItem("octryx-chat-theme", value), theme);
    await ensureSignedIn(page);
    const name = "Workspace" + "WithoutBreaks".repeat(5) + Date.now();
    const created = await page.request.post("/api/v1/projects", { data: { name } });
    expect(created.ok()).toBeTruthy();
    const { id } = await created.json();
    try {
      for (const [area, tab] of pages) {
        const params = new URLSearchParams({ area, workspace_id: id, [area === "work" ? "work_view" : "tab"]: tab });
        await page.goto("/chat?" + params);
        await expect(page.locator("h1:visible").first()).toBeVisible();
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        const trigger = page.locator(".global-workspace__button:visible").first();
        await expect(trigger).toHaveAccessibleName(new RegExp(name));
        await expect(trigger).toBeInViewport({ ratio: 0.95 });
        await trigger.focus();
        await page.keyboard.press("Enter");
        await expect(page.getByRole("menu", { name: "Choose a workspace" })).toBeVisible();
        await page.keyboard.press("Escape");
        await expect(trigger).toBeFocused();
        expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), area).toBeLessThanOrEqual(1);
      }
      expect(errors).toEqual([]);
    } finally {
      await page.request.delete("/api/v1/projects/" + id);
    }
  });
}

test("phone tools have readable names and the workflow starts inside the canvas", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await ensureSignedIn(page);
  await page.goto("/chat?area=workflows&tab=toolCatalog");
  const name = page.locator(".tool-catalog__name").first();
  await expect(name).toBeVisible();
  expect(await name.evaluate((el) => el.clientWidth)).toBeGreaterThan(180);
  const overlaps = await page.locator(".tool-catalog__table tbody tr").evaluateAll((rows) =>
    rows.filter(row => {
      const [description, availability] = row.querySelectorAll("td");
      return description.scrollHeight > description.clientHeight + 1 ||
        description.getBoundingClientRect().bottom > availability.getBoundingClientRect().top + 1;
    }).length);
  expect(overlaps).toBe(0);
  await page.goto("/chat?area=workflows&tab=workflowList");
  await page.getByText("Bug fix with a reproduction test", { exact: true }).first().click();
  const start = page.locator(".react-flow__node").filter({ hasText: /^Start$/ }).first();
  await expect(start).toBeInViewport({ ratio: 0.95 });
});
