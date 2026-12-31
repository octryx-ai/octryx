// What the no-code acceptance does on the Flows and Runs pages, shared by its steps.
import { expect, test } from "@playwright/test";

import { BRIEF_HEADING } from "./brief-model-stub.mjs";

// A definition's own words: none of them may ever be on a person's screen.
const RAW_DEFINITION = /(^|\n)\s*(steps|nodes|edges|blocks|execution_kind)\s*:|\{\s*"|"(nodes|edges|blocks|config|params|kind)"\s*:|platform_action|source\.list|compose\.brief|channel\.post|user_confirmation/;

export const flowsUrl = (workspaceId) => `/chat?area=work&work_view=flows&workspace_id=${workspaceId}`;
const runsUrl = (workspaceId) => `/chat?area=work&work_view=runs&workspace_id=${workspaceId}`;

export async function expectNoDefinitionText(page, where) {
  const text = await page.locator("body").innerText();
  expect(text, `raw definition text on the screen (${where})`).not.toMatch(RAW_DEFINITION);
}

export async function shot(page, name) {
  const folder = process.env.OCTRYX_E2E_SHOTS;
  await page.screenshot({ path: folder ? `${folder}/${name}.png` : test.info().outputPath(`${name}.png`), fullPage: true });
}

export async function openFlows(page, workspaceId) {
  await page.goto(flowsUrl(workspaceId), { waitUntil: "domcontentloaded" });
  await expect(page.getByTestId("work-flows")).toBeVisible();
  await expect(page.getByText("Loading the flows…")).toHaveCount(0);
}

export async function openSection(section) {
  await expect(section).toBeVisible();
  if (await section.getAttribute("open") === null) {
    await section.locator(":scope > summary").click();
  }
}

export const flowRow = (page, name) => page.getByTestId("work-flows-row").filter({ hasText: name });

export async function addBlock(editor, title) {
  await editor.getByLabel("Add a block").selectOption({ label: title });
  await editor.getByRole("button", { name: "Add", exact: true }).click();
  return editor.getByTestId("flow-editor-block").last();
}

export async function openEditor(page, name) {
  const row = flowRow(page, name);
  await row.getByRole("button", { name: "Edit blocks" }).click();
  const editor = row.getByTestId("flow-editor");
  await expect(editor.getByTestId("flow-editor-block").first()).toBeVisible();
  return { row, editor };
}

// Run now, then the decision the run waits for: the brief with the items it cites, approved by its author.
export async function runAndApprove(page, workspaceId, name, cited, shotName) {
  await flowRow(page, name).getByRole("button", { name: "Run now" }).click();
  await approveWaiting(page, workspaceId, name, cited, shotName);
}

// The decision a run of the flow waits for (started by hand or by a change), approved by its author.
export async function approveWaiting(page, workspaceId, name, cited, shotName) {
  await expect(flowRow(page, name)).toContainText("Last run: Waiting for you");
  await page.goto(runsUrl(workspaceId), { waitUntil: "domcontentloaded" });
  const waiting = page.getByTestId("work-runs-waiting").filter({ hasText: name });
  await expect(waiting).toBeVisible();
  await waiting.getByRole("link", { name: "Open decision" }).click();
  const bar = page.getByTestId("workflow-run-bar");
  await expect(bar).toBeVisible();
  const toggle = bar.getByTestId("workflow-run-bar-toggle");
  await expect(async () => {
    if ((await toggle.getAttribute("aria-expanded")) !== "true") await toggle.click();
    await expect(bar.getByTestId("workflow-run-bar-details")).toContainText(BRIEF_HEADING, { timeout: 2_000 });
  }).toPass();
  for (const key of cited) await expect(bar).toContainText(`[${key}]`);
  await expectNoDefinitionText(page, "decision");
  await shot(page, `${shotName}-decision-with-brief`);
  // A flow's brief is approved as a brief ("Approve and post" when a Post follows); the bar and its details both offer
  // it, and the brief reads as Markdown.
  await expect(bar.getByTestId("run-payload-markdown").first()).toBeVisible();
  await bar.getByRole("button", { name: /^Approve( and post)?$/ }).first().click();
  // The run finishes after the click (its Post, then Done); the Flows page shows it on its next load.
  await expect(async () => {
    await openFlows(page, workspaceId);
    await expect(flowRow(page, name)).toContainText("Last run: Done", { timeout: 3_000 });
  }).toPass({ timeout: 60_000 });
  await shot(page, `${shotName}-flow-done`);
}
