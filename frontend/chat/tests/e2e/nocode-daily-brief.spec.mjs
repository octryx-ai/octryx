import { expect, test } from "@playwright/test";

import { password as adminPassword, username as adminName } from "./helpers.mjs";
import { startBriefModel } from "./support/brief-model-stub.mjs";
import { JIRA_KEYS, JIRA_PROJECT, startJiraMock } from "./support/jira-mock.mjs";
import {
  bindChannel, connectTeamsBot, OWN_CHANNEL, postFourEyes, postRefusals, postStep, TEAMMATE_CHANNEL,
} from "./support/nocode-post.mjs";
import { apiAs, connectJira, createPeople, createWorkspace, registerBriefModel, signIn } from "./support/nocode-setup.mjs";
import {
  addBlock, expectNoDefinitionText, flowRow, openEditor, openFlows, openSection, runAndApprove, shot,
} from "./support/nocode-ui.mjs";
import { describeStep, modelControl, seatStep } from "./support/nocode-words.mjs";
import { startTeamsMock } from "./support/teams-mock.mjs";

// WP-NOCODE acceptance: the owner's daily brief made, run, approved and posted by people who never see YAML or JSON.
//   Setup (installation admin, API): a Workspace with an author (member), a viewer, a Workspace admin and a second
//   installation admin; the Workspace's Jira connection to the Jira mock; its Teams bot (development mode) posting
//   to the Teams mock; a model route to the scripted model when the stack has none. Everything after that happens in
//   a browser as the person named in each step; Teams' own messages ("@Octryx post briefs here") are played by the
//   spec through the bot's webhook.
//   1. The Workspace admin connects the sources `octryx`, Jira and the service desk (project OPS) in Work › Flows.
//   1b. From words (S5, `describeStep`): the author describes the daily brief; the generator's validator refuses
//      the model's first line and re-asks; the valid line shows as blocks, the support part is removed by a click,
//      the flow is made. A line that never validates is never saved; the own seat is refused by name, no device.
//   2. The author makes the daily brief from the preset, and builds a second one block by block in the editor
//      (read Octryx, read Jira, write a brief, ask before going on; Mon–Fri 08:00 Europe/Zurich).
//   3. The author runs them now, opens the waiting decision, sees the brief citing Jira and Octryx items, approves.
//   4. Post (S3): the author binds a Teams channel, adds "Post the brief" to it, runs and approves: Teams gets exactly
//      one post with the brief, whose link opens the brief page with the cited items.
//   5. Refusals: a viewer cannot make a flow; a step that writes cannot be put into a flow; a place not bound to the
//      Workspace and customer content posted unseen are refused; a Post to a teammate's channel waits for a second
//      person, the flow's Workspace admin, who publishes it.
// Stubs: without OCTRYX_E2E_JIRA_URL the Jira mock runs in this process on OCTRYX_E2E_JIRA_PORT (the server admits
// that one loopback address, playwright.config.mjs); without OCTRYX_E2E_TEAMS_URL the Teams mock runs here too;
// without OCTRYX_E2E_MODEL_READY the scripted model runs here and is registered as a gateway route (else the spec
// queues its answers at OCTRYX_E2E_MODEL_STUB_URL). A compose stack passes them all (the acceptance harness).

const BASE = process.env.OCTRYX_E2E_BASE_URL ?? "http://127.0.0.1:8000";
const NONCE = Date.now().toString(36);
const ZONE = "Europe/Zurich";
test.describe.configure({ retries: 0 });
test.setTimeout(360_000);

async function connectSources(page, workspaceId) {
  await openFlows(page, workspaceId);
  const sources = page.getByTestId("work-flows-sources");
  await openSection(sources);
  const octryx = sources.getByTestId("work-flows-source").filter({ hasText: /^Octryx/ });
  await octryx.getByRole("button", { name: "Connect" }).click();
  await expect(octryx).toContainText("Connected");
  const jira = sources.getByTestId("work-flows-source").filter({ hasText: /^Jira(?! Service)/ });
  await jira.getByLabel("Jira project key").fill(JIRA_PROJECT);
  await jira.getByRole("button", { name: "Connect" }).click();
  await expect(sources.getByTestId("work-flows-source").filter({ hasText: `Jira (${JIRA_PROJECT})` })).toContainText("Connected");
  const desk = sources.getByTestId("work-flows-source").filter({ hasText: /^Jira Service Management/ });
  await desk.getByLabel("Service desk project key").fill(JIRA_PROJECT);
  await desk.getByRole("button", { name: "Connect" }).click();
  await expect(desk).toContainText("Connected");
  await expectNoDefinitionText(page, "sources");
  await shot(page, "01-sources-connected");
}

async function makeFromPreset(page, { name, sources, approval }) {
  const form = page.getByTestId("work-flows-new");
  await openSection(form);
  await form.getByLabel("Name").fill(name);
  // The form keeps the last flow's choices: every source is set, not only the wanted ones ticked.
  for (const box of await form.getByRole("group", { name: "Read from" }).getByRole("checkbox").all()) {
    const label = await box.locator("xpath=..").innerText();
    await box.setChecked(sources.some((source) => (source instanceof RegExp ? source.test(label) : label === source)));
  }
  await form.getByLabel("Days").selectOption({ label: "Mon–Fri" });
  await form.getByLabel("Time", { exact: true }).fill("08:00");
  await form.getByLabel("Time zone").fill(ZONE);
  await form.getByLabel("Ask me before it is used").setChecked(approval);
  await form.getByRole("button", { name: "Make the flow" }).click();
  await expect(flowRow(page, name)).toBeVisible();
  await expect(flowRow(page, name).getByTestId("work-flows-state")).toHaveText(`Mon–Fri at 08:00 (${ZONE})`);
}

// The build by clicks. A new flow starts from the preset (the editor opens an existing flow only); its blocks are
// then replaced: read Octryx, read Jira, write a brief, ask before going on.
async function buildInEditor(page, name) {
  await makeFromPreset(page, { name, sources: [/^Octryx/], approval: false });
  const { row, editor } = await openEditor(page, name);
  await expect(editor.getByTestId("flow-editor-block")).toHaveCount(2);
  await editor.getByTestId("flow-editor-block").filter({ hasText: "Write a brief" }).getByRole("button", { name: "Remove block" }).click();
  await expect(editor.getByTestId("flow-editor-block")).toHaveCount(1);
  const jira = await addBlock(editor, "Read from a source");
  await jira.getByLabel("Source").selectOption({ label: "Jira" });
  await jira.getByLabel("Name").fill("Jira: what moved");
  await jira.getByLabel("What to read: when").selectOption({ label: "Last 24 hours" });
  const compose = await addBlock(editor, "Write a brief");
  await compose.getByLabel("What to write").fill("The daily: what happened, what is planned and by whom, blockers.");
  const ask = await addBlock(editor, "Ask before going on");
  await ask.getByLabel("Question").fill("Post this brief?");
  await expect(editor.getByTestId("flow-editor-block")).toHaveCount(4);
  const offered = await editor.getByLabel("Add a block").locator("option").allTextContents();
  expect(offered.filter((label) => label !== "Add a block…"), "only blocks that read, group or post the brief")
    .toEqual(["Read from a source", "Who does what", "Team trends", "Post the brief"]);
  await expectNoDefinitionText(page, "editor");
  await shot(page, "03-editor-built");
  await editor.getByRole("button", { name: "Publish" }).click();
  await expect(editor.getByRole("status")).toHaveText("Published: the next run uses it.");
  await row.getByRole("button", { name: "Close" }).click();
  await row.getByTestId("work-flows-settings").locator("summary").click();
  await row.getByRole("button", { name: "Change when" }).click();
  await row.getByLabel("Days").selectOption({ label: "Mon–Fri" });
  await row.getByLabel("Time", { exact: true }).fill("08:00");
  await row.getByLabel("Time zone").fill(ZONE);
  await row.getByRole("button", { name: "Save", exact: true }).click();
  await expect(flowRow(page, name).getByTestId("work-flows-state")).toHaveText(`Mon–Fri at 08:00 (${ZONE})`);
}

test("a team member makes, runs, approves and posts the daily brief without seeing a definition", async ({ browser }) => {
  const jira = process.env.OCTRYX_E2E_JIRA_URL ? null : await startJiraMock({ port: Number(process.env.OCTRYX_E2E_JIRA_PORT) });
  const jiraUrl = process.env.OCTRYX_E2E_JIRA_URL ?? jira.url;
  const teamsMock = process.env.OCTRYX_E2E_TEAMS_URL ? null : await startTeamsMock();
  const teams = { url: process.env.OCTRYX_E2E_TEAMS_URL ?? teamsMock.url, local: teamsMock };
  const model = process.env.OCTRYX_E2E_MODEL_READY ? null : await startBriefModel();
  const admin = await apiAs(BASE, adminName, adminPassword);
  const me = await admin.ok("GET", "/api/v1/auth/me");
  const people = await createPeople(admin, NONCE);
  const workspaceId = await createWorkspace(admin, `Team daily ${NONCE}`, people, me.id);
  await connectJira(admin, workspaceId, jiraUrl);
  const channelId = await connectTeamsBot(admin, workspaceId, people, NONCE);
  if (model) await registerBriefModel(admin, model.url);
  const as = {};
  for (const key of ["author", "viewer", "wsadmin", "reviewer"]) as[key] = await apiAs(BASE, people[key].username, people[key].password);
  const flowNamed = async (name) => (await as.author.ok("GET", `/api/v1/team-flows?workspace_id=${workspaceId}`)).flows
    .find((flow) => flow.name === name);
  try {
    await test.step("the Workspace admin connects the sources", async () => {
      const page = await signIn(browser, BASE, people.wsadmin);
      await connectSources(page, workspaceId);
      await page.context().close();
    });

    const author = await signIn(browser, BASE, people.author);
    await test.step("the author drafts the daily brief from words and makes it", async () => {
      await describeStep(author, { workspaceId, model: modelControl(model), author: as.author, flowName: "Daily brief (words)" });
    });
    await test.step("the own seat is a choice the installation allows, refused by name without a device", async () => {
      await seatStep(author, { workspaceId, model: modelControl(model), admin });
    });
    await test.step("the author makes the daily brief from the preset", async () => {
      await openFlows(author, workspaceId);
      await makeFromPreset(author, { name: "Daily brief (preset)", sources: [/^Octryx/, `Jira (${JIRA_PROJECT})`], approval: true });
      await expectNoDefinitionText(author, "preset");
      await shot(author, "02-preset-made");
    });
    await test.step("the author builds the daily brief in the editor", async () => {
      await buildInEditor(author, "Daily brief (built)");
    });
    // The preset's run is news for the built flow's Octryx step: its brief cites the Jira issues and that run.
    let cited = JIRA_KEYS;
    await test.step("run now, the brief waits for approval, the author approves it", async () => {
      await runAndApprove(author, workspaceId, "Daily brief (preset)", JIRA_KEYS, "04");
      cited = [...JIRA_KEYS, (await flowNamed("Daily brief (preset)")).runs[0].id];
      await runAndApprove(author, workspaceId, "Daily brief (built)", cited, "05");
      const searched = jira ? jira.requests : (await (await fetch(`${jiraUrl}/__mock/requests`)).json()).requests;
      expect(searched.some((entry) => entry.path.includes("/search") && entry.jql.includes(`project = "${JIRA_PROJECT}"`)),
        "the flow read the Jira project").toBe(true);
    });

    await test.step("the brief is posted to the author's Teams channel and read on its page", async () => {
      await bindChannel({ base: BASE, channelId, teams, sender: "author", channel: OWN_CHANNEL, nonce: NONCE });
      await postStep(author, { workspaceId, flowName: "Daily brief (built)", teams, cited });
    });

    await test.step("a viewer cannot make a flow", async () => {
      const viewer = await signIn(browser, BASE, people.viewer);
      await openFlows(viewer, workspaceId);
      await expect(viewer.getByTestId("work-flows-not-author")).toBeVisible();
      await expect(viewer.getByTestId("work-flows-new")).toHaveCount(0);
      await expect(flowRow(viewer, "Daily brief (built)").getByRole("button", { name: "Run now" })).toHaveCount(0);
      await shot(viewer, "10-viewer");
      const refused = await as.viewer.call("POST", "/api/v1/team-flows", { workspace_id: workspaceId, name: "Mine",
        template: "daily_brief", params: { sources: [{ step: "octryx", source: "octryx" }] } });
      expect([refused.status, refused.json?.detail?.code]).toEqual([403, "flow_author_required"]);
    });

    await test.step("a step that writes stays out of a flow; a Post goes only where it may", async () => {
      const built = await flowNamed("Daily brief (built)");
      const writing = await as.author.call("PUT", `/api/v1/team-flows/${built.id}/draft`, {
        blocks: [{ kind: "gather", source: "octryx", query: {} }, { kind: "jira_comment", text: "done" }] });
      expect([writing.status, writing.json?.detail?.code]).toEqual([422, "flow_blocks_invalid"]);
      expect((await as.author.call("POST", "/api/v1/flows", { key: `nc-write-${NONCE}`, name: "Writes",
        project_id: workspaceId, definition: {} })).status, "a member has no Workflows designer").toBe(403);
      const targets = (await as.author.ok("GET", `/api/v1/team-flows/post-targets?workspace_id=${workspaceId}`)).targets;
      await postRefusals(as.author, { workspaceId, builtId: built.id,
        ownTarget: targets.find((target) => target.name === OWN_CHANNEL.name).id });
    });

    await test.step("a Post to a teammate's channel is published by the Workspace admin", async () => {
      await bindChannel({ base: BASE, channelId, teams, sender: "wsadmin", channel: TEAMMATE_CHANNEL, nonce: NONCE });
      await postFourEyes(author, { workspaceId, flowName: "Daily brief (preset)",
        flowId: (await flowNamed("Daily brief (preset)")).id, wsadmin: as.wsadmin, reviewer: as.reviewer });
    });
  } finally {
    await Promise.all([admin.dispose(), ...Object.values(as).map((api) => api.dispose())]);
    await jira?.close();
    await teamsMock?.close();
    await model?.close();
  }
});
