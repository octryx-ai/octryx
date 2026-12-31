import { expect, test } from "@playwright/test";
import { collectRuntimeErrors, ensureSignedIn } from "./helpers.mjs";

test("export and handover are separate and review does not send the request", async ({ page }) => {
  const errors = collectRuntimeErrors(page);
  await ensureSignedIn(page);
  const workspace = await page.request.post("/api/v1/projects", {
    data: { name: "Conversation review " + Date.now(), description: "Handover review" },
  });
  expect(workspace.ok()).toBeTruthy();
  const { id: project_id } = await workspace.json();
  const created = await page.request.post("/api/v1/sessions", { data: { project_id } });
  expect(created.ok()).toBeTruthy();
  const { id } = await created.json();
  const requests = [];
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/session-handovers")) requests.push(request.postDataJSON());
  });
  await page.goto("/chat?session_id=" + id);
  await page.getByRole("button", { name: "Export this chat" }).click();
  await expect(page.getByRole("menuitem", { name: "Export evidence PDF" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Hand this chat over" }).click();
  await page.getByRole("menuitem", { name: /Choose a person/ }).click();
  const panel = page.getByTestId("session-handover");
  await panel.getByRole("combobox").selectOption("pool");
  await panel.getByRole("textbox").fill("Continue reviewing this conversation");
  await panel.getByRole("button", { name: "Review handover" }).click();
  await expect(panel.getByRole("heading", { name: /Hand over to/ })).toBeFocused();
  expect(requests).toEqual([]);
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);
  expect(requests).toEqual([]);
  expect(errors).toEqual([]);
});

test("chat drafts survive a round trip between similarly named conversations", async ({ page }) => {
  await ensureSignedIn(page);
  const ids = [];
  for (let i = 0; i < 2; i++) {
    const created = await page.request.post("/api/v1/sessions", { data: {} });
    expect(created.ok()).toBeTruthy();
    const { id } = await created.json();
    const renamed = await page.request.post("/chat/api/sessions/" + id + "/rename", { data: { title: "Release notes" } });
    expect(renamed.ok()).toBeTruthy();
    ids.push(id);
  }
  const box = page.getByRole("textbox", { name: /Message Octryx/i });
  await page.goto("/chat?session_id=" + ids[0]);
  await box.fill("Notes for the first conversation");
  const cards = page.locator(".thread-card").filter({ hasText: "Release notes" });
  await expect(cards).toHaveCount(2);
  const other = page.locator(".thread-card:not([aria-current])").filter({ hasText: "Release notes" });
  const current = page.locator(".thread-card[aria-current]");
  const first = await current.innerText();
  const second = await other.innerText();
  expect(first).not.toEqual(second);
  await other.click();
  await expect(page).toHaveURL(new RegExp(ids[1]));
  await expect(current).toHaveText(second, { useInnerText: true });
  await expect(box).toHaveValue("");
  await box.fill("Notes for the second conversation");
  await other.click();
  await expect(page).toHaveURL(new RegExp(ids[0]));
  await expect(box).toHaveValue("Notes for the first conversation");
  await page.reload();
  await expect(box).toHaveValue("Notes for the first conversation");
});
