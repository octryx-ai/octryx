import { expect, test } from "@playwright/test";

import { password as adminPassword, username as adminName } from "./helpers.mjs";
import { NO_BRIEF, startBriefModel } from "./support/brief-model-stub.mjs";
import { JIRA_PROJECT, startJiraMock } from "./support/jira-mock.mjs";
import { bindChannel, connectTeamsBot, OWN_CHANNEL, teamsRequests } from "./support/nocode-post.mjs";
import { apiAs, connectJira, createPeople, createWorkspace, registerBriefModel, signIn } from "./support/nocode-setup.mjs";
import { approveWaiting, expectNoDefinitionText, flowRow, openEditor, openFlows, shot } from "./support/nocode-ui.mjs";
import { startTeamsMock } from "./support/teams-mock.mjs";
import {
  bindSource, createWebhook, enableDeskIntake, failedBuild, lastTrigger, mailboxPlugin, makeFlow, moveIssue,
  sendPluginEvent, sendWebhook, setWhen,
} from "./support/trigger-setup.mjs";

// WP-TRIG acceptance: a flow starts when something changes, through the real paths, and refuses visibly.
//   Setup (installation admin, API): a Workspace with an author, a viewer, a Workspace admin and a second
//   installation admin, its Jira connection (the Jira mock), its Teams bot (development mode, the Teams mock), the
//   service desk (project OPS) and Octryx as flow sources, the author's channel bound from inside Teams.
//   1. Service desk: the author's triage flow (read the desk, write a brief, ask, post to Teams) starts when a desk
//      request's status changes (the When set in the editor). The desk's intake is enabled (its first sync is one
//      burst that starts nothing), the request is moved in Jira, the next sync brings it in: the flow starts once,
//      waits for its author's approval, and Teams gets exactly one post.
//   2. Octryx: a flow bound to "a run fails" starts when another flow's run fails, and its own failing run does not
//      start it again (loop protection, shown on its row).
//   3. Plugin: a plugin active in the Workspace pushes a signed event: the bound flow starts once; a wrong signature
//      and a replay start nothing.
//   4. Git/CI: a signed GitHub "workflow run failed" at the Workspace's CI webhook starts the bound flow.
//   5. Refusals: a change the Workspace cannot have (a plugin not on, a webhook it has not) cannot be bound; a flow
//      that would post outside content without an approval cannot be bound to it; a flow whose author left the
//      Workspace is not started, and its row says why.
// Needs the platform's background workers (the trigger dispatcher and the run queue): the compose acceptance stack
// runs it (project "triggers"), with the e2e plugin folder as OCTRYX_PLUGIN_DIR. Stubs as in the no-code acceptance.
// Once per stack: a Jira issue belongs to one Workspace, so a second run's intake cannot import the mock's issues.

const BASE = process.env.OCTRYX_E2E_BASE_URL ?? "http://127.0.0.1:8000";
const NONCE = Date.now().toString(36);
const PLUGIN = "e2e.mailbox";
const MAIL_TYPE = `plugin:${PLUGIN}:mail.received`;
const PANEL = "/admin/chat/api/panel";
test.describe.configure({ retries: 0 });
test.setTimeout(420_000);

const brief = (instruction) => ({ kind: "compose", instruction });
const fromOctryx = { kind: "gather", source: "octryx", query: {} };
const ask = { kind: "approval", question: "Go on?" };
const started = (last) => last.state === "started";
const LOOP = "loop protection: this flow already ran in the chain of changes that led here";

async function removeFromWorkspace(admin, workspaceId, userId) {
  const access = await admin.ok("GET", `${PANEL}/projects/${workspaceId}/access`);
  await admin.ok("PUT", `${PANEL}/projects/${workspaceId}/access`, {
    assignments: access.assignments.filter((entry) => entry.user_id !== userId)
      .map((entry) => ({ user_id: entry.user_id, project_roles: entry.project_roles ?? [] })),
    group_assignments: access.group_assignments ?? [], role_assignments: access.role_assignments ?? [],
  });
}

const runsOf = async (person, workspaceId, flowId) =>
  (await person.ok("GET", `/api/v1/team-flows?workspace_id=${workspaceId}`)).flows.find((flow) => flow.id === flowId).runs;

// The author adds the When in the editor's Start slot: a desk request's status changes to the given one.
async function whenInEditor(page, workspaceId, name, status) {
  await openFlows(page, workspaceId);
  const { row, editor } = await openEditor(page, name);
  const start = editor.getByTestId("flow-when");
  await start.getByLabel("Start when").selectOption({ label: "A Work item's status changes" });
  await start.getByLabel("From").fill("jsm");
  await start.getByLabel("Status (now)").fill(status);
  await start.getByRole("button", { name: "Add", exact: true }).click();
  await expect(start.getByTestId("flow-when-item")).toHaveText(new RegExp(`in jsm · status \\(now\\) ${status}`));
  await expectNoDefinitionText(page, "When");
  await shot(page, "t01-when-set");
  await row.getByRole("button", { name: "Close" }).click();
}

test("a flow starts when something changes, once, through the real paths, and refuses visibly", async ({ browser }) => {
  const jira = process.env.OCTRYX_E2E_JIRA_URL ? null : await startJiraMock({ port: Number(process.env.OCTRYX_E2E_JIRA_PORT) });
  const jiraUrl = process.env.OCTRYX_E2E_JIRA_URL ?? jira.url;
  const teamsMock = process.env.OCTRYX_E2E_TEAMS_URL ? null : await startTeamsMock();
  const teams = { url: process.env.OCTRYX_E2E_TEAMS_URL ?? teamsMock.url, local: teamsMock };
  const model = process.env.OCTRYX_E2E_MODEL_READY ? null : await startBriefModel();
  const admin = await apiAs(BASE, adminName, adminPassword);
  const me = await admin.ok("GET", "/api/v1/auth/me");
  const people = await createPeople(admin, `t${NONCE}`);
  const workspaceId = await createWorkspace(admin, `Triggers ${NONCE}`, people, me.id);
  await connectJira(admin, workspaceId, jiraUrl);
  const channelId = await connectTeamsBot(admin, workspaceId, people, `t${NONCE}`);
  if (model) await registerBriefModel(admin, model.url);
  const as = {};
  for (const key of ["author", "viewer", "wsadmin", "reviewer"]) as[key] = await apiAs(BASE, people[key].username, people[key].password);
  await bindSource(as.wsadmin, workspaceId, "octryx");
  await bindSource(as.wsadmin, workspaceId, "jsm", { project_key: JIRA_PROJECT });
  await bindChannel({ base: BASE, channelId, teams, sender: "author", channel: OWN_CHANNEL, nonce: `t${NONCE}` });
  const ownTarget = (await as.author.ok("GET", `/api/v1/team-flows/post-targets?workspace_id=${workspaceId}`)).targets
    .find((target) => target.name === OWN_CHANNEL.name).id;
  try {
    const author = await signIn(browser, BASE, people.author);
    const triage = await makeFlow(as.author, workspaceId, "Desk triage", [
      { kind: "gather", source: "jsm", query: {} }, brief("What the customer asks and who should answer."), ask,
      { kind: "post", target: ownTarget }]);

    await test.step("a flow that would post outside content unseen cannot start on it", async () => {
      const unseen = await makeFlow(as.author, workspaceId, "Desk echo", [fromOctryx, brief("Echo."),
        { kind: "post", target: ownTarget }]);
      const refused = await setWhen(as.author, unseen, [{ type: "work_item.status_changed", source: "jsm" }]);
      expect([refused.status, refused.json?.detail?.code]).toEqual([422, "flow_post_needs_approval"]);
    });

    let intake = null;
    let focus = null;
    await test.step("a desk request's status changes in Jira: the triage flow starts once and posts after approval", async () => {
      await whenInEditor(author, workspaceId, "Desk triage", "Waiting for customer");
      intake = await enableDeskIntake(admin, workspaceId);
      expect(await runsOf(as.author, workspaceId, triage), "the first sync is a burst that starts nothing").toEqual([]);
      const posts = (await teamsRequests(teams)).filter((entry) => entry.kind === "thread").length;
      // T8: a second flow gathers only the change that started it (the built-in source "trigger").
      const builtIn = (await as.author.ok("GET", `/api/v1/team-flows/sources?workspace_id=${workspaceId}`)).sources ?? [];
      focus = builtIn.some((source) => source.key === "trigger" && source.built_in) ? await makeFlow(as.author, workspaceId,
        "Desk focus", [{ kind: "gather", source: "trigger", query: {} }, brief("Only the request that changed."), ask],
        [{ type: "work_item.status_changed", source: "jsm", filter: { status: "Waiting for customer" } }]) : null;
      if (!focus) {
        test.info().annotations.push({ type: "pending", description: "T8 (the trigger source) is not in this ref" });
      } else {
        // The line as the editor built it before the fix (a new Read block came with "Last 24 hours") is refused at save.
        const windowed = await as.author.call("PUT", `/api/v1/team-flows/${focus}/draft`, { blocks: [
          { kind: "gather", source: "trigger", query: { since: "-24h" } }, brief("Only the request that changed."), ask] });
        expect([windowed.status, windowed.json?.detail?.code]).toEqual([422, "flow_blocks_invalid"]);
        expect(windowed.json?.detail?.message).toMatch(/takes no time window or filter, not since/);
      }
      await moveIssue(jiraUrl, "OPS-101", "Waiting for customer");
      await intake.sync();
      const flow = await lastTrigger(as.author, workspaceId, triage, started, "the triage flow started on the change");
      expect([flow.last_trigger.type, flow.last_trigger.title]).toEqual(["work_item.status_changed",
        "Checkout times out for card payments"]);
      await intake.sync();
      await expect.poll(async () => (await runsOf(as.author, workspaceId, triage))[0]?.status,
        { message: "the started run waits for its author", timeout: 60_000 }).toBe("waiting");
      await openFlows(author, workspaceId);
      await expect(flowRow(author, "Desk triage").getByTestId("work-flows-trigger"))
        .toHaveText("Started by a change (Checkout times out for card payments)");
      await shot(author, "t02-started-by-change");
      await approveWaiting(author, workspaceId, "Desk triage", ["OPS-101"], "t03");
      expect(await runsOf(as.author, workspaceId, triage), "one start for one change, a second sync adds none")
        .toHaveLength(1);
      const threads = (await teamsRequests(teams)).filter((entry) => entry.kind === "thread").slice(posts);
      expect(threads.map((entry) => entry.channel), "exactly one post, in the author's channel").toEqual([OWN_CHANNEL.id]);
      expect(threads[0].text).toContain("Desk triage");
    });

    await test.step("a flow gathering the trigger reads only the request that started it (T8)", async () => {
      if (!focus) return;
      let run = null;
      await expect.poll(async () => (run = (await runsOf(as.author, workspaceId, focus))[0])?.status,
        { message: "the focus flow started on the same change and waits", timeout: 60_000 }).toBe("waiting");
      const brief = await as.author.ok("GET", `/api/v1/team-flows/${focus}/runs/${run.id}/brief`);
      expect(brief.items.map((item) => item.title), "exactly the request that changed, not the whole desk")
        .toEqual(["Checkout times out for card payments"]);
      expect((await runsOf(as.author, workspaceId, focus)), "one start for one change").toHaveLength(1);
    });

    await test.step("another flow's failed run starts the watcher; its own failed run does not", async () => {
      const failing = await makeFlow(as.author, workspaceId, "Nightly numbers", [fromOctryx, brief(NO_BRIEF)]);
      const watcher = await makeFlow(as.author, workspaceId, "Failure watch", [fromOctryx,
        brief(`Say which run failed. ${NO_BRIEF}`)]);
      expect((await setWhen(as.author, watcher, [{ type: "octryx.run.failed" }])).status).toBe(200);
      await as.author.ok("POST", `/api/v1/team-flows/${failing}/run`);
      // A failed step ends a flow's run at Stopped, blocked: the run failed for everyone waiting on it.
      await expect.poll(async () => (await runsOf(as.author, workspaceId, failing))[0]?.outcome,
        { message: "the failing flow's run failed", timeout: 90_000 }).toBe("blocked");
      const flow = await lastTrigger(as.author, workspaceId, watcher, (last) => last.state === "refused",
        "the watcher's own failure reached it and was refused");
      expect(flow.last_trigger.reason).toBe(LOOP);
      expect((await runsOf(as.author, workspaceId, watcher)).map((run) => run.outcome), "started once, by the other run")
        .toEqual(["blocked"]);
      await openFlows(author, workspaceId);
      await expect(flowRow(author, "Failure watch").getByTestId("work-flows-trigger"))
        .toContainText(`Refused: ${LOOP}`);
      await shot(author, "t04-loop-cut");
    });

    await test.step("a plugin's signed event starts the bound flow once; forged or replayed, nothing", async () => {
      const mail = await makeFlow(as.author, workspaceId, "Mail triage", [fromOctryx, brief("What the mail asks."), ask]);
      const unbound = await setWhen(as.author, mail, [{ type: MAIL_TYPE }]);
      expect([unbound.status, unbound.json?.detail?.code], "not on in this Workspace").toEqual([422, "flow_when_type_unknown"]);
      const plugin = await mailboxPlugin(as.wsadmin, workspaceId, PLUGIN);
      expect((await setWhen(as.author, mail, [{ type: MAIL_TYPE, filter: { text: "printer" } }])).status).toBe(200);
      const event = { id: `mail-${NONCE}`, type: "mail.received", occurred_at: new Date().toISOString(),
        subject: { id: `mail-${NONCE}` }, data: { title: "The printer on floor 3 is down", mailbox: "support" } };
      const forged = await sendPluginEvent(BASE, plugin, event, "not-the-secret");
      expect([forged.status, (await forged.json()).detail?.code]).toEqual([401, "signature_invalid"]);
      const pushed = await sendPluginEvent(BASE, plugin, event);
      expect(pushed.status).toBe(202);
      const flow = await lastTrigger(as.author, workspaceId, mail, started, "the mail flow started");
      expect([flow.last_trigger.type, flow.last_trigger.title]).toEqual([MAIL_TYPE, "The printer on floor 3 is down"]);
      const replay = await sendPluginEvent(BASE, plugin, event);
      expect([replay.status, (await replay.json()).duplicate]).toEqual([202, true]);
      await expect.poll(async () => (await runsOf(as.author, workspaceId, mail)).length, { timeout: 30_000 }).toBe(1);
    });

    await test.step("a signed CI webhook's failed build starts the bound flow", async () => {
      const builds = await makeFlow(as.author, workspaceId, "Build watch", [fromOctryx, brief("Why the build broke."), ask]);
      const unbound = await setWhen(as.author, builds, [{ type: "ci.build.failed" }]);
      expect([unbound.status, unbound.json?.detail?.code], "no CI webhook here yet").toEqual([422, "flow_when_type_unknown"]);
      const hook = await createWebhook(admin, workspaceId, "ci_build", `CI ${NONCE}`);
      expect((await setWhen(as.author, builds, [{ type: "ci.build.failed", source: hook.id }])).status).toBe(200);
      const forged = await sendWebhook(BASE, hook, failedBuild(NONCE), { "X-GitHub-Event": "workflow_run" }, "wrong");
      expect(forged.status).toBe(401);
      const sent = await sendWebhook(BASE, hook, failedBuild(NONCE), { "X-GitHub-Event": "workflow_run" });
      expect(sent.status, await sent.text()).toBe(202);
      const flow = await lastTrigger(as.author, workspaceId, builds, started, "the build flow started");
      expect([flow.last_trigger.type, flow.last_trigger.title]).toEqual(["ci.build.failed", "CI failed on main"]);
    });

    await test.step("a flow whose author left the Workspace is not started, and its row says why", async () => {
      const leaver = await makeFlow(as.wsadmin, workspaceId, "Done follow-up", [
        { kind: "gather", source: "jsm", query: {} }, brief("What was closed."), ask]);
      expect((await setWhen(as.wsadmin, leaver, [{ type: "work_item.status_changed", source: "jsm",
        filter: { status: "Done", status_from: "In Progress" } }])).status).toBe(200);
      await removeFromWorkspace(admin, workspaceId, people.wsadmin.id);
      await moveIssue(jiraUrl, "OPS-103", "Done");
      await intake.sync();
      const flow = await lastTrigger(admin, workspaceId, leaver, (last) => last.state !== "starting",
        "the change reached the flow");
      expect(flow.last_trigger.state).toBe("refused");
      expect(flow.last_trigger.reason).toMatch(/^the flow's author can no longer run it/);
      expect(flow.runs).toEqual([]);
      const reviewer = await signIn(browser, BASE, people.reviewer);
      await openFlows(reviewer, workspaceId);
      await expect(flowRow(reviewer, "Done follow-up").getByTestId("work-flows-trigger"))
        .toContainText("Refused: the flow's author can no longer run it");
      await expectNoDefinitionText(reviewer, "refused row");
      await shot(reviewer, "t05-refused-author-left");
      await reviewer.context().close();
    });
  } finally {
    await Promise.all([admin.dispose(), ...Object.values(as).map((api) => api.dispose())]);
    await jira?.close();
    await teamsMock?.close();
    await model?.close();
  }
});
