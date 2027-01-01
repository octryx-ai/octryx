# Changelog

## 0.0.4-alpha (2027-01-01)

### Upgrade notes

- Office authoring is now optional. To keep document editing and template management, enable the
  [Office SDK](backend/office-sdk/README.md). PDF and PNG conversion require a separate renderer.
  Core uploads and Knowledge ingestion remain available without Office.

- Upgrade the runner image and its deployment configuration together. The default image user is now 10001
  for the split launcher. For single-container runners use the explicit bootstrap user and capabilities from
  the supplied Compose or Helm configuration. See [runner isolation](docker/runner/README.md).
- Rebuild standalone provider wheels and the web bundle for the same installed connector selection. Keep the
  distribution notices. Check source settings and access after reinstalling each provider.
- Before upgrading, rehearse [recovery](deployment/RECOVERY.md) with the previous images and an isolated copy
  of the database. Verify migration a0037delivery_description before reopening writes. Restore the matched
  data snapshot and old images together if the upgrade fails.
- Knowledge phases now stop before Claude starts when any named knowledge tool is missing or denied.
  Check the effective device permissions and tool list before retrying.

### Changes

- A device turn asking for a model outside the Workspace's list is now refused by default. To run it on the
  nearest listed model instead, a Workspace admin sets Model not in the list to Nearest listed model. The
  thread's details then name both models. Before this change, choosing Nearest was not stored because it was the
  default, so Workspaces relying on it must choose it again.

- CI watches now require a real result. Missing GitHub Actions access keeps the run waiting and retries
  automatically. For repositories without CI, add a separate `ci.absent` exit to the watch. It becomes
  eligible after ten minutes only when a successful repository query returns an empty build list.
  Existing watches without this exit no longer advance on an empty response.

- Scope taxonomy and ontology to the active term, separating text mentions from matching structured labels
  and directly connected entities. The optional graph schema query preserves the workspace view when empty.

- Group literal graph matches by connector with title filtering, paged previews and highlighted citations.
  Switch to Network to inspect individual edges.

- Explore derives a taxonomy of visible source formats and entity classes and an ontology of observed
  relationship patterns. Each pattern can be inspected with a cited example from the workspace.

- Explore searches older relationship batches and includes cited text mentions across current, readable sources.
  Browse all matching sources in pages without inferring identities from names.

- Explore lists descriptive relationships by default. Select Only changes to restrict results to version changes.

- Set `OCTRYX_BITBUCKET_DC_OIDC_REST=true` on the API to read linked Data Center repositories
  at a single commit through REST when no repository Git token is configured. Set
  `OCTRYX_BITBUCKET_DC_GITLEAKS` to an absolute Gitleaks 8.30.1 executable path to filter sensitive
  filenames, assignments and scanner findings. A failed scan stops the pass.

- The Helm chart can run Docling Serve 1.43.0 on demand. A separate worker consumes the durable parse queue.
  KEDA scales the worker and its Unix-socket sandbox to zero when no conversions remain.
- `octryx-claude knowledge upload` sends the original file to the Knowledge API and checks the upload receipt.
  Repeat uploads report the existing revision state. Multipart admission recognizes scoped API keys in the Bearer header as well as X-API-Key.
- PDF citations include continued paragraphs and avoid bridging omitted index pages. Tables with
  missing structure retain available cell or child text.
- Knowledge retrieval preserves exact Jira, ServiceNow incident and change keys through lexical recall and hybrid ranking.
- The Helm chart can use an existing model gateway and run the server launcher and agent as separate non-root users.
- The launcher package version follows the product version. Standalone wheels include the code map and pet subpackages.

## 0.0.3-alpha (2026-12-03)

### Upgrade notes

- **API keys are held to their scopes.** Every route that accepts an `X-API-Key` names the scope it needs; a key
  without it gets `403` with `{"state": "denied", "code": "scope_missing", "required_scope": …}`. The broad scopes
  still cover their kind: `read` every `…:read` scope, `write` every other one, `admin` everything. Some routes take no
  key at all: devices, phones, approvals, sign-in and key management. A key bound to a Workspace sees nothing of any
  other Workspace. A new key names at least one scope. Existing keys are not changed: check the scopes of the keys
  your scripts use, and issue a new key where one is missing (a key without scopes only says who it is).
- **The API reference needs a sign-in.** `/docs`, `/redoc` and `/openapi.json` are gone; the reference is at
  `/api/v1/docs` and `/api/v1/openapi.json` for signed-in users and API keys.
- **Data classification default:** when neither the environment nor an admin sets it, the API now reports
  `source: "preset"` with `env_value: null` and a new `preset_in_effect`; `env_in_effect` is true only when the value
  really comes from the environment.

- **Rule proposals moved to Coding rules.** The PR review bot's rule proposals, their routes
  (`/api/v1/workspaces/{id}/pr-review-bot/rule-proposals…`) and the "Rule proposals" card are gone; proposals now
  wait under Work › Coding rules › Lessons and checks. Removed with the old memory lessons: the Workspace
  memory settings `session_lessons` and `confirm_roles`, the route `POST …/knowledge/memory/{id}/reject`, the gateway
  route `POST /sessions/lessons`, the launcher command `octryx-claude context-manager lessons`, and the server setting
  `check_proposals_stub`. Proposals and memory lessons from 0.0.2 are not carried over.
- **Who approves conventions and agent checks** is a Workspace setting, `approver_permission`: `workspace_owner`
  (default, the Workspace owner only) or `workspace_admin` (owners and admins). A platform admin approves only where
  they own the Workspace, unless the setting admits admins. Where admins approved before, the owner chooses "Owners
  and admins" under Lessons and checks › Approvers.
- **Linking a team to a Workspace** now needs a team owner or admin who is also an approver of that Workspace (by
  default its owner; audited `team.workspace_linked`).
- **Worker delegation is removed; child sessions replace it.** The routes `/api/v1/workers/{id}/delegations…` (list,
  create, respond, complete) are gone, and migration `a0027worker_delegations_dropped` deletes the table and its data.
  The coordinator status reports the mode `child_sessions` instead of `worker_delegation`, without
  `delegated_session_ids` and `delegation_ids`.
- **Webhooks:** a webhook's hourly limit also counts the flow starts from its calls. Plugin events arrive at
  `POST /api/v1/plugin-events/{install_id}` (signed, no API key); let it through a proxy in front of Octryx.
  `PUT /api/v1/team-flows/settings` also takes `poll_minutes`, answers with the changed keys only and is audited
  `flow_settings.changed`.
- **Codex code mode on the gateway:** a Responses request that carries tools in an `additional_tools` input item is
  refused (`400`, `responses_additional_tools_unsupported`); run company models without Codex code mode.
- **Launcher:** the editor integration needs `claude-agent-sdk>=0.1.5`; update the launcher on developer machines.
- **Plugin MCP servers need a token per Workspace.** An image plugin's MCP servers are now called with the token of
  the Workspace that switched the plugin on (see Added). A Workspace where such a plugin was already on before the
  upgrade has no token: its calls to the plugin's tools are refused (`mcp_credential_missing`) until a Workspace
  admin issues one on the plugin's detail and puts it into the companion service.
- **Deleting a user with the admin tool deactivates the account**, as `DELETE /api/v1/users/{id}` already did; the
  tool answers `deactivated`. Before, it tried a hard delete, which failed for every user with any history.

### Added

- **Agent checks.** Rules in words, versioned and kept per Workspace or per team, approved under four eyes (the author
  or an editor of a version never approves it). The PR review bot runs every matching check on a pull request after
  its review and reports each as its own status (`octryx/check/<key>`, team checks
  `octryx/check/team/<team>/<key>`): `warning` (default) keeps the status green, `blocking` fails it. Without a review
  model or a readable diff a check reports `error` "Not checked", never a pass. A Workspace approver can switch a team
  check off for that Workspace only. Name up to 120 characters, rule up to 1,000, scope up to 50 repository or path
  entries (empty: everything). Routes `/api/v1/workspaces/{id}/agent-checks` and `/api/v1/teams/{id}/agent-checks`;
  migrations `a0025agent_checks` and `a0026team_agent_checks`.
- **Conventions learned from corrections.** A correction seen twice, `@octryx ignore [reason]` on a review bot finding
  (at once), or a reverted pull request becomes a proposed convention: one line of team rules (up to 500 characters)
  under Work › Coding rules › Lessons and checks. An approver of the Workspace (`approver_permission`, by default its
  owner) who neither made, changed nor caused it approves it; switched on, it joins the code style rules of its
  repository or Workspace, so agents and the reviewer get it. An approver can also have it drafted as a check. Routes
  `/api/v1/workspaces/{id}/check-proposals`. Lessons and checks › Approvers shows who approves; only the current
  approvers change it. The other settings (threshold, sources) change through
  `PUT /api/v1/workspaces/{id}/check-proposals/settings` (a Workspace owner or admin; audited
  `check_proposal.settings_changed`).
- **Lessons from a session.** "Propose lessons from this session" (chat header › Lessons) reads the session in one
  governed model call and proposes up to 3 Workspace-wide lessons of up to 300 characters to the same queue (a draft
  containing a secret is dropped). For approvers on their own session, 3 requests per session a day
  (`POST /api/v1/workspaces/{id}/check-proposals/from-session/{session}`). Tool calls the Workspace policy refused are
  recorded as corrections when a session ends (up to 50).
- **Child sessions.** An agent can start parallel child sessions with the tool `start_child_sessions`: one task each,
  on a server runner of its own with the governed profile. Up to 8 tasks per call (title up to 120 characters, prompt
  up to 8,000); 3 run at once per Workspace by default (`children.max_parallel`, 1 to 10), the others wait in a queue.
  A child sees nothing of its parent and cannot start children. A person approves each start unless the turn runs
  without confirmations; a Workspace approval rule naming the tool still asks.
  - **Reports back:** when all of a session's children have ended, their reports go to the parent as one message from
    the platform and the parent continues; the agent can read them any time with `child_sessions_status`.
  - **Budgets, totals, cancel, read-only:** under Admin › Workspaces › Rules & monitoring › Rules (Child sessions) a
    Workspace admin sets how many run at once (default 3, at most 10), how many one session may start in all
    (`max_total`, default 24) and a default and maximum budget per child; once a child's budget is used up, the gateway
    refuses its further model calls. A read-only child changes nothing: Claude Code runs in plan mode, and a Codex
    child is held in plan mode by the platform's hooks (on a server runner the hooks alone, since Codex's own sandbox
    does not run in the runner's container; elsewhere also Codex's read-only sandbox).
    "Cancel all" in the chat panel, `cancel_child_sessions`, or stopping the parent cancels them.
  - **Panel:** above the messages of a session that started children, a panel shows each child's state, cost against
    its budget and report.
  - **Path-scoped children:** `start_child_sessions` takes `paths` per task (up to 20 glob patterns relative to the
    work folder, a folder as `folder/*`; not together with `read_only`). Such a child changes only matching files,
    symlinks resolved, on both engines and in every permission mode; its shell only reads and runs the Workspace's
    tests, and a tool the scope check cannot classify is refused. The shell check is a guard, not a sandbox: a test
    command runs the repository's own code.
  - **Restricted Codex turns** (plan, read-only and path-scoped children) run without a terminal and with stdin
    closed: nothing can be typed into a running process, and the driver declines any request to write to one.
- **Octryx in your editor.** `octryx acp` serves Claude Code, governed like `octryx claude`, to editors that speak the
  Agent Client Protocol v1 (Zed, JetBrains IDEs, Neovim); `--engine codex` serves Codex instead (`--model` picks a
  Workspace alias; `auto` means `governed`). Sign in once with `octryx login`. Octryx's rules decide every tool call
  first; where the engine would ask, the editor offers Allow or Reject once. An editor can reopen an earlier
  session, also after a restart: the conversation is shown again and continues, after the same checks as a new
  session. Not yet: images and audio, the editor's file system, terminal and MCP servers, and answering four-eyes
  approvals.

- **Outcome on the Epic and Workspace pages.** Work › Epics shows each Epic's delivery outcome over the last 90 days,
  and below it the same for the whole Workspace, with a row per Epic. It shows merged changes, first pass rate, review
  rounds (1/2/3/4+, and merges without review), lead time from Work item to merge, reverts, first-check green rate,
  and model cost per merged change as two numbers: API dollars and seat use at list price. The numbers are summed
  only from the dated facts. `GET /api/v1/secure-work/outcomes?project_id=…&days=…` answers only for members of the
  Workspace.
- **Person names and places in content handling (opt-in).** Two new kinds, person names and places and addresses, are
  found by named-entity recognition (Presidio with a spaCy model per language). They are off until both the instance and
  the Workspace opt in. The instance sets `OCTRYX_NER_LANGUAGES` (`de`, `en` or `de,en`) and loads those models at
  startup (measured: about 350 MB more per API process with the German model). A Workspace admin then chooses its
  languages and an action per kind. They act on platform model calls and model replies. They do not act on the
  coding-agent gateway (a request there is mostly code). A text too long or too slow to check is withheld or refused,
  never passed unread. On Agents › Policy, a Workspace admin ticks the languages (only the models the instance loaded
  are offered; without any, the two kinds are not listed) and then sets the kinds' actions; the cost per language is
  said there.
- **A token per Workspace for a plugin's MCP servers.** Switching on an image plugin that brings MCP servers issues
  that Workspace's token, shown once in the answer and on the plugin's detail (**MCP access token**). Octryx sends it
  as `Authorization: Bearer …` only on that Workspace's calls, each over its own connection, so a companion service
  (for example a mailbox bridge) can answer each Workspace with its own data. `POST
  /api/v1/plugins/available/{plugin}/mcp-token` replaces it and the old one stops at once. Switching the plugin off
  deletes it. A missing token or one the service refuses ends the call with a named refusal
  (`mcp_credential_missing`, `mcp_credential_refused`), never with empty data. The token never appears in logs,
  errors or audit details.
- **An MCP tool call never holds a turn forever.** A call to an MCP server waits at most
  `OCTRYX_MCP_TOOL_CALL_TIMEOUT_SECONDS` (default 300) and then ends with `mcp_tool_timeout`. A call whose connection
  ends under it fails at once.
- **A flow run's provenance.** Every brief page names who let the brief on and when, and offers the run's
  provenance as one JSON (`GET /api/v1/team-flows/{flow}/runs/{run}/provenance`): the sources read and the item ids
  each returned, the model that wrote the brief and the items it cites, the approval and where it was posted. It is
  built from what the run records (no second log) and holds ids, never the items' text.
- **Who does what (flow block).** After a Read block, a flow can group what it read by person, requester and parent
  (epic or parent ticket; Jira and ServiceNow items now carry their parent): at run time, without a model. The brief
  page shows the names as the source shows them; a post to Teams lists the team's names and only links for the
  requests, never a requester's name.
- **Agents get the team's words.** A run's phase brief lists the Workspace glossary's terms that its Work item or
  phase uses (with definition, synonyms and words to avoid; at most 20 terms or 2,000 characters).
- **Workspace glossary.** A Workspace admin keeps the team's own words under Knowledge › Glossary: a term, what
  it means, its synonyms, words to avoid, and optionally the source kind or status it stands for (audited). Terms
  resolve by a plain normalized lookup, never by a model. A mapping must name a source the Workspace reads, and it is
  used only once that source's items carry the value. Flow generation gets the terms of the description with their
  proven mappings; Spec Studio flags a word the Workspace avoids; every run keeps the glossary it started with.
- **Delivery outcomes, counted when they happen.** A run counts its review rounds, send-backs and its first check
  as they happen. When the run ends, its first check (green or not) is counted once. When its pull request is
  merged (SCM webhook), the merge day gets one increment per Epic and repository: merged, first pass (no send-back),
  merged after 1/2/3/4+ review rounds, lead time from the Work item to the merge, and the model cost as two numbers
  that are never added (API dollars paid, seat use at list price). A revert counts once on the merge's day. A second
  delivery of the same event adds nothing, a pull request a later run adopted is one merge, and a skipped step or the
  platform's own environment gap is no check. A fact that fails never holds up the webhook's own run moves. Deleting a
  Workspace erases its facts, and none are written for it afterwards. A merge reads only the runs of
  its own repository.
- **Dated team facts.** Two tables keep a Workspace's work per person and customer and the outcome of its
  delivered changes as per-day counters, written when the event happens (never computed afterwards). A person is
  kept as the account id its source declares stable (Jira Cloud accountId, ServiceNow sys_id), a customer as its
  organisation id; any name, login or email becomes a Workspace-local pseudonym, so none is stored. The retention
  policies `team_facts` and `outcome_facts` keep them 180 days by default.
- **Team trend facts from Work item changes.** Each Work item event counts once, when the trigger dispatcher marks
  it: a new item as opened (on the day it was made in its system) for its assignee and, for a service desk or another
  outside source, its requester; an assignment as opened for the new assignee; a move into a closed lane (done,
  rejected, cancelled …) as closed with its cycle time; a move into blocked as blocked. Assignees and requesters are
  kept as Workspace pseudonyms; a service desk's agents share their Jira site's key. Deleting an Octryx user erases
  the facts counted under their email, username, display name, sign-in identities and linked accounts (a Jira Cloud
  accountId), and a Workspace admin erases anyone else's with `POST /api/v1/secure-work/outcomes/forget-person`, given
  the identifier their source keeps (for Jira Cloud the accountId); the audit keeps no name.
- **Requests per customer organisation.** The team facts count an outside request under its customer's organisation
  where the source has one: a Jira service desk's Organizations field (found by its field type, mapped like the
  sprint field under Work › Intake) and a ServiceNow record's company. An organisation id is kept as it is; a
  request without an organisation counts under its requester's pseudonym, kept apart as `requester`.
- **Team trends.** Work › Epics shows the Workspace's trends over 12 weeks: new items for the team, load per person
  (items taken on) and requests per customer organisation, a requester marked as one; names are looked up only
  when shown, from the Workspace's recent Work items (`GET /api/v1/secure-work/trends?project_id=…&weeks=…`).
  The flow block **Team trends** puts the last 30 days against the 30 before into the brief and its post: the
  team's opened, closed and blocked items, and each customer whose requests at least doubled or halved (at least
  3 requests). A post names an organisation, never a person; a requester shows only as a short pseudonym. A brief can
  be written from the team trends alone (Team trends, then Write a brief, with no source read); the model then gets
  only what a post may show.
- **Pull request size limit.** A workflow sets `pr_size_limit_lines` (team-delivery, epic-delivery and spec-writing:
  800 changed lines, lockfiles and binary files not counted); a Workspace admin overrides it under Workflow runs on
  devices (0 switches it off; the change is audited). Planning phases are told the limit and split larger work into
  stories up front. A change over it gets no pull request: the run pauses as `pr_too_large`, and a person splits it
  into smaller stories (change the plan) or a Workspace admin opens it as one pull request with a reason (recorded).
- **Flows for teams (Work › Flows).** A flow is a brief the team gets on a schedule: one published workflow and its
  schedule, made, changed and removed together. A Workspace member makes one without code (a Workspace admin can
  limit this to admins: `flows.authors`); its author and the Workspace's admins change, pause or remove it, and others
  run it only when the author allows it.
  - The **daily brief** preset reads 1 to 8 sources, writes one brief and asks "Use this brief?" before it is used;
    the schedule picker writes days, a time and a time zone.
  - The **editor** edits the flow as a line of blocks (read from a source, write a brief, ask before going on; up to
    12 blocks) in a draft beside the running version. A flow that only reads, writes and asks is published by its
    author; any other step needs a second person: an admin of the flow's Workspace other than its author (in the
    editor or in Workflows), or an installation admin. A new flow can also start from an empty line.
  - **Sources:** Jira, Jira Service Management and ServiceNow through the Workspace's connectors, and the built-in
    Octryx source (runs, Work items, Epics, checks, handovers). A Workspace admin connects the sources a Workspace's
    flows may read; every run checks the connection again. Service desk sources and plugin sources count as customer
    content.
  - **Plugin sources:** a plugin declares `contributes.sources` (key, title, MCP server) and answers the MCP tool
    `source_list_items`; Octryx calls it read-only, never the model, and checks every answer against the item contract.
  - **Plugin events:** a plugin declares `contributes.triggers` (type, title, subject kind, fields) and pushes events
    to `POST /api/v1/plugin-events/{install}`, signed with the install's event secret (HMAC-SHA256 over timestamp and
    body, 5-minute window). Only an install active in its Workspace is heard; the event starts that Workspace's flows
    that name `plugin:<plugin id>:<type>` in their When, once per event id, and counts as external content.
  - **Shared mailbox** (`plugins/mail-inbox`): a support or orders address as a flow source (`inbox`) and as a change
    that starts flows (`mail.received`). Its companion service, the mail bridge (`plugins/mail-inbox/bridge`, an image
    you run next to Octryx), reads the mailbox over IMAP or Microsoft Graph and is the only part that holds its
    credentials. An item is the subject, the sender's organization and when the mail arrived: no body, no person's
    name or address. Mail already there when the bridge starts starts no flow. The bridge answers only the Workspace
    activations whose MCP access token is configured in it; every other caller gets 401 and no mail.
  - **Writing the brief** is one gateway model call with no tools over at most 60,000 characters of gathered items; a
    brief that cites no gathered item, or one it was not shown, fails the step. A Workspace admin can cap a flow's
    monthly cost (`budget.max_cost_per_month_usd`); each flow shows this month's cost.
  - **A flow from words:** a person describes the flow and the Workspace's model drafts its line of blocks from the
    connected sources only (at most three model calls, each refusal fed back), naming what no source covers as gaps;
    nothing is made or published until the person makes the flow. `POST /api/v1/team-flows/generate`.
  - **On your own seat:** the company default model through the gateway stays the default. With **Use my own seat**
    (`use_seat: true` on `POST /api/v1/team-flows/generate`) a person drafts on their own subscription on their device
    instead, with no fallback: without a usable seat the answer is `409` `seat_required` with the reason. Admins allow
    or close this in **Models › Defaults › Task models** ("Let people generate flows on their own seat",
    `allow_seat_generation`, on by default); while closed, a request with the seat is `403`
    `seat_generation_not_allowed`.
  - A flow that only reads and writes needs no server runner. A failed read stops the flow visibly instead of writing
    from half the sources. The API is `/api/v1/team-flows`.
  - **Starts on a change:** besides its schedule, a flow's Start names up to 5 kinds of change (When), each with an
    optional source, filters (kind, status, status before, customer, assignee, title contains; each type lists the
    ones it takes) and a quiet window of 0 to 1440 minutes. `GET /api/v1/team-flows/when-types` lists the kinds a
    Workspace can bind, `PUT /api/v1/team-flows/{id}/when` sets them (the flow's author or a Workspace admin; it takes
    effect at once). A matching change starts the flow once, as its author; the row shows the last change it started
    on, or why not, and every decision is audited `flow_trigger.<state>`. Changes are written to an event outbox
    (migration `a0029trigger_events`) and delivered after the commit; a sync with more than 50 changes of one kind
    starts nothing.
  - **Kinds of change:** Work items (created, status changed, assigned, updated); Octryx's own events (a run fails or
    pauses, a pull request opens, a check turns red, a pool session waits an hour, an Epic is done); signed webhooks
    (an alert arrives, a pull request is opened, updated, merged or closed, a CI build passes or fails, a Jira issue
    changes); connector watchers; source watches; plugin events. A Workspace is offered only the kinds it can have.
    A webhook's Action can be a flow.
  - **Loop protection:** at most 5 flows run one after another from one change, and a flow never starts again inside
    its own chain (`trigger_chain_too_deep`). A flow that started 3 times on the same item in 24 hours is paused on the
    next change to it, and its author is told ("Starts on one item per day", `loop_threshold`, 3 to 100). A Workspace
    admin can cap a flow's starts per hour (`max_starts_per_hour`, API only); webhooks and watchers start at most 20
    flows an hour unless set otherwise.
  - **Source watches:** a connected source no Work item sync covers is read for new and changed items every 15
    minutes by default (`poll_minutes`, 5 to 1440), as each flow's author (`source.item_new`, `source.item_changed`;
    migration `a0030source_watches`). The first read records where it stands; a read with more than 50 changes starts
    nothing.
  - **A Start from words:** when a description says when the flow starts, flow generation proposes the When, checked
    like one set by hand, and never sets it: in "A new flow" it shows unticked as "Also start it when: …", and only
    that tick sets it when the flow is made.
- **The session pool on the phone.** A pool page (from More, and a Home tile with the number waiting) lists the
  Workspace's pool entries; "Take over" opens one as your own chat, and a server chat can be put into the pool. A
  phone hands over only into the pool (`phone_pool_only`).
- **Code map facts in the launcher.** The launcher builds a deterministic map of a Python repository (files, symbols,
  resolved callers, test edges, FastAPI routes with their guards), stored on the device. The independent review gets a
  "Code map facts" section from it by default (`review_map_facts`, default `on`): removed route guards, handler calls
  and moved routes, and callers outside the change of a changed signature; a fact never justifies a blocking finding
  on its own. `context_pack_source: map` (default `ast-grep`) also builds the context pack of a run's first writing
  turn from the map. Set them in the launcher's `config.json` or as `OCTRYX_CONTEXT_PACK_SOURCE` /
  `OCTRYX_REVIEW_MAP_FACTS` (`off` turns the review facts off).
- **Workspace integrations.** In **Workspace settings › Access › Integrations** a Workspace admin or owner adds another
  application as an integration: its own member of that one Workspace (never a private one), with the scopes it may
  use, and keys that can be issued, rotated and revoked there. Deleting the integration stops its keys at once. The
  audit log names the integration and the admin who changed it.
- **Invocations.** Another application starts a workflow, an Action or an agent turn with input through
  `POST /api/v1/workspaces/{workspace}/invocations` and gets `202` with the invocation's id at once; it follows it at
  `GET /api/v1/invocations/{id}` (or `…/events/stream` as a stream) through explicit states (`queued`, `running`,
  `needs_approval`, `needs_configuration`, `denied`, `succeeded`, `failed`) to its result. An idempotency key gives
  the same invocation again; an input the Workspace's content handling refuses is `denied` with the reason; a
  workflow may declare its inputs (`inputs` in its definition). An integration can get a signed callback when an
  invocation ends (allowed callback hosts and a callback secret on the integration, retried like outbound webhooks)
  and a daily cost cap. A person invokes only their own Actions (like "Run now"); an integration invokes an Action
  only with a grant on it (`PUT …/integrations/{id}/actions/{action}`, a Workspace admin), and the Action then runs
  as the integration, under its cap. An Action that runs its own steps or reads a Work source refuses input
  (`action_takes_no_input`). A turn the execution gate holds reads as the gate's decision (`needs_approval`,
  `needs_clarification`, `needs_configuration` or `denied`). A key follows an invocation with its target's read
  scope or the scope that started it.
- **OpenAI-compatible endpoint.** `POST /api/v1/openai/v1/chat/completions` and `GET /api/v1/openai/v1/models` take an
  integration key (or a Workspace-bound key) as the bearer token, so an OpenAI client with its `base_url` set to the
  platform talks to Octryx. The models are the Workspace's agents (`octryx-agent/<id>`) and workflows
  (`octryx-workflow/<key>`), never a raw model alias. The last user message is the input and earlier messages go along
  as context; `x-octryx-thread` continues an agent's thread. `stream: true` answers as server-sent chunks with
  keep-alives while the agent works. A run past the wait limit answers `424 invocation_pending` with the invocation's
  id to follow; tools, `n > 1` and `logprobs` are refused by name. An `Idempotency-Key` header makes a client's retry
  return the same invocation instead of starting the work again.
- **Flows post their brief to Teams.** A daily brief can post to a Teams channel. Write
  "@Octryx post briefs here" in a channel to bind it to the Workspace. The Teams post carries the brief and a link to
  the brief page in Work › Flows, which needs a sign-in and shows the brief with the items it cites.
  - A flow that posts only to the author's own channel is published by its author. Any other post target needs a
    Workspace admin.
  - Items from outside the company (Jira Service Management, ServiceNow, unknown sources) reach a Post only through
    a person's approval. A definition without that approval is refused (`flow_post_needs_approval`).
  - Each channel has a classification ceiling (`internal` by default). A Workspace classified above it never posts
    there.

### Changed

- **Phone numbers by their shape.** Content handling's phone detector also finds national numbers (a leading 0, 9 to 12
  digits in groups) and North American 3-3-4 numbers without a keyword nearby; dates, versions, order numbers and IBAN
  groups are not taken for phone numbers. It acts only where a Workspace set an action for "Phone numbers".

- **Model clearance works by default.** A model route added in Admin › Models is cleared for the data class picked
  for it there (recorded in the audit log). The platform default model, first in the order, is cleared up to the
  instance's default data class when it has no clearance yet. Admin › Models › Catalog shows an enabled model cleared
  for nothing as "Not cleared" with **Set clearance**, and a brief refused because the Workspace's model is not
  cleared for its data names the model, the data class and where to clear it (`compose_model_not_cleared`). A
  clearance set in the catalog is never changed: editing a route keeps it, and a route whose class is below it is
  refused with a pointer to the catalog. The platform default model is never cleared above the class its gateway
  route declares, and a refusal for a model the catalog already clears is not named "not cleared".
- **LiteLLM outages and rate limits.** The platform keeps a health state of its LiteLLM (up, degraded, down), from
  every model call and a liveliness probe of the bundled LiteLLM every 15 s. It shows as the `model_gateway`
  component of `/api/v1/health`, in **Admin › Models** with the last error, and as a notice in the chat's composer
  while LiteLLM does not answer.
- A model call that LiteLLM served nothing for (a connection that never opened, or 429/502/503/529 before any answer)
  is retried a few times, honouring `Retry-After`; an answer LiteLLM may have served is never sent twice. While
  LiteLLM is down the gateway answers with `503` after one attempt: in the first minute with `retry-after`, so a turn
  survives a LiteLLM restart; after that it tells the coding engines to stop, so the turn ends with the reason. A
  seat call is not affected: it goes to the provider through the seat relay.
- A turn that ended because LiteLLM could not serve it reads "the model gateway (LiteLLM) could not serve it", or
  that LiteLLM refused the platform's credential, instead of a raw engine error. A workflow run's phase waits until
  LiteLLM answers and then runs again by itself; after 30 minutes the run pauses with that reason. A turn waiting for
  a server runner stays queued while LiteLLM is down.
- **Helm:** the LiteLLM sidecar has a startup and a liveness probe instead of its readiness probe: a LiteLLM that
  stops answering is restarted, and the API stays in the Service meanwhile to report it.
- **Admin › Models:** a model list that failed to load says so instead of looking empty, and a failed "Test" of a
  model route names a reason you can act on (a missing key or AWS credentials, the provider refused the route's key,
  LiteLLM refused the platform's key) instead of the provider's raw error.

### Fixed

- The Jira intake sync no longer hangs on PostgreSQL: a finished run releases its lease in its own transaction. A run
  that fails while its row is locked leaves the lease to expire (30 minutes); syncs in that time are skipped as
  `run_in_progress`.

- No model output loads an image it names: in chat answers (web and phone), transcripts, a decision's agent note,
  knowledge documents, briefs and run payloads an image shows as its alt text and address. Only Octryx's own artifact
  and run-screen images still show, and only where the page shows assets. Teams posts and bot answers carry an image
  as its address in code text. An injected image address can no longer send data out when a message is viewed.
- The sign-in, admin and consent pages no longer load fonts from Google: Inter and IBM Plex Mono (SIL Open Font
  License 1.1) ship with Octryx under `/admin/static/chat/fonts/`, and the web and phone UI now use them too. No page
  of the UI loads a font, style or script from another host.
- An upload signed for a deactivated or deleted user, or for a revoked phone, is refused before anything is written to
  disk.
- The gateway's refusal note on a session and a device turn's metadata no longer overwrite each other.
- After a model failover, a review names the model that actually answered.
- An OpenAI-compatible model on a local endpoint without auth works with its API key left empty in Admin › Models
  (LiteLLM gets a placeholder key); its test no longer fails for the missing key.
- A finished server-runner run's composer says "Run on: Server" and sends follow-ups to the server runners.
- Taking over a hand-over in somebody else's private Workspace answers `404 unknown_handover`.
- A Workspace-bound key has no role in any other Workspace, a platform admin's included, so a request body that names
  another Workspace is refused like a path that does.
- A flow's workflow is never started on a Work item (`flow_takes_no_work_item`), so a stopped flow moves no item.
- Invocation callbacks: with more than 25 long-running invocations, all of them are checked in turn.
- Deleting a user under the privacy process also deletes their invocations.
- ServiceNow flow sources read times from the stored UTC value, so an integration user's date format no longer breaks
  them.
- The flow editor offers its blocks again after a failed first load.
- A brief the Workspace's content handling refuses says so (`compose_content_refused`) instead of "no model".
- Agent checks run on a real installation: the PR review bot binds the Workspace's prompt set when it publishes, and a
  check that cannot run reports its own `error` status ("Not checked") instead of none.
- Deleting a person under the privacy process also deletes their personal memory, in every state.
- A merge counts as a delivery outcome only for the runs of its own repository.
- A flow's Teams post always names the person who answers for it (its responsible, its requester, else an active
  owner or admin of the Workspace); with nobody, the post is refused (`post_responsible_missing`). A switched-off
  account binds no channel.
- A Workspace admin publishes a flow version only when it is exactly its line of blocks, with no runtime settings or
  policy bindings beside it; anything else stays an installation admin's.
- The Workspace glossary checks a mapping each time it is read and stops using it once its source is no longer
  connected; a half-filled mapping or a term that is not text is refused by name; a child run a handoff starts keeps
  the glossary.
- "Do not use it" on a brief is offered only where it ends the run; elsewhere the choice reads "Send it back".
- Every check that judges a shell command reads it the same way for Claude Code's Bash and Monitor and for Codex
  shell calls: credential self-protection, the Workspace's command rules, Cedar `run_command`, an agent's `bash`
  deny, phase rules and the run guard. A Codex `apply_patch` is split into file writes only in the exact form Codex
  sends; any other shell call that carries a patch is judged as one shell command, and refused on restricted turns.
- Agent checks read the model's answer again; every check of a call came back as `error` before.
- Deleting an outbound webhook, an SLA definition or a database query tool also removes its deliveries, breaches or
  recorded queries (audited `admin.database_query_tool.deleted`), and removing a notification target from the admin
  pages keeps its delivery log; these deletes failed before. A valid token whose user no longer exists is audited as
  anonymous instead of failing the request.
- On macOS, Codex device turns and Codex reviews run with the launcher's own folder blocked for reading (a Codex
  permission profile), as Claude Code already did; a turn whose sandbox does not report that profile does not start.
  A shell call that runs inside that folder is refused on every platform, and `octryx-claude codex` refuses
  `--sandbox`, `-s` and `--full-auto`. Commands Codex runs never see `OCTRYX_*` variables, in the terminal too.
  Before, a Codex device session could read the launcher's sign-in.

## 0.0.2-alpha (2026-11-28)

Agents no longer run inside the platform: every agent turn runs as Claude Code or Codex, on a developer's device or on
the server runners, a pool of sandboxed containers the installation runs itself. Governed model calls go through
LiteLLM (bundled, or an external LiteLLM gateway); seat calls go through the gateway's seat relay to the person's own
subscription. Sessions live on the platform, so a thread moves between devices, runners and people. A private
Workspace stays hidden from everyone else, platform admins included.

### Upgrade notes

The database upgrades itself at start. Check these before you upgrade a 0.0.1-alpha install:

- **Models move to LiteLLM.** The direct provider drivers are gone: AWS Bedrock, GitHub Copilot, Google Gemini with
  its Google login, OpenRouter, OpenAI-compatible and Ollama, with their admin sections, the local model setup, the
  Bedrock price sync and the old `/admin/control-plane` page. A provider row of a removed driver stops working; add the
  model again in **Admin › Models**. GitHub Copilot is not available in 0.0.2. The first start still turns
  `LLM_PROVIDER` and `AGENT_DEFAULT_MODEL` (with `LLM_API_KEY`, `LLM_ENDPOINT_URL`, `OPENROUTER_API_KEY` or the AWS
  settings) into a model of the bundled LiteLLM and the default, once.
- **Helm:** the existing Secret needs `LITELLM_MASTER_KEY` (starting with `sk-`) and `LITELLM_SALT_KEY`, and
  `LITELLM_DATABASE_URL` with `database.internal=false`. The server runners are new and off by default
  (`runners.enabled`); see the chart README for the runtime class and the NetworkPolicy. No existing key changed.
- **Compose:** the stack now also runs LiteLLM, the runner gateway and one server runner. The runner image is built
  locally and is about 5 GB.
- **Codex:** the launcher runs Codex turns on `codex app-server` and needs Codex 0.169.0 or newer. The Codex seat's
  device mode is gone (the seat traffic switch, its admin card and the launcher's loopback proxy): Codex seat calls go
  through the platform's seat relay only, and Codex's hosted web search is off on the seat.
- **Handover API:** the run handover routes are replaced by `/api/v1/session-handovers` (`POST`, `GET .../pool`,
  `POST .../{id}/accept`, `POST .../{id}/decline`).
- **Webhooks:** a connector watcher without a webhook secret refuses webhook events (401, or the 404 of an unknown
  watcher in a private Workspace). Set `webhook_secret` to receive events; polling is unaffected.
- **MCP clients** that listed every platform tool now find most of them through `tool_search` (see Tools).
- **Content handling on the coding-agent gateway** follows the Workspace's settings (see Security); its shipped
  default masks credentials instead of refusing them.
- **Removed: graph flows and the orchestrator.** The flow builder in the admin panel, graph flow runs with their
  traces and test cases, the flow tools (`run_flow_…`) and `/api/v1/orchestrator` are gone, with their tables.
  Workflows that run in phases are unchanged; `/api/v1/flows` keeps the definition routes (list, create, drafts,
  validate, archive, publish, request review), which accept phased definitions only.
- **Workspace classification default:** an empty `OCTRYX_KNOWLEDGE_DEFAULT_DATA_CLASSIFICATION` now means `internal`
  (it was unclassified): new Workspaces, and unclassified ones when Knowledge is enabled, get `internal`. Set it to
  `none` to keep them unclassified; a default an admin stored still wins.
- **Launcher:** update octryx-claude on every developer machine. A device gets a turn only for an engine it reported at
  its handshake (Claude Code, Codex); an older launcher reports none, and its turns are refused as
  `device_engine_missing`.
- **Removed:** the platform's own agent loop and what only it used (the LLM response cache, context compaction,
  sub-agent groups, repo microagents), the built-in Coding agent, the `lint_passed` check type, SCIP indexing in code
  intelligence, the Teams call-proxy redirect with its "Calling webhook URL" fields, the distributed worker runtime and
  the launcher's sandbox enrollment. The emergency stop's `other_private_runs_paused` and
  `other_private_device_jobs_stopped` are now `hidden_runs_paused` and `hidden_device_jobs_stopped`.
- **Removed with their admin panels and tables:** scenario profiles, context budget profiles, the system prompt
  variant routing with its revision history, tool-result compression (its compressors and log), the models'
  planner context budget, and runtime settings only the old agent loop read (completion token defaults, elastic
  iteration, LLM cache TTLs, tool planner limits, stuck-loop thresholds).
- **Runtime settings API:** `PUT /admin/chat/api/panel/runtime-settings` answers 400
  (`unknown_runtime_settings`, naming the keys) for a key it does not write, and saves nothing; before, such a key
  was silently ignored. Scripts that send removed settings must drop them.

### Where agents run

- **Server runners:** containers from the `octryx-runner` image (Codex pinned, a browser with Playwright, no
  internet): the launcher runs Codex there under a separate agent account with no capabilities, on a network that
  reaches only the runner gateway. Runners enroll with the installation's join secret. A runner serves one person in
  one Workspace at a time and empties its disk before it switches. Kubernetes: a runner Deployment and gateway, egress
  limited by NetworkPolicy; the api admits only runners on the configured container runtime (`runtimeClassName`),
  otherwise the pool answers `needs_configuration`. A Workspace can forbid server runners.
- Chat turns from the web, the phone, `/api/v1` and Teams, scheduled tasks, and the turns of a workflow run the server
  runs all go to the server runners unless they run on a person's device. `/api/v1` and Teams wait for the answer and
  keep their responses. A turn without a model takes the Workspace's first governed model. The platform actions of a
  run (push, pull request, Jira) and the review stay on the platform.
- **Teamwork on runners:** a teamwork run on the server runners runs each item as a runner job in its own worktree
  branch inside the run's folder (one after another on a runner with one slot). The server-side teamwork executor is
  gone.
- **Waiting for a runner:** with every server runner busy, a chat message is kept and its turn waits as "Waiting for a
  server runner" until one is free, first come first served; Stop cancels the wait. Without any server runner set up
  the message is refused as `needs_configuration` (`runner_pool_not_set_up`).
- **Repositories on runners:** a runner fetches its run's branch from the platform over read-only git with a 10-minute
  token bound to the run; it never holds a repository credential and cannot push. The platform pushes the reviewed
  change and opens the pull request. The review result names the screenshots its verdict judged.
- **Chat on a device or runner:** a context meter and Compact, Stop ends the runner's turn, deciding an approval in the
  chat continues the thread, diagrams arrive whole, Codex answers stream.

### Sessions

- **Session files on the platform:** after each turn the launcher uploads the engine's session files (Claude Code's
  transcript, Codex's thread), encrypted at rest; only the device that runs the session's active turn can fetch them. A
  thread survives its runner container and moves to another device or runner.
- **Session pool:** a person can hand a session to a colleague or put it into the Workspace's pool; members see what
  waits and take it over in the web companion (Pool tab) or on the phone. The session, and the workflow run that
  follows it, continue on the same thread on the taker's device or runner.
- **Seat takeover:** a run phase that needs a person's Claude or ChatGPT seat on the server runners pauses as
  `seat_required`; its requester takes it over on a device that holds that seat, and the phase resumes there.
- Pull requests that runs and agents open link their run, session and approved plan; the chat lists a session's pull
  requests.

### Models

- **Admin › Models** manages the bundled LiteLLM's models in one table: add, edit, test or remove a model (Anthropic,
  OpenAI, AWS Bedrock, Azure OpenAI, Google Gemini, OpenRouter, Ollama, OpenAI-compatible) with its credential, data
  class, context window, price and tools. The credential is stored only in LiteLLM. A model needs both prices above 0.
  "Add provider" adds only an external LiteLLM gateway. A Bedrock model takes temporary AWS credentials (AWS SSO, an
  assumed role) with their session token, also at the first start. Such credentials expire, and the model stops
  working then: enter new ones in Admin › Models, or use a long-lived key pair.
- LiteLLM (pinned v1.82.0-stable) runs on the api pod's loopback only, with its own database and no UI or logging.
- A Workspace that never saved its model list may use every admitted model its data class clears.
- Codex works with a model added in Admin › Models (LiteLLM's simulated stream is turned into the events Codex needs).

### Codex and Claude Code

- Codex device turns run on `codex app-server` with only the launcher's hooks, settings and platform tools. A
  repository's own `.codex/config.toml` cannot change them (the turn is refused), which fixes
  [GHSA-h4xh-8wqf-rxj4](https://github.com/octryx-ai/octryx/security/advisories/GHSA-h4xh-8wqf-rxj4).
- A conformance suite checks that Claude Code and Codex get the same platform decision for the same act; the few
  differences by design are listed in it.
- Devices report the engines they run and whose seat they hold. A seat takeover and a pool entry go only to a device
  with that engine (and seat); a pool turn whose engine nobody chose runs on an engine the runner reported.

### Tools

- Codex and Claude Code sessions get the platform's tools from the web chat's registry, with the same visibility
  (classification, active connectors, the Workspace tool policy, work roles). The session MCP endpoint lists a small
  basic set plus `tool_search` and `tool_call`. A write or admin tool called over MCP waits for a person's approval in
  Octryx; infrastructure actions, logs, config and secret reads are never offered over MCP.

### Workflows and checks

- **Progress per Epic:** Work › Epics shows each story and its sub-tasks as done, in review (with its checks), in
  progress (with the run's phase) or open, derived from recorded events only: the work state, the latest run, the
  pull request record and CI (`GET /api/v1/secure-work/work-items/{id}/progress`). The phone shows a summary card
  per Epic.
- **Bounded retries:** a failed check goes back to the agent at most N times (Workspace setting, default 3); then the
  run pauses as `checks_failed` with the failed checks, so red work is never reported as done.
- **Change plan scope:** a plan phase records its change plan as data. Writes to expensive paths (migrations,
  auth/permissions, infrastructure, public API contracts; configurable) need an approved plan, and with an approved
  plan a write outside its paths is refused until a person approves it. Same decision for Claude Code and Codex.
- **Context pack:** the first turn of a run's writing phase starts with a short pack for its Work item, built on the
  device or runner from the checkout by a script (ast-grep for definitions, calls and imports in ten languages, a
  FastAPI adapter for routes and their dependencies; no model): the symbols the item names, their call sites, the
  routes they serve and the tests that import them. At most 3,000 characters, the same for Claude Code and Codex,
  cached per checkout state, and shown in the job as a "Context pack" card.
- **Responsible person:** everything the platform sends out for an agent (pull requests, comments, tickets, pages,
  channel replies) carries one line naming the agent (with model and run when known) and the person responsible.
- The pipeline runs the repository's declared lint after its tests; a red lint is a red pipeline.
- A confirmation box continues with open high findings only when its definition says so (`on_open_high`).

### Security

- **Private Workspaces:** every read of a Workspace's records leaves out somebody else's private Workspace in one place,
  for platform admins, members of other Workspaces and anonymous callers alike; an ID never shows whether such a
  Workspace exists, and no request body, form or scope can reach it. A session its owner shared stays visible to the
  person it was shared with.
- **Coding-agent gateway content handling:** Claude Code and Codex requests (governed routes, Claude and ChatGPT seats)
  follow the Workspace's content handling like the platform's own model calls: mask, refuse, reroute and report for
  every kind. Prompt injection in the newest turn or its tool results is refused; an older turn the agent re-sends is
  not refused again. The shipped default masks credentials and sends email and internal IPs as they are, recorded.
  Codex's hosted web search is off on seat routes.
- **Secret access audit:** every platform use of a stored secret is recorded (who, which secret, why; never the value).
  Channel bot credentials are stored secrets of the channel now (the upgrade moves them). Logs redact secrets in
  every process.
- A read-only workflow phase refuses a tool no rule names. Workflow confirmation tickets are redeemed at most once.
- Compliance audit records for admins (Operations › Govern › Compliance audit).

### Fixes and smaller changes

- Knowledge retention runs on a schedule for every Workspace with a policy and honours holds.
- The hourly cleanup prunes old code snapshots (newest 100, none older than 7 days).
- Custom detectors no longer match the masker's own placeholders; an invalid detector set answers 422.
- A platform stop waits for the language servers at most once.
- A Workspace gateway policy that sets only some keys (engines, device runs, ...) keeps the baseline's tool rules,
  client permissions and daily budget for the others.
- API: `GET /api/v1/sessions` filters by `project_id`; `POST /api/v1/providers` saves `config_json`; an Action
  created without `task_type` is an `agent_run`; a workflow start in a private Workspace answers
  `private_workspace_has_no_work`.

## 0.0.1-alpha (2026-11-24)

The first public alpha of Octryx AI: the layer above your coding agents. Expect rough edges and breaking changes;
do not run it with production data or expose it to the internet.

- **One process for the team:** workflows from an idea in chat to a reviewed pull request. Shipped and on:
  Bug fix with a reproduction test, Story / epic delivery, Spec writing, PR review bot, PR explain. Shipped and off
  until a platform admin switches them on (Agents › Workflows): PR fix, Jira intake & triage, Incident / alert
  analysis, Team delivery.
- **Your coding agent stays:** with the launcher, a developer's Claude Code runs the workflow's turns under the team's
  rules and lands in the same record.
- **Knowledge:** the Workspace's documents, searchable with citations.
- **Governance:** approvals, four-eyes publishing, audit trail, Prometheus metrics (`octryx_*`).
- **Install:** Docker Compose on one machine (with a local demo: a sample shop on a local fake GitHub, its docs as
  Knowledge, the PR review bot and two work items) and a Helm chart for Kubernetes (build and push your own image).
  Native backend setup and start require Python 3.12 or newer. Served installers reject unresolved template variables.
- **Release labels:** Teams placeholder icons and newly serialized Office layout markers use current branding.
  Product-prefixed status badges use current labels; generic status labels and XML namespace lookup are unchanged.
- **Work item details:** optional source sections use plain field names or the current `octryx_` prefix.
- **Browser contracts:** current `octryx` event and storage names are used throughout
  ([list](frontend/chat/README.md#browser-keys-and-events)).
- **Removed from the alpha (Secure Work):** the user-facing pull request routes and the Work › Pull requests page
  (`/api/v1/secure-work/pull-requests` list, `/sync`, `/{id}/refresh`, `/{id}/reviewers`,
  `/work-items/{id}/pull-requests` and its Jira backlink preview now answer 404). A pull request a run or coding
  session opens is still recorded for its work item, shown on the run and the work item, and re-read from its host
  in the background. A work item and an intake keep the Workspace they were created in: an attempted change is a
  409 `workspace_immutable` and nothing is written.
- **Removed from the alpha (design traceability):** pull requests are no longer synced into design traceability
  (`POST /chat/api/panel/projects/{id}/design-traceability/sync-pull-requests` answers 404; the built-in
  `pull_requests` trace sync workflow and the `pull_request` source kind are gone, so the design tool and scheduled
  trace syncs run releases and checkpoints only). A trace link to a pull request can still be added by hand.
- **Chat start:** a phased start uses a Work Item of the chat's Workspace only; an item of another Workspace is
  treated exactly like a missing one.
- **Removed from the alpha (coding-agent gateway content handling):** the gateway forwards a request unchanged or
  refuses it, reading the whole body as one text minus an opaque key list
  ([README](README.md#sensitive-content-handling)). Removed: per-field protocol walking and shape validation (an
  unknown block or item type is no longer refused as `content_unreadable`), the opaque and authored path tables, the
  Claude Code built-in tool exemption, prompt-injection checks outside tool results (tool definitions, documents,
  citations, search results), email, internal IP, IBAN and phone handling on the gateway, `mask` / `reroute` /
  `mask_reroute` settings refusing a gateway request (they now apply to platform calls only), and the gateway's
  separate final-bytes check. On the gateway credentials are refused and credential assignments reported by default;
  a Workspace may set `refuse` or `report` for either.
- **Removed from the alpha (repository binding):** `POST /api/v1/agent-gateway/sessions/repository` no longer reads
  `name` and `version` (they are ignored); an author labels a repository source with
  `PUT .../knowledge/repositories/{key}/label`.
- **Platform model calls:** the final check also refuses prompt injection and a reroute kind sent off its route; a
  platform instruction is skipped only when it is exactly a shipped seed text; each call and each gateway request
  has one decision record, written when it ends (Cedar's comparison no longer writes its own record for them); the
  record names a mask only where a value was replaced and a report only for a value sent. Governed chat's policy scan
  counts against the call's budget. A released tool result has one record (none when released unchanged with nothing
  to state), and the conversation's badge counts it only after the release.
- **Known limits:** workflows that only read or write text run on the server with your model key; a run that changes
  and tests code needs Claude Code or Codex on your machine, paired with the launcher. The local demo listens on
  `127.0.0.1` only.
