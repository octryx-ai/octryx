# Octryx plugins: build your own

A plugin adds to Octryx what your team needs: skills, workflows, roles, a connection to your own MCP server and
pages in the Octryx UI. Anyone can build one; it is a folder with a manifest, developed in its own repository.
`release-notes/` in this folder is a complete example.

Installing a plugin is putting it into the Octryx image's plugin folder. An admin then switches it on in a Workspace;
that is the only limit. Whoever builds the image and switches a plugin on is responsible for it. Every change is in the
audit log.

## The folder

```
octryx-plugin.yaml          id, version, what it brings, what it uses and writes
skills/<name>/SKILL.md      Agent Skills format; folder name = skill name; more files next to it
workflows/<key>.yaml        {key, name, description, definition}: the workflow designer's format
roles/<key>.yaml            {key, name, description, function_keys, functions: [{key, name, tools}]}
settings.schema.json        optional: JSON schema of the plugin's settings (format: password → secret store)
ui/dist/                    optional: static pages (index.html, js, css) shown inside Octryx
```

`octryx-plugin.yaml`:

```yaml
apiVersion: octryx.ai/plugin/v1
id: acme.release-gate            # publisher.name, lower case; never changes
name: Release gate
version: 1.0.0                   # semver; a new version upgrades the installed one in place
publisher: ACME
description: Go / no-go before a release.
license: Apache-2.0
contributes:
  skills: [skills/release-gate]
  workflows: [workflows/release-gate.yaml]
  roles: [roles/release-gate.yaml]
  mcp_servers: [{name: acme-gate, url: "https://gate.acme.example/mcp", tools: [check_release]}]
  ui:
    bundle: ui/dist
    pages: [{id: gate, title: Release gate, area: work}]     # area: work | knowledge | operations | admin
    phone: [{id: gate, title: Release gate}]
    methods: [list_jira_versions, acme-gate.check_release, settings.get]   # Octryx tools, <server>.<tool>
permissions:
  connections: [jira]            # the Workspace connections it uses
  egress: [gate.acme.example]    # every host it connects to
  writes: []                     # every connection kind it writes to (jira, confluence, github, ...)
settings: settings.schema.json
```

Rules the check enforces:

- a workflow step that writes (`jira.*`, `confluence.*`, `scm.*`) is declared in `permissions.writes`;
- an MCP server is `https`, and its host is listed in `permissions.egress`;
- skills pass the skill catalog's checks (a secret in a skill refuses the install);
- names that already exist in Octryx (skill, workflow key, role, function, MCP server) refuse the install.

## UI pages

The files under `ui/dist` are shown in a sandboxed frame: no network access, no cookies. The page talks to Octryx only
through `bridge.js` (copy it from `release-notes/ui/dist/`):

```js
const ctx = await octryx.context();   // {workspace_id, user, theme: {mode, tokens}, locale, slot: {kind: "page" | "phone", id}}
const versions = await octryx.call("list_jira_versions", {project: "SHOP"});
octryx.resize();                              // tell the frame the page's height
```

Only the `methods` the manifest declares can be called, always with the rights of the person looking at the page.
A write that needs a confirmation answers `confirmation_required`, and Octryx asks that person.

## Sources for flows

A plugin can bring sources a team's flow reads from (Work › Flows), each answered by one of its MCP servers:

```yaml
contributes:
  mcp_servers: [{name: acme-desk, url: "https://desk.acme.example/mcp", tools: [source_list_items]}]
  sources: [{key: tickets, title: Customer tickets, server: acme-desk}]
```

- The server offers the tool `source_list_items`. Octryx calls it (never a model) with `{"source": "<key>", "query":
  {...}}` and expects the source contract's JSON in the tool's text: `{"items": [{id, title, kind, status, assignee,
  customer, created_at, updated_at, link, raw}], "next_cursor": null}`. Anything else stops the flow's step.
- When the server lists its `tools`, `source_list_items` must be one of them.
- A source only reads: switching the plugin on in a Workspace makes `source_list_items` a `read` capability there.
  A Workspace admin still connects each source before a flow can use it.
- What a plugin source reads counts as external content (customers may have written it).

## Events that start flows

The [Python SDK](../backend/plugins-sdk/README.md) validates decoded manifests and prepares signed requests.
Install it from this checkout with `python -m pip install ./backend/plugins-sdk` from the repository root.
Keep event IDs and subject IDs within 200 characters and trigger types within 40. The receiver rejects longer
identifiers with `422 event_invalid`. A retry must reuse the event ID. Deduplication ends when the stored
outbox record is removed.

A plugin can push events that start a team's flows when something happens that no source lists (a mail arrives, a
call ends). It declares them:

```yaml
contributes:
  triggers:
    - {type: mail.received, title: A mail arrives, subject_kind: mail, fields: [mailbox, sender_domain]}
```

- `type`: a-z, 0-9, `_` and `.`; in a flow's When it is `plugin:<plugin id>:<type>`. `subject_kind`: what the event is
  about. `fields`: up to 20 names the event's `data` may carry besides the item fields (`id, title, kind, status,
  assignee, customer, created_at, updated_at, link`); anything else in `data` is dropped.
- A Workspace admin issues the install's event secret in the plugin's panel in Workspace settings (Events for flows), or
  with `POST /api/v1/plugin-events/{install}/secret`. It is shown once, and a new one replaces it. Switching the plugin
  off in the Workspace deletes it; on again needs a new one.
- The plugin sends `POST /api/v1/plugin-events/{install}` with a JSON body `{"id", "type", "occurred_at", "subject":
  {"id"}, "data"}` (at most 64 KB, `data` at most 16 KB) and the headers `X-Octryx-Timestamp` (Unix seconds) and
  `X-Octryx-Signature: sha256=<hex HMAC-SHA256 of "<timestamp>.<body>" with the secret>`, the scheme Octryx signs its
  own callbacks with. The timestamp is accepted within 5 minutes.
- Answers: `202 {"event_id", "duplicate"}` (the same `id` again is a duplicate, never a second start); `401`
  `signature_invalid` (also for an address that takes no events: unknown, switched off or without a secret) or, for a
  correctly signed event only, `timestamp_outside_window`; `422` `trigger_type_unknown`, `schema_version_unsupported`
  or `event_invalid`; `413` `event_too_large`.
- The Workspace is always the install's own; an event is external content, so a flow it starts asks before it posts.

When the meaning of an event's `data` changes, give it a schema version:

```yaml
    - {type: mail.received, subject_kind: mail, fields: [mailbox], schema_version: 2, accepts: [1]}
```

- The event names its version in the body (`"schema_version": 2`). Without one, a trigger and an event are version 1,
  so existing plugins need no change. Versions are whole numbers from 1 to 1000; `accepts` lists up to 10 others the
  plugin still takes.
- Any other version is refused with `422 schema_version_unsupported`, never converted. A flow sees a version above 1 as
  `_schema_version` in the event's `data`.
- The same `id` stays a duplicate after an upgrade or a rollback. A retry of an event already taken (same `id`, `type`
  and version) is answered as a duplicate even when the plugin no longer takes that type or version. Octryx keeps
  events for 30 days after it dispatched them; an `id` sent again later counts as new.
- Upgrade the plugin to a version that accepts both first, then the sender. Before a rollback, put the sender back
  first.
- An Octryx release that does not know `schema_version` and `accepts` refuses a manifest with them and switches the
  plugin off at its start, which deletes the event secret. Before rolling Octryx itself back, put the plugin's earlier
  version into the image.

## Check it

```sh
python backend/scripts/octryx_plugin.py validate path/to/my-plugin     # the same checks as the install; for CI
python backend/scripts/octryx_plugin.py pack path/to/my-plugin          # → acme.release-gate-1.0.0.zip
```

## Install it

**Put it into your Octryx image.** Octryx reads every plugin in `/opt/octryx/plugins` at every start:

```dockerfile
FROM <your octryx image>
COPY my-plugin/ /opt/octryx/plugins/my-plugin/
# or a packed one:  COPY acme.release-gate-1.0.0.zip /opt/octryx/plugins/
# the examples of this repository are in the image too:
RUN cp -r /opt/octryx/plugin-examples/release-notes /opt/octryx/plugins/
```

Without your own image (Helm), mount a volume at the same folder:

```yaml
plugins:
  volume: {configMap: {name: octryx-plugins}}     # zip files as binaryData, or a PVC, or any volume source
```

**Switch it on in a Workspace.** Workspace › Plugins lists the plugins of the image with a few plain lines on what each
brings and may do. A Workspace admin (or a platform admin) switches a plugin on or off there:

- on: its workflows, roles and pages appear in that Workspace, its skills reach it, its MCP servers are allowed there;
- off: all of it is gone from that Workspace, nothing is deleted; on again brings it back with its settings;
- other Workspaces see nothing of it until their admin switches it on.

## Compatibility

Four versions change independently. None is converted, and none stands in for another.

| Contract | Version | Octryx accepts | Otherwise |
|---|---|---|---|
| Manifest | `apiVersion` | exactly `octryx.ai/plugin/v1`; unknown keys are refused | `manifest_api_version`, `manifest_unknown_key`; the package is skipped |
| Event | `schema_version` per trigger, 1 when left out | the trigger's `schema_version` and the versions in `accepts` | `422 schema_version_unsupported` |
| Artifact (folder or zip) | `version` for people, a SHA-256 digest of its files for Octryx | any valid package; a different digest is an upgrade or a rollback, even with the same `version` | the installed version stays on |
| Client (`octryx-claude`) | `<release>+<source hash>`, in `GET /octryx-claude/version` | the package route serves the current build only | `404 package_version_not_served` |

- `compatible` in the manifest is recorded, **not enforced**. Check the Octryx release yourself before you put a plugin
  into the image.
- A manifest cannot ask for a client version.
- Events carry no files. Nested values in `data` (a list of attachments, for example) are dropped even when the field
  is declared. Send a link or an ID instead.
- Files next to a `SKILL.md` must be UTF-8 text without secrets; one that is not refuses the whole package.
- The Teams app package (`bots/teams`) is separate: its manifest has Teams' own `manifestVersion`.

## A new image

- A new version in the image upgrades the plugin at the next start, in every Workspace where it is on. An image
  rollback rolls it back.
- Take a plugin out of the folder and it is switched off everywhere at the next start, not deleted. Put it back and
  it is on again where it was on. A Workspace whose admin switched it off stays off.
- A plugin that fails the check or conflicts is skipped, and Octryx starts anyway. The reason is in the log and, for
  platform admins, in `GET /api/v1/plugins/image`.
  A plugin that was already on stays on in its installed version, with its event secret and MCP token.
- Start changes are recorded as made by the account `octryx-image-plugins`. That account is inactive: nobody can sign
  in with it.

Whatever the old and the new version both bring is updated in place and keeps its id: a skill or workflow gets a new
published version (the previous one stays in the history), roles get their new tools. An upgrade also replaces changes
an admin made to a plugin's role or its functions. A skill or workflow that did not change gets no new version. Anything only the new version brings is added. Anything only the old version brought is
switched off and kept. Settings stay as they were. An upgrade waits (reason in the report) while an admin has an open
draft of one of the plugin's skills: publish or discard it, and the next start upgrades.

## External MCP servers

Octryx does not start a container for a plugin: `contributes.server` is validated and recorded on the install. Run
your MCP server next to Octryx (Compose, Helm) and connect it by URL with `contributes.mcp_servers`.

Each Workspace that switches the plugin on gets its own token. Octryx sends it as `Authorization: Bearer <token>` on
every MCP request it makes for that Workspace (initialize, tools/list, tools/call), and never on another Workspace's
requests. Your server keeps the configured tokens, compares each request's token in constant time, and answers an
unknown or missing one with `401`. Octryx shows a `401` to the Workspace as the refusal `mcp_credential_refused`. Keep
a list of tokens so that a replaced token and its successor both work while you switch over.
