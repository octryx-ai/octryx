import { createHash } from "node:crypto";
import { writeFileSync } from "node:fs";

import { expect, test } from "@playwright/test";

import { password as adminPassword, username as adminName } from "./helpers.mjs";
import { bindChannel, connectTeamsBot, teamsRequests } from "./support/nocode-post.mjs";
import { apiAs, connectJira, createPeople, createWorkspace, signIn } from "./support/nocode-setup.mjs";
import { approveWaiting, expectNoDefinitionText, flowRow, openFlows, shot } from "./support/nocode-ui.mjs";
import { sendMail } from "./support/smtp-send.mjs";
import { bindSource, lastTrigger, mailboxPlugin, makeFlow, setWhen } from "./support/trigger-setup.mjs";

// WP-MAIL acceptance: a mail to the shared mailbox starts the team's triage flow, which reads the mailbox, writes a
// brief, waits for its author and posts to Teams; the same mail again starts nothing.
//   The stack (the harness's MAIL=1): GreenMail as the mail server, the mail bridge (the plugin's companion image)
//   over TLS with the harness's test CA, which Octryx trusts, the Teams and Jira mocks, the scripted model.
//   1. The Workspace admin switches the plugin on, issues its event secret (written into the bridge's secret file,
//      as an operator would) and connects the "Shared mailbox" source.
//   2. The author's flow reads the mailbox, writes a brief, asks, and posts; its When is "A mail arrives".
//   3. A customer's mail arrives over SMTP; the bridge pushes it, the flow starts once, its author approves, Teams
//      gets one post naming the mail's subject, never the sender's name.
//   4. The same mail delivered again (same Message-ID) is a duplicate: no second start.
//   5. Without the push (WP-TRIG T3): a second flow of the author starts when the inbox source shows a new item. The
//      platform polls the bound source as the flow's author every poll_minutes (set to 5, the minimum); its first read
//      is a baseline, so mail already there starts nothing. PENDING (skipped by name) while T3 is not in the ref.

const BASE = process.env.OCTRYX_E2E_BASE_URL ?? "http://127.0.0.1:8000";
const NONCE = Date.now().toString(36);
const PLUGIN = "octryx.mail-inbox";
const SOURCE = `plugin:${PLUGIN}:inbox`;
const MAIL = `plugin:${PLUGIN}:mail.received`;
// A channel of its own per run: a Teams channel takes one Workspace's briefs.
const OWN_CHANNEL = { id: `19:mail-${NONCE}@thread.tacv2`, name: `mail-${NONCE}` };
const [SMTP_HOST, SMTP_PORT] = (process.env.OCTRYX_E2E_SMTP ?? "127.0.0.1:18666").split(":");
test.describe.configure({ retries: 0 });
test.setTimeout(900_000);

const mailId = (messageId) => `mail-${createHash("sha256").update(messageId).digest("hex").slice(0, 24)}`;
const runsOf = async (person, workspaceId, flowId) =>
  (await person.ok("GET", `/api/v1/team-flows?workspace_id=${workspaceId}`)).flows.find((flow) => flow.id === flowId).runs;

test("a customer's mail starts the triage flow once, which posts its brief after approval", async ({ browser }) => {
  const teams = { url: process.env.OCTRYX_E2E_TEAMS_URL, local: null };
  const admin = await apiAs(BASE, adminName, adminPassword);
  const me = await admin.ok("GET", "/api/v1/auth/me");
  const people = await createPeople(admin, `m${NONCE}`);
  const workspaceId = await createWorkspace(admin, `Mailbox ${NONCE}`, people, me.id);
  await connectJira(admin, workspaceId, process.env.OCTRYX_E2E_JIRA_URL);
  const channelId = await connectTeamsBot(admin, workspaceId, people, `m${NONCE}`);
  const as = {};
  for (const key of ["author", "wsadmin"]) as[key] = await apiAs(BASE, people[key].username, people[key].password);
  try {
    await test.step("the Workspace admin switches the mailbox on and connects it", async () => {
      const plugin = await mailboxPlugin(as.wsadmin, workspaceId, PLUGIN);
      writeFileSync(process.env.OCTRYX_E2E_MAIL_SECRETS, JSON.stringify({
        imap_password: "support-pw", install_id: plugin.installId, event_secret: plugin.secret,
        mcp_tokens: plugin.mcpToken ? [plugin.mcpToken] : [] }));
      expect(plugin.mcpToken, "the activation's MCP token is shown once (the bridge reads only with it)").toBeTruthy();
      await bindSource(as.wsadmin, workspaceId, "octryx");
      await bindSource(as.wsadmin, workspaceId, SOURCE);
      await bindChannel({ base: BASE, channelId, teams, sender: "author", channel: OWN_CHANNEL, nonce: `m${NONCE}` });
    });

    const ownTarget = (await as.author.ok("GET", `/api/v1/team-flows/post-targets?workspace_id=${workspaceId}`)).targets
      .find((target) => target.name === OWN_CHANNEL.name).id;
    const flow = await makeFlow(as.author, workspaceId, "Mail triage", [
      { kind: "gather", source: SOURCE, query: { since: "-24h" } },
      { kind: "compose", instruction: "What the customer writes about and who should answer." },
      { kind: "approval", question: "Post this?" }, { kind: "post", target: ownTarget }]);
    expect((await setWhen(as.author, flow, [{ type: MAIL }])).status).toBe(200);

    const messageId = `<${NONCE}.printer@acme.example>`;
    const subject = `Printer on floor 3 is down (${NONCE})`;
    const posts = (await teamsRequests(teams)).filter((entry) => entry.kind === "thread").length;
    await test.step("a customer's mail arrives and starts the flow once; Teams gets its brief after approval", async () => {
      await sendMail({ host: SMTP_HOST, port: Number(SMTP_PORT), from: '"Erika Muster" <erika.muster@acme.example>',
        to: "support@octryx.test", subject, messageId });
      const started = await lastTrigger(as.author, workspaceId, flow, (last) => last.state === "started",
        "the mail started the flow");
      expect([started.last_trigger.type, started.last_trigger.title]).toEqual([MAIL, subject]);
      await expect.poll(async () => (await runsOf(as.author, workspaceId, flow))[0]?.status,
        { message: "the run waits for its author", timeout: 60_000 }).toBe("waiting");
      const author = await signIn(browser, BASE, people.author);
      await openFlows(author, workspaceId);
      await expect(flowRow(author, "Mail triage").getByTestId("work-flows-trigger"))
        .toHaveText(`Started by a change (${subject})`);
      await expectNoDefinitionText(author, "mail flow row");
      await shot(author, "m01-started-by-mail");
      await approveWaiting(author, workspaceId, "Mail triage", [mailId(messageId)], "m02");
      const threads = (await teamsRequests(teams)).filter((entry) => entry.kind === "thread").slice(posts);
      expect(threads.map((entry) => entry.channel), "exactly one post").toEqual([OWN_CHANNEL.id]);
      expect(threads[0].text).toContain(subject);
      expect(threads[0].text).not.toMatch(/Erika|Muster/);
      await author.context().close();
    });

    await test.step("the same mail delivered again starts nothing", async () => {
      await sendMail({ host: SMTP_HOST, port: Number(SMTP_PORT), from: "erika.muster@acme.example",
        to: "support@octryx.test", subject, messageId });
      await new Promise((done) => setTimeout(done, 15_000));
      expect(await runsOf(as.author, workspaceId, flow), "one run for one mail").toHaveLength(1);
    });
    await test.step("a new mail in the polled inbox starts a flow (T3), the mail already there does not", async () => {
      const types = (await as.author.ok("GET", `/api/v1/team-flows/when-types?workspace_id=${workspaceId}`)).types;
      if (!types.some((item) => item.type === "source.item_new")) {
        test.info().annotations.push({ type: "pending", description: "T3 source change detection is not in this ref" });
        return;
      }
      await admin.ok("PUT", `/api/v1/team-flows/settings?workspace_id=${workspaceId}`, { poll_minutes: 5 });
      const polled = await makeFlow(as.author, workspaceId, "Inbox watch", [
        { kind: "gather", source: SOURCE, query: { since: "-24h" } },
        { kind: "compose", instruction: "What arrived in the shared mailbox." }, { kind: "approval", question: "Use it?" }]);
      expect((await setWhen(as.author, polled, [{ type: "source.item_new", source: SOURCE }])).status).toBe(200);
      // The first read is the baseline (the mails of steps 3 and 4 are already there); the dispatcher looks every 60 s.
      await new Promise((done) => setTimeout(done, 90_000));
      expect(await runsOf(as.author, workspaceId, polled), "the mail already in the inbox starts nothing").toHaveLength(0);
      const newSubject = `Invoice copy please (${NONCE})`;
      await sendMail({ host: SMTP_HOST, port: Number(SMTP_PORT), from: "billing@acme.example", to: "support@octryx.test",
        subject: newSubject, messageId: `<${NONCE}.invoice@acme.example>` });
      let flowRowNow = null;
      await expect.poll(async () => {
        flowRowNow = (await as.author.ok("GET", `/api/v1/team-flows?workspace_id=${workspaceId}`)).flows
          .find((item) => item.id === polled);
        return flowRowNow?.last_trigger?.state;
      }, { message: "the polled inbox started the flow", timeout: 420_000, intervals: [15_000] }).toBe("started");
      expect([flowRowNow.last_trigger.type, flowRowNow.last_trigger.title]).toEqual(["source.item_new", newSubject]);
      expect(await runsOf(as.author, workspaceId, polled), "one start for one new item").toHaveLength(1);
    });
  } finally {
    await Promise.all([admin.dispose(), ...Object.values(as).map((api) => api.dispose())]);
  }
});
