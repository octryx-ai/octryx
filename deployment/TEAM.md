# Using a team Workspace

This guide covers one self-hosted Community instance. Start with an evaluation Workspace and data approved for testing. Administrators can follow the [installation and recovery guide](RECOVERY.md).

## Your first answer

1. After installation, open the local setup URL printed by the installer. Enter the one-time code,
   set the administrator password and sign in as **admin** if prompted. Open **Setup** in the header.
2. Choose **Open Workspaces** → **Create workspace**, enter the team name and select **Continue setup**.
   Check that the header shows your new workspace. A private workspace does not count as a team.
3. Check the model step. If it is open, check **Providers** and **Default & fallback**.
   If a workspace has no approved chat model, review **Workspace models** and its data classification.
   Ask the administrator for an approved model. Keep the workspace's data protections in place.
   If no server runner is available, open a terminal in the checkout, run
   `docker compose -p team ps -a` and check the runner and runner gateway. For the standard
   local installation, start a missing runner with `docker compose -p team up -d --build runner`
   and choose **Check again**. If policy restricts server runs, use an approved device in
   the chat message settings when permitted.
4. Choose **Start a chat** and use the built-in Assistant. For a first check, paste the following
   excerpt from the [recovery guide](RECOVERY.md) together with the question.

   > Keep the old images and configuration available for recovery.
   > Which two things should I retain for recovery according to this sentence?

   Check that the reply names both the old images and the configuration. Reload and open the
   conversation again. The guide checks settings. Only a reply confirms that the provider works.
5. To connect the workspace itself, open **Work** → **Flows** → **Sources** and choose **Connect**
   next to **Octryx**. Reload and check for **Connected**. This gives flows a source without an
   external account. It does not index external documents or grant access to other workspaces.

If the provider rejects the first request, check its key, exact model ID and quota. For a local
server, check that the gateway can reach the API base URL from Docker. On Docker Desktop the
host is usually `host.docker.internal`. Use the address for your runtime. Do not paste keys or
setup codes into the chat. If the expected team is missing, ask its administrator for access.

## Open the right Workspace

1. Sign in at `/chat/login`. The first administrator signs in as **admin**. English is the initial language. Choose Deutsch on the sign-in page or change **Language** in the account menu.
2. Use the Workspace selector in the header. Check its name before uploading a file or starting work. Use **All areas** to find sections outside the header.
3. For team flows, select a shared Workspace. If none appears, ask for access. An administrator can open **Workspaces**, choose **Create workspace**, enter a name and select **Open the workspace**. **View details** opens the administration panel.

Workspace membership and access to individual sources both matter. A missing area or result can reflect permissions. Check the same action as a member and as a reader before changing a role.

## Check the first document

Start with a short text or Markdown document containing a distinctive phrase. For PDF, HTML and Office files, first confirm that the operator configured document conversion.

1. In **Knowledge**, choose **Upload document**. Check the selected source and revision under **Documents**.
2. Wait for indexing. An upload receipt or a parsing state only confirms that processing has started.
3. Open **Search**, enter the phrase, open the result and compare it with the original passage. Check the page or section when available. Repeat with a user allowed to read the source.
4. In **Chat**, ask what changed, why it changed and which evidence supports each statement. Open the cited passages and compare their dates. A planned fix, an observed workaround and a verified result are different facts.

For repeatable imports, use the [document upload command](../clients/octryx-claude/README.md#upload-an-original-document). Reuse the source key for a revision of the same document. Identical bytes under that key reuse the revision. Different source keys can produce separate results.

## Run and review work

Start with the [read-only flow walkthrough](../frontend/chat/help/setup/workspace.md). Keep the schedule paused during evaluation. Confirm that the last run finishes and that it uses the expected Workspace. A read-only run does not exercise model access. Test that separately in Chat.

- **Work → Intake** previews records from a configured connection. Review the sample and permissions before activation. A read-only feed needs no write-back.
- **Work → Work items** shows the work. Open **Plans** to check the proposed changes, affected repositories and reviewers. Check every required unit against the current plan.
- **Work → Runs** shows progress and available actions. Continue a paused run only after resolving its hold. An aborted run is terminal. Before starting a replacement, check which external actions already happened.
- In **Coding**, use the [code map](../frontend/chat/help/coding/map.md) to select both producer and consumer repositories. Confirm the indexed revisions. Check unresolved references and run the proposed tests. An empty impact list does not guarantee an unaffected system.

A plan review, a pull request review and verification in the target environment answer different questions. Check the current head, deployed artifact and a dated independent measurement before reporting an operational effect.

## When something is missing

| Symptom | First check |
|---|---|
| No team flow available | Select an active shared Workspace and verify membership. |
| File accepted but no search result | Check conversion, indexing, source permissions and the active revision. Try a distinctive phrase from a readable page. |
| A citation does not support the answer | Open the cited revision. Ask for the specific passage or leave the conclusion open. |
| Local agent works but a server job waits | Check the allowed runtime and runner availability. The server runner uses Codex. A local Claude Code session requires a connected device. |
| Intake disappeared after an upgrade | Check the package version on the API and workers, then the connection and read grant. Preview again before enabling. |
| A deployment looks current but evidence is old | Compare the artifact digest and observation time. Keep the outcome unverified until the evidence is current. |

See the [operator checks](RECOVERY.md#operator-checks) for service failures and the [Connector SDK](../backend/connector-sdk/README.md) for optional integrations.

### Checking source coverage and runner registrations

- Compare a Git sync with its selected revision. When files are omitted, the repository summary includes
  `file_limits`. Check `path_filter` against your include and exclude rules, `protected` against scanner
  policy, and `over_limit` against `max_file_bytes`. Counts omit paths and contents. Review the source
  before adjusting limits. Do not disable scanning to obtain a higher count.
- If a connector cannot determine an item's audience, sync withdraws the previous searchable copy and
  reports an unresolved audience. Check the upstream permissions and retry. Treat workspace-wide items
  as visible to every reader of that workspace. Verify access with both allowed and denied accounts.
- PDF search groups identical bytes within the reader's authorized scope and filters. It prefers a complete
  Docling representation, then span coverage within a parser. Direct references remain intact. A vector
  search requires complete embeddings before a copy can displace another.
- In the API environment, run `python -m app.services.devices.runner_maintenance` for a count.
  The command audits its cross-workspace history check even in preview mode.
  Only active, unpaused server registrations older than one day with no recent heartbeat, no reachable
  connection and no job history qualify. Check the pool before using `--apply` during maintenance.
  This pauses eligible registrations and records the action. Resume them through device management.
  Pausing does not revoke credentials. Investigate any suspected credential exposure separately.

## Optional document tools

See [Office SDK and isolated rendering](../backend/office-sdk/README.md) for the optional Compose overlays.
