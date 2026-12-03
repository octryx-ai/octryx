---
title: Workspaces
---

A Workspace keeps one customer, team or product apart: its own access, sources, repositories and rules.

### What you do here
- Create a Workspace.
- Open a Workspace to see its essentials in a side panel: default, class, members and their roles, sources, the connections available in it and its problems.
- Open its settings (the panel's "Open settings") to set access, connections, knowledge and models. The settings are grouped: **Overview** (with Diagnostics), **Access** (with Roles, Integrations and Plugins), **Models & agents** (Models, Agents & skills, Coding tools & devices, Voice), **Data** (Connectors, Knowledge, Repositories) and **Rules & monitoring** (Rules, Observability).
- Make it the default, archive or delete it from the row's ⋯ menu.
- Archive a Workspace you no longer use.

### Next steps
- [Add members and roles](/chat?area=admin&tab=users)
- [Open connections](/chat?area=admin&tab=adminConnections)
- [Add a knowledge source](/chat?area=knowledge&tab=workspaceKnowledge)
- [Check the models](/chat?area=admin&tab=providers)
- [Review agents](/chat?area=workflows&tab=agents)

### Data › Connectors
- **Connections** lists the connections available in this Workspace. They are read-only here: set them up, test them and choose where they are available in [Admin › Connections](/chat?area=admin&tab=adminConnections). A row opens the connection there.
- **Connector access** is what only a Workspace sets for each platform connector. A row opens it in a side panel:
  - **Use … in this Workspace** turns the connector on or off for this Workspace. Save access stores this and the limits; it never changes the connection.
  - **Workspace limits** narrow what the connector may reach here (Jira projects, Confluence spaces and pages, Bitbucket repositories, …). Empty: the platform connector's limits apply. Workspace limits override them.
  - **Connection** (Jira, Confluence): use the platform connection, or an own URL and account for this Workspace only.
  - **Named connections**: one account per project, space or repository; everything else uses the default connection.
  - **Effective inherited limits** shows the platform limits in effect.
- "Global setup required": the connector is on here, but cannot run until the platform connector is set up and on, or this Workspace has its own connection.
- The platform connectors themselves are set up under Admin › Connections › Connector settings.
- **MCP servers** are registered, connected and bound to secrets under Admin › Connections › MCP servers. A server is usable in this Workspace only after the Workspace allows it here.

### Access › Integrations
Another application (a portal, a ticket system, a script) works in this Workspace through an integration: its own
member of this one Workspace, with the scopes you give it and keys you issue, rotate and revoke here.
- **Start work:** `POST /api/v1/workspaces/{workspace}/invocations` with the key in `X-API-Key` and
  `{"target": {"kind": "workflow" | "action" | "agent", "key": …}, "input": {…}, "idempotency_key": …}`. An agent
  takes `{"prompt": …}` as input; a workflow takes the inputs its definition declares. The answer is `202` with the
  invocation's `id` and `status_url`.
- **Follow it:** `GET /api/v1/invocations/{id}` (or `…/events/stream` as a stream) reads its state: `queued`, `running`,
  `needs_approval` (a person in the Workspace decides), `needs_clarification`, `needs_configuration`, `denied`,
  `succeeded` or `failed`, and its result: the answer, the outputs and the pull request link.
- **Callback:** add the callback hosts and create a callback secret on the integration, then send `callback` with the
  invocation. The callback is signed (`X-Octryx-Signature`: `sha256=` HMAC of `timestamp.body` with the secret).
- **Scopes:** a workflow needs `workflow:execute`, an Action `tasks:trigger`, an agent `sessions:write`. Following an
  invocation needs the target's read scope (`workflow:read`, `tasks:read`, `sessions:read`) or the one that started it.
- **Actions:** an integration invokes an Action only after a Workspace admin grants it
  (`PUT /api/v1/workspaces/{workspace}/integrations/{integration}/actions/{action}`; `DELETE` takes it back). The
  Action then runs as the integration, under its daily cost cap. An Action with its own steps, or one that reads a
  Work source, is invoked by its owner only and takes no input.
- **OpenAI retries:** send `Idempotency-Key` with a chat completion, so a client's retry returns the same invocation.
- **Daily cost cap:** once the integration's turns cost more today, new invocations are `denied`.
- **OpenAI clients:** set the client's `base_url` to `https://<octryx>/api/v1/openai/v1` and its API key to the
  integration's key; the models are `octryx-agent/<id>` and `octryx-workflow/<key>` (see `/models`).
- The full API reference is at `/api/v1/docs` for signed-in users.

### Rules › Child sessions
- A session's agent can start child sessions (`start_child_sessions`): each runs one task on a server runner of its
  own and reports back to the session when all have ended. The person approves the start, unless their turn runs
  with no confirmations.
- **At once** (default 3, at most 10): the others wait for a free place. **In all per session** (default 24): a
  session that has started that many gets a refusal that names the setting.
- **Default budget per child** and **maximum budget per child** (USD): a task without its own budget gets the
  default, else the maximum; with both empty a child has no budget unless its task sets one. A child whose budget is
  used up gets no further model calls. Calls on a person's own seat cost nothing here and are not counted.
- A **read-only** child runs in plan mode, with Claude Code or Codex alike: the platform refuses every call that
  would change something.
- A child started with **paths** changes only files matching them (`src/*` for a folder, `docs/api.md`), in every
  permission mode and on both engines; a symlink does not lead out, and tools other than reads, file writes and the
  shell are refused. Its shell only reads and runs the Workspace's test commands, because a shell write cannot be
  checked by path. That shell scope is a guard, not a sandbox: a test command runs the repository's code, including
  tests the child itself wrote inside its paths, and tests leave caches behind. Give paths to children whose task
  you trust to stay there; for a child that must change nothing, use **read-only**.
- Child sessions need the **server runners**. They are on unless the Workspace's `server_runners` is `forbidden`;
  with Docker Compose the `runner` service starts with the stack (`docker compose up -d --scale runner=N` for more).
  When they are off or none is set up, the start answers so in words.

### Good to know
- The default Workspace is protected platform data.
- Whether members' local git checkouts become a knowledge source is set in the Workspace's settings under Repositories ("Allow local snapshots").
