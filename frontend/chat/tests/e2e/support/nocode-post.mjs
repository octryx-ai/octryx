// NOCODE S3 in the acceptance: the Workspace's Teams bot, channels bound from inside Teams, the editor-built brief
// posted after its approval and read on its brief page, and the Post refusals.
import { expect } from "@playwright/test";

import { BRIEF_HEADING } from "./brief-model-stub.mjs";
import { JIRA_KEYS } from "./jira-mock.mjs";
import { addBlock, expectNoDefinitionText, flowRow, openEditor, openFlows, runAndApprove, shot } from "./nocode-ui.mjs";
import { channelMessage, TENANT } from "./teams-mock.mjs";

const PANEL = "/admin/chat/api/panel";
export const OWN_CHANNEL = { id: "19:daily-standup@thread.tacv2", name: "daily-standup" };
export const TEAMMATE_CHANNEL = { id: "19:delivery-leads@thread.tacv2", name: "delivery-leads" };
const teamsId = (key, nonce) => `29:${key}-${nonce}`;

// The Workspace's Teams bot, set up by an installation admin (Admin › Channels does the same call). Development mode:
// no Azure app, the bot posts to the Bot Framework address each channel message names (the Teams mock).
export async function connectTeamsBot(admin, workspaceId, people, nonce) {
  const mappings = Object.fromEntries(Object.entries(people).map(([key, person]) => [teamsId(key, nonce), person.id]));
  const created = await admin.ok("POST", `${PANEL}/channels`, {
    plugin_id: "msteams", name: "Octryx bot", project_id: workspaceId, enabled: true,
    config: { dev_mode: true, tenant_id: TENANT, sender_mappings: mappings },
  });
  expect(created.status, `the Teams bot runs: ${JSON.stringify(created).slice(0, 300)}`).toBe("running");
  return String(created.id);
}

export function teamsRequests(teams) {
  return teams.local ? Promise.resolve(teams.local.requests)
    : fetch(`${teams.url}/__mock/requests`).then((answer) => answer.json()).then((body) => body.requests);
}

// "@Octryx post briefs here", written in the channel by the person who binds it; the bot answers in the channel.
export async function bindChannel({ base, channelId, teams, sender, channel, nonce }) {
  const activity = channelMessage({ serviceUrl: teams.url, sender: teamsId(sender, nonce), channel,
    text: "post briefs here" });
  const answer = await fetch(`${base}/api/v1/channels/${channelId}/webhook`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(activity) });
  expect(answer.status, "Teams' message is taken").toBeLessThan(300);
  await expect.poll(async () => (await teamsRequests(teams)).filter((entry) => entry.kind === "reply")
    .map((entry) => entry.text).join("\n"), { message: "the bot's answer in the channel", timeout: 20_000 })
    .toContain(`${channel.name} now takes briefs`);
}

// The built flow posts to the author's own channel: published by its author alone, posted once after the approval,
// and the post's link opens the brief page with the brief and the items it cites.
export async function postStep(page, { workspaceId, flowName, teams, cited }) {
  await openFlows(page, workspaceId);
  await expect(page.getByTestId("work-flows-target").filter({ hasText: OWN_CHANNEL.name })).toContainText("Yours");
  const { row, editor } = await openEditor(page, flowName);
  const post = await addBlock(editor, "Post the brief");
  await post.getByLabel("Post to").selectOption({ label: OWN_CHANNEL.name });
  await expectNoDefinitionText(page, "editor with Post");
  await shot(page, "06-post-block");
  await editor.getByRole("button", { name: "Publish" }).click();
  await expect(editor.getByRole("status")).toHaveText("Published: the next run uses it.");
  await row.getByRole("button", { name: "Close" }).click();
  const before = (await teamsRequests(teams)).filter((entry) => entry.kind === "thread").length;
  await runAndApprove(page, workspaceId, flowName, cited, "07");
  const threads = (await teamsRequests(teams)).filter((entry) => entry.kind === "thread").slice(before);
  expect(threads.length, "exactly one post").toBe(1);
  const [posted] = threads;
  expect(posted.channel).toBe(OWN_CHANNEL.id);
  for (const text of [flowName, BRIEF_HEADING, ...cited.map((key) => `[${key}]`)]) expect(posted.text).toContain(text);
  const link = /\/chat\?area=work&work_view=flows&flow_id=[^&\s)]+&run_id=[^&\s)]+/.exec(posted.text)?.[0];
  if (link) await page.goto(link, { waitUntil: "domcontentloaded" });
  else await flowRow(page, flowName).getByRole("button", { name: "Open the last brief" }).click();
  const brief = page.getByTestId("work-flows-brief");
  await expect(brief).toContainText(`Posted to ${OWN_CHANNEL.name}`);
  await expect(brief.getByTestId("work-flows-brief-text")).toContainText(JIRA_KEYS[0]);
  const items = brief.getByTestId("work-flows-brief-item");
  for (const key of cited) await expect(items.filter({ hasText: key })).toHaveCount(1);
  await expect(items.filter({ hasText: JIRA_KEYS[0] }).getByRole("link", { name: JIRA_KEYS[0] })).toHaveAttribute(
    "href", new RegExp(`/browse/${JIRA_KEYS[0]}$`));
  await expectNoDefinitionText(page, "brief page");
  await shot(page, "08-brief-page");
  return { linked: Boolean(link) };
}

// What S3 refuses: a place not bound to the Workspace, and a Post of customer content nobody let on.
export async function postRefusals(author, { workspaceId, builtId, ownTarget }) {
  const unknown = await author.call("POST", "/api/v1/team-flows", { workspace_id: workspaceId, name: "Nowhere",
    template: "daily_brief", params: { sources: [{ step: "octryx", source: "octryx" }], post: { target: "no-such-place" } } });
  expect([unknown.status, unknown.json?.detail?.code]).toEqual([422, "post_target_unknown"]);
  const unseen = await author.call("PUT", `/api/v1/team-flows/${builtId}/draft`, { blocks: [
    { kind: "gather", source: "jsm", query: {} }, { kind: "compose", instruction: "The customer requests." },
    { kind: "post", target: ownTarget }] });
  expect(unseen.status).toBe(422);
  expect(unseen.json?.detail?.report?.errors?.map((error) => error.code)).toContain("flow_post_needs_approval");
}

// Posting to a teammate's channel is not the author's to publish: the author's Publish asks for a review, and an admin
// of the flow's Workspace other than the author publishes it.
export async function postFourEyes(page, { workspaceId, flowName, flowId, wsadmin, reviewer }) {
  await openFlows(page, workspaceId);
  const { editor } = await openEditor(page, flowName);
  const post = await addBlock(editor, "Post the brief");
  await post.getByLabel("Post to").selectOption({ label: TEAMMATE_CHANNEL.name });
  await editor.getByRole("button", { name: "Publish" }).click();
  await expect(editor.getByRole("status")).toContainText("Waiting for a second admin to review it");
  await shot(page, "09-post-awaiting-review");
  const key = (await wsadmin.ok("GET", `/api/v1/team-flows/${flowId}`)).flow.workflow_key;
  const listed = (await reviewer.ok("GET", `/api/v1/flows?project_id=${workspaceId}`)).items;
  const definition = await reviewer.ok("GET", `/api/v1/flows/${listed.find((item) => item.key === key).id}`);
  const draft = definition.versions.find((version) => version.status === "draft");
  // The Workflows publish route takes the flow's Workspace admins too (the editor's Publish does the same).
  expect((await wsadmin.call("POST", `/api/v1/flows/versions/${draft.id}/publish`, {})).status).toBe(200);
  const published = await wsadmin.ok("GET", `/api/v1/team-flows/${flowId}/editor`);
  expect(published.blocks.map((block) => block.kind)).toContain("post");
}
