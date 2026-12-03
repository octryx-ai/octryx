// The trigger acceptance's outside world, each through the route a real sender uses: the service desk's intake and
// its sync, an issue moved in the Jira mock, a signed CI webhook, a plugin's signed event, and flows made through the
// team-flows API by their author.
import { createHmac } from "node:crypto";

import { expect } from "@playwright/test";

import { JIRA_PROJECT } from "./jira-mock.mjs";

const FLOWS = "/api/v1/team-flows";
const SCHEDULE = { cron: "0 8 * * mon-fri", timezone: "Europe/Zurich" };

// What Work › Flows › Sources does when the Workspace admin connects a source.
export async function bindSource(wsadmin, workspaceId, source, settings = {}) {
  await wsadmin.ok("PUT", `${FLOWS}/sources?workspace_id=${workspaceId}`, { source, bound: true, settings });
}

// The Workspace's Jira intake of the service desk project: drafted, previewed, enabled (its first sync imports the
// issues as one burst that starts nothing).
export async function enableDeskIntake(admin, workspaceId) {
  const base = `/api/v1/secure-work/workspaces/${workspaceId}/intake`;
  const draft = await admin.ok("POST", base, {
    source_type: "jira", name: "Service desk", connection_id: "default", what: { project_keys: [JIRA_PROJECT] },
    schedule: { preset: "every_15_min" }, how: { automation_mode: "needs_review" },
  });
  await admin.ok("POST", `${base}/${draft.id}/preview`);
  const enabled = await admin.ok("POST", `${base}/${draft.id}/enable`);
  expect(enabled.first_run?.sync_run?.status, JSON.stringify(enabled.first_run).slice(0, 400)).toBe("completed");
  return { sync: () => admin.ok("POST", `${base}/${draft.id}/sync`) };
}

// Someone moves the issue in Jira; the next sync brings the change in.
export async function moveIssue(jiraUrl, key, status) {
  const moved = await fetch(`${jiraUrl}/__mock/issues/${key}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status }) });
  expect(moved.status, `the Jira mock moved ${key}`).toBe(200);
}

const signature = (secret, stamp, body) =>
  `sha256=${createHmac("sha256", secret).update(`${stamp}.${body}`).digest("hex")}`;

// A webhook of the Workspace (Admin › Webhooks does the same call): its secret is shown once, here.
export async function createWebhook(admin, workspaceId, sourceType, name) {
  const hook = await admin.ok("POST", "/api/v1/webhooks", { project_id: workspaceId, name, source_type: sourceType });
  expect(hook.secret, "the webhook's secret is shown once").toBeTruthy();
  return { id: hook.id, secret: hook.secret };
}

export async function sendWebhook(base, hook, payload, headers = {}, secret = hook.secret) {
  const body = JSON.stringify(payload);
  const stamp = String(Math.floor(Date.now() / 1000));
  return fetch(`${base}/api/v1/webhooks/${hook.id}/trigger`, { method: "POST", body, headers: {
    "Content-Type": "application/json", "X-Webhook-Timestamp": stamp,
    "X-Webhook-Signature": signature(secret, stamp, body), ...headers } });
}

// A GitHub Actions run that completed with a failure, as GitHub delivers it.
export const failedBuild = (nonce) => ({
  action: "completed", repository: { full_name: "acme/checkout" },
  workflow_run: { id: Number.parseInt(nonce, 36), name: "CI", conclusion: "failure", head_branch: "main",
    head_sha: `${nonce}`.padEnd(40, "0").slice(0, 40) },
});

// The Workspace admin switches the plugin on and issues its event secret (the plugin's panel, shown once). The
// activation's MCP token (WP-MCPCRED) is shown once in the same answer.
export async function mailboxPlugin(wsadmin, workspaceId, plugin) {
  const install = await wsadmin.ok("POST", `/api/v1/plugins/available/${plugin}/activate`, { workspace_id: workspaceId });
  const installId = install.id ?? install.install_id;
  const issued = await wsadmin.ok("POST", `/api/v1/plugin-events/${installId}/secret`);
  return { installId, secret: issued.event_secret, mcpToken: install.mcp_token ?? null };
}

export async function sendPluginEvent(base, plugin, event, secret = plugin.secret) {
  const body = JSON.stringify(event);
  const stamp = String(Math.floor(Date.now() / 1000));
  return fetch(`${base}/api/v1/plugin-events/${plugin.installId}`, { method: "POST", body, headers: {
    "Content-Type": "application/json", "X-Octryx-Timestamp": stamp, "X-Octryx-Signature": signature(secret, stamp, body) } });
}

// A flow made by its author: the preset, its blocks replaced and published (what the editor's Publish sends).
// With a When, it is set on the plain flow first: the built-in source "trigger" is accepted only for a flow that has one.
export async function makeFlow(author, workspaceId, name, blocks, when = null) {
  const made = await author.ok("POST", FLOWS, { workspace_id: workspaceId, name, template: "daily_brief",
    schedule: SCHEDULE, params: { sources: [{ step: "octryx", source: "octryx" }] } });
  const flowId = (made.flow ?? made).id;
  if (when) await author.ok("PUT", `${FLOWS}/${flowId}/when`, { when });
  await author.ok("PUT", `${FLOWS}/${flowId}/draft`, { blocks });
  await author.ok("POST", `${FLOWS}/${flowId}/publish`, {});
  return flowId;
}

export const setWhen = (person, flowId, when) => person.call("PUT", `${FLOWS}/${flowId}/when`, { when });

// The flow as its list shows it, once its last trigger is what the step waits for.
export async function lastTrigger(person, workspaceId, flowId, wanted, message) {
  let flow = null;
  await expect.poll(async () => {
    flow = (await person.ok("GET", `${FLOWS}?workspace_id=${workspaceId}`)).flows.find((item) => item.id === flowId);
    return flow?.last_trigger ? wanted(flow.last_trigger) : false;
  }, { message, timeout: 60_000, intervals: [500, 1_000, 2_000] }).toBe(true);
  return flow;
}
