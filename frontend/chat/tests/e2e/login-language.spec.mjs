import { expect, test } from "@playwright/test";

test.use({ storageState: { cookies: [], origins: [] }, locale: "de-CH" });

test("local sign-in defaults to English and keeps an explicit language choice", async ({ page }) => {
  await page.goto("/chat/login");
  const language = page.getByRole("combobox", { name: "Language" });
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await language.selectOption("de");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("lang", "de");
  await page.getByRole("button", { name: "Anmelden", exact: true }).press("Enter");
  const username = page.locator("#username");
  await expect(username).toBeFocused();
  await expect(username).toHaveAccessibleDescription("Gib deinen Benutzernamen ein.");
  await username.fill("local");
  await username.press("Enter");
  await expect(page.locator("#password")).toBeFocused();
  await expect(username).not.toHaveAttribute("aria-describedby", "usernameError");
  await page.getByRole("button", { name: "Passwort anzeigen" }).click();
  await page.getByRole("combobox", { name: "Sprache" }).selectOption("en");
  await expect(page.getByRole("button", { name: "Hide password" })).toBeVisible();
  await expect(username).toHaveValue("local");
});
