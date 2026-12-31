import { expect, test } from "@playwright/test";
import { ensureSignedIn } from "./helpers.mjs";

test("desktop navigation fits at the compact breakpoint in both languages", async ({ page }) => {
  await ensureSignedIn(page);
  for (const language of ["en", "de"]) {
    await page.evaluate((lang) => localStorage.setItem("octryx.locale", lang), language);
    await page.goto("/chat?area=workflows&tab=workflowList");
    await expect(page.locator("html")).toHaveAttribute("lang", language);
    const rail = page.locator(".area-rail");
    for (const width of [981, 1024, 1130, 1440]) {
      await page.setViewportSize({ width, height: 820 });
      await expect(rail).toBeVisible();
      await expect(page.getByTestId("area-switcher")).toBeInViewport({ratio:0.98});
      const overlap = await rail.evaluate((root) => {
        const items = [...root.querySelectorAll("button")].map((b) => b.getBoundingClientRect())
          .filter((b) => b.width && b.height).sort((a,b) => a.left-b.left);
        return items.some((item, i) => item.left < 0 || item.right > window.innerWidth ||
          (i && items[i-1].right > item.left + 1 && items[i-1].bottom > item.top));
      });
      expect(overlap, language + " at " + width).toBe(false);
      if (process.env.OCTRYX_UI_CAPTURE) await page.screenshot({path: process.env.OCTRYX_UI_CAPTURE + "/rail-"+language+width+".png"});
    }
  }
});
