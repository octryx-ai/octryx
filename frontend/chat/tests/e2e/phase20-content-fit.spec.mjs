import { expect, test } from "@playwright/test";
import { ensureSignedIn } from "./helpers.mjs";

const panels = [
  ["area=work&work_view=intake", ".work-intake"],
  ["area=coding&coding_view=sessions", '[data-testid="coding-session-tabs"]'],
  ["area=agents&agents_view=classification", '[data-testid="classification-select"]'],
  ["area=operations&tab=observabilityRuns", '[data-testid="observability-runs"]'],
  ["area=operations&tab=observabilityDecisions", '[data-testid="observability-decisions"]'],
  ["area=operations&tab=observabilityAudit", '[data-testid="observability-audit"]'],
  ["area=admin&tab=modelOrder", '[data-testid="default-and-fallback"]'],
  ["area=admin&tab=policyTestBench", '[data-testid="policy-engine-card"]'],
];

for (const locale of ["en", "de"]) {
  test(`phone forms fit their panels in ${locale}`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.addInitScript(value => localStorage.setItem("octryx.locale", value), locale);
    await ensureSignedIn(page);
    const response = await page.request.get("/api/v1/projects");
    expect(response.ok()).toBeTruthy();
    const data = await response.json();
    const workspace = (data.items ?? data)[0].id;
    for (const [query, selector] of panels) {
      await page.goto("/chat?" + query + "&workspace_id=" + encodeURIComponent(workspace));
      await expect(page.locator("html")).toHaveAttribute("lang", locale);
      const body = page.locator(".work-area__body:visible, .admin-panel__body:visible").first();
      await expect(body, query).toBeVisible();
      await expect(body.locator(selector), query).toBeVisible();
      await expect(page.locator(".workspace__error--boundary")).toHaveCount(0);
      await page.evaluate(() => document.fonts.ready);
      await expect.poll(() => body.evaluate(el => el.scrollWidth - el.clientWidth), {
        message: query,
      }).toBeLessThanOrEqual(1);
    }
  });
}

test("policy template labels and descriptions stay inside their cards", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await ensureSignedIn(page);
  await page.goto("/chat?area=admin&tab=cedarPolicies");
  const cards = page.getByTestId("policy-template");
  await expect(cards.first()).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  expect(await cards.evaluateAll(items => items.filter(card =>
    card.scrollWidth > card.clientWidth + 1 ||
    Array.from(card.querySelectorAll("*")).some(child =>
      child.getBoundingClientRect().right > card.getBoundingClientRect().right + 1)
  ).map(card => card.innerText))).toEqual([]);
});
