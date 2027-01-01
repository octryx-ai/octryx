// NOCODE S5 in the acceptance: the daily brief from words through the gateway and the generator's validator loop,
// the support part removed by a click, the flow made; a line that never validates is never saved; the seat choice.
import { expect } from "@playwright/test";

import { SUPPORT_TITLE } from "./flow-generation-answer.mjs";
import { expectNoDefinitionText, flowRow, openFlows, openSection, shot } from "./nocode-ui.mjs";

const RUNTIME_SETTINGS = "/admin/chat/api/panel/runtime-settings";
export const DAILY_DESCRIPTION = "Every weekday at 8:00 in Zurich, prepare the team's daily: what happened yesterday "
  + "and what is planned today, who does what, problems and blockers, and new customer requests from support. Let me "
  + "check the brief before it is used, then post it to the team.";
const NEVER_VALID = "Every Friday, a digest of the tickets in our help desk.";
const SEAT_REQUIRED = "Generating on your own seat needs a usable device and model.";

// The scripted model as the spec reaches it: in this process, or the compose stack's on its published port.
export function modelControl(local) {
  if (local) return { calls: async () => local.calls, script: async (answers) => local.script(answers) };
  const url = process.env.OCTRYX_E2E_MODEL_STUB_URL;
  return {
    calls: async () => (await (await fetch(`${url}/__stub/calls`)).json()).calls,
    script: async (answers) => {
      await fetch(`${url}/__stub/script`, { method: "POST", body: JSON.stringify({ answers }) });
    },
  };
}

const generations = async (model) => (await model.calls()).filter((call) => call.kind === "generate");

async function draft(form, description) {
  await form.getByLabel("What should the flow do?").fill(description);
  await form.getByRole("button", { name: "Draft it from my words" }).click();
  await expect(form.getByRole("button", { name: "Draft it from my words" })).toBeEnabled();
}

// A Source choice shows its value once its options (the Workspace's sources) have loaded.
async function sourceOf(block) {
  const choice = block.getByLabel("Source");
  if (!(await choice.count())) return "";
  await expect(choice).not.toHaveValue("");
  return choice.inputValue();
}

export async function describeStep(page, { workspaceId, model, author, flowName }) {
  await openFlows(page, workspaceId);
  const form = page.getByTestId("work-flows-generate");
  await openSection(form);
  const flowCount = async () => (await author.ok("GET", `/api/v1/team-flows?workspace_id=${workspaceId}`)).flows.length;

  // Three answers the validator refuses: the third ends the loop, and nothing is saved.
  const flowsBefore = await flowCount();
  let asked = (await generations(model)).length;
  await model.script(["invalid", "invalid", "invalid"]);
  await draft(form, NEVER_VALID);
  await expect(form).toContainText("No line came out that Octryx can run");
  await expect(form.getByTestId("work-flows-generated")).toHaveCount(0);
  expect((await generations(model)).length - asked, "three attempts").toBe(3);
  expect(await flowCount(), "a line that never validates is never saved").toBe(flowsBefore);

  // One refused answer, asked again with the refusal: only the valid line comes back.
  asked = (await generations(model)).length;
  await model.script(["invalid"]);
  await draft(form, DAILY_DESCRIPTION);
  const generated = form.getByTestId("work-flows-generated");
  await expect(generated).toBeVisible();
  const calls = (await generations(model)).slice(asked);
  expect(calls.map((call) => call.refusedBefore), "re-asked once with the refusal").toEqual([false, true]);
  await expect(generated).toContainText("Mon–Fri at 08:00 (Europe/Zurich)");
  await expect(form.getByTestId("work-flows-gaps")).toContainText("post it to the team");
  const blocks = generated.getByTestId("flow-editor-block");
  await expect(blocks).toHaveCount(5);
  const sources = [];
  for (const block of await blocks.all()) sources.push(await sourceOf(block));
  expect(sources.filter(Boolean).sort(), "only connected sources").toEqual(["jira", "jsm", "octryx"]);
  await expectNoDefinitionText(page, "generated line");
  await shot(page, "02a-generated-from-words");

  // The support part goes by a click; the rest is made into a flow, published by its author (it only reads).
  const support = (await blocks.all())[sources.indexOf("jsm")];
  await expect(support.getByLabel("Name")).toHaveValue(SUPPORT_TITLE);
  await support.getByRole("button", { name: "Remove block" }).click();
  await expect(blocks).toHaveCount(4);
  await generated.getByRole("textbox", { name: "Name", exact: true }).first().fill(flowName);
  await generated.getByRole("button", { name: "Make the flow" }).click();
  await expect(flowRow(page, flowName).getByTestId("work-flows-state")).toHaveText("Mon–Fri at 08:00 (Europe/Zurich)");
  const made = (await author.ok("GET", `/api/v1/team-flows?workspace_id=${workspaceId}`)).flows
    .find((flow) => flow.name === flowName);
  const editor = await author.ok("GET", `/api/v1/team-flows/${made.id}/editor`);
  expect(editor.blocks.map((block) => block.kind)).toEqual(["gather", "gather", "compose", "approval"]);
  expect(editor.blocks.map((block) => block.source).filter(Boolean).sort()).toEqual(["jira", "octryx"]);
  expect([editor.draft, editor.review]).toEqual([null, null]);
  await expectNoDefinitionText(page, "flow made from words");
  await shot(page, "02b-made-from-words");
}

// The person's own seat, allowed by the installation: with no device online the choice is refused by name and the
// gateway model is not asked; switched off, the choice is gone.
export async function seatStep(page, { workspaceId, model, admin }) {
  await admin.ok("PUT", RUNTIME_SETTINGS, { allow_seat_generation: true });
  await openFlows(page, workspaceId);
  const form = page.getByTestId("work-flows-generate");
  await openSection(form);
  const seat = form.getByTestId("work-flows-seat");
  await expect(seat).toBeVisible();
  await seat.getByRole("checkbox").check();
  const asked = (await generations(model)).length;
  await draft(form, DAILY_DESCRIPTION);
  await expect(form.getByRole("alert")).toContainText(SEAT_REQUIRED);
  await expect(form.getByTestId("work-flows-generated")).toHaveCount(0);
  expect((await generations(model)).length, "nothing generated through the gateway").toBe(asked);
  await shot(page, "02c-seat-required");
  await admin.ok("PUT", RUNTIME_SETTINGS, { allow_seat_generation: false });
  await openFlows(page, workspaceId);
  await expect(page.getByTestId("work-flows-generate")).toBeVisible();
  await expect(page.getByTestId("work-flows-seat")).toHaveCount(0);
  await admin.ok("PUT", RUNTIME_SETTINGS, { allow_seat_generation: true });
}
