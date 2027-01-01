# Octryx Connector SDK

Start with a read-only Work source in its own Python package. The server discovers packages through
the `octryx.connectors` entry point. The connector maps visible records to Work items. Octryx
owns the HTTP connection, credentials, grants, paging, preview, scheduling and audit trail.

## Start a connector

Use Python 3.12 or newer. From the backend checkout, in an activated development environment:

```sh
python -m pip install ./connector-sdk
octryx-connector init issue_feed
python -m pip install -e ./octryx-connector-issue-feed
octryx-connector check issue_feed
octryx-connector definition issue_feed > issue-feed.json
```

The generator creates a standalone project. Edit its Python file to match the source's JSON.
The default expects an array with id, title and status. For a different schema:

```python
from octryx_connectors import Connector, Item, WorkFeed


def convert(record):
    return Item(
        key=record["reference"],
        title=record["summary"],
        status=record["state"],
        closed=record["state"] == "closed",
    )


CONNECTOR = Connector(
    "issue_feed", "Issue feed", "0.1.0",
    WorkFeed("list_items", convert, path="/items"),
)
```

Run `octryx-connector check issue_feed --records visible-records.json` against a local JSON array
of approved, post-filter records. Keep records and credentials out of the package. Duplicate keys,
invalid items and incompatible SDK APIs fail validation. Keys must be stable across imports.
The converter only receives visible records. Missing records never close items. Use an explicit
closed flag. A run reads up to 500 items and ten pages. Configure filters to fit this limit.

## Add to a team instance

1. Build the connector with `python -m pip wheel --no-deps ./octryx-connector-issue-feed`.
   Install the reviewed wheel into the same Python environment as Octryx on every API and
   worker process, then restart them. For containers, include it in the image. Run
   `octryx-connector check` during the image build. Installed packages run trusted Python
   code with server privileges. Entry points provide discovery, not process isolation.
2. Reuse a REST API with the connector key and list operation, or generate the disabled
   definition again after editing the package. As an administrator, create it through the
   REST APIs panel or send its JSON to `POST /chat/api/panel/rest-apis` with the normal
   authenticated admin session and CSRF protection. The generated template defaults to bearer
   authentication and has no destination, credentials or grants. Review the authentication
   scheme, set the base URL and credentials on the workspace connection, configure the records
   path and pagination if needed, grant read access and enable the operation and API.
   For scoped grants set the matching `role` on WorkFeed. The host checks that role in the workspace.
   The optional path is used only for generating a template. The approved server operation runs.
3. In **Work → Intake**, select the connection, check the read operation, choose a schedule,
   preview the result and enable it. New items arrive for review. This Work feed provides no write-back.
   The same package can be enabled independently in multiple workspaces.
4. For changes, bump the manifest and distribution versions together. Install the new wheel,
   restart, save the intake and preview again before enabling it. Disable intakes before
   removing the package. Existing items and intake history remain. Missing, broken or conflicting
   providers cannot replace a built-in source. Check the server log for rejected package names.

## Rehearse installation and removal

For the Work feed above, use a disposable Python 3.12 environment. From the directory containing the generated package, build a wheel and replace the editable installation. Use a new, empty wheel directory. Keep the input file outside the package and use only records approved for this test.

```sh
python -m pip wheel --no-deps ./octryx-connector-issue-feed -w dist
python -m pip uninstall -y octryx-connector-issue-feed
python -m pip install --no-index --no-deps dist/octryx_connector_issue_feed-0.1.0-py3-none-any.whl
python -m pip check
octryx-connector check issue_feed --records visible-records.json
octryx-connector definition issue_feed > issue-feed.json
```

The environment must already have the compatible SDK installed. The generated feed expects `id`, `title` and `status`. Keep IDs unique. The check reports a count and does not print the records. Inspect the definition for a disabled API and a single GET operation. The check does not contact the remote service or validate its permissions.

For a host rehearsal, follow the team setup above in a test Workspace. Confirm the preview creates no items. Run the intake twice against unchanged input and check that the item IDs stay the same. Disable the intake and stop its schedule before removal.

```sh
python -m pip uninstall -y octryx-connector-issue-feed
python -m pip check
python -c 'from octryx_connectors import discover; assert "issue_feed" not in discover()'
```

In a new process, `octryx-connector check issue_feed` must now fail with `Connector is not installed`. Restart all affected processes or replace the images with builds that omit the wheel. Verify the source is absent from the intake picker. Existing records, connection settings and grants are separate. Retire unused grants and credentials after checking for other consumers. Removing this package needs no change to the core.

## Knowledge, MCP, actions and events

Use `octryx-connector init team_feed --full` to create a standalone example with all five capabilities.
Each capability is optional. A package can provide events or actions without Work. Install the
package in your development environment, then inspect the generated configuration.

```sh
python -m pip install -e ./octryx-connector-team-feed
octryx-connector check team_feed
octryx-connector definition team_feed > definition.json
octryx-connector knowledge team_feed > source.json
```

The administrator can inspect installed contributions at `GET /chat/api/panel/connector-packages`.
The endpoint contains templates and tool names. No secret values, access tokens or grants are included.
Review the routes and deploy the same version to every worker before enabling imports.

- **Operations** declare an operation key, a relative path, method, optional query parameters and
  MCP visibility. No host, credential or grant is supplied. Import the generated disabled definition
  as described above. Preserve `connector_version`. SDK definitions are pinned to that version.
  A missing package, mismatched version, changed method, renamed tool, changed route or change
  from write to read blocks execution. Review and reconfigure the binding when upgrading.
- **Knowledge** uses the existing Custom REST sync pipeline. Pass the generated source configuration
  to the workspace's normal source configuration flow. The template maps record ID, title,
  revision and body, and defaults to restricted visibility. Give the acting role only the
  required grants. Verify retrieval with a permitted and an excluded member.
- **MCP** exposes only explicitly opted-in routes via `rest_operations` and `rest_call`.
  The operation name is `rest__team_feed__list_items`. Workspace membership, session capabilities,
  the phase, tool policy and the operation's grants all still apply.
- **Actions** use POST, PUT, PATCH or DELETE. The example includes a disabled POST. Approval,
  write scope, execution class and auditing remain with Octryx. A package cannot grant itself
  write access. Test first using a controlled destination.
- **Events** use the existing watcher with provider type `sdk.team_feed`. Set the scope and
  webhook authentication on the watcher. The example reads `event.type` and `event.id`.
  Deduplication, retry and rule evaluation use the normal event pipeline. Incoming scope fields
  cannot change the watcher's configured scope. Missing event adapters reject events.

## Bundled providers

Each directory under `backend/app/connector_packs` declares one native contribution. Some
packages own shared capabilities, such as Git repository sync or multi-provider CI tools.
Native providers are trusted Python extensions tied to a compatible host. Keep their clients,
tool schemas, validation, scope checks and action handlers in the provider. Use the manifest
for discovery. Shared services, authorization and persistent records remain in the host.
Files in a provider's `runtime/` mirror the public import paths below `app/`. Only installed
providers contribute to these namespaces. Never add a second implementation at the same path.
For optional dependencies, declare `requires_any` and check the selected backend before
importing it. The wheel builder rejects incomplete selections. At runtime an unsatisfied
provider stays inactive and emits a warning. Missing handlers of an installed manifest are errors.
Use `tool_requires_any=(("detail", ("archive", "store")),)` when a particular tool needs
one of several backends. Keep the matching schemas and policy limited to the active tools.
The SDK filters tool targets, MCP entries, normalizers and governed reads together.

Keep optional contributions with the provider, including the following files when needed.

- `catalog.py` holds the ordered tool names generated by `scripts/generate_tool_catalog.py`.
- `tool_groups.py` contributes enum members and ordered tool sets. Each referenced name
  must also exist in the installed catalog.
- `policy.py` supplies activation aliases, configuration keys, labels, risk, execution effects
  and evidence metadata. Manifest tools inherit their provider owner unless explicitly mapped.
  Installation alone does not grant a workspace permission to call a tool.
- `runtime/services/design_delivery_sync/<key>_fetch.py` contributes a delivery source.
  Workflows referencing a removed source require reconfiguration. Never silently select
  another provider to replace it.

Build host and packages from the same revision. Verify a bare host, each package with its
minimum dependencies, and a full installation. Persisted accounts can still be unlinked
after removal. Do not use a dormant account to authorize network requests.
A provider with `repository=True` names its `repository_host`, an object with `label`, `position`, `web_host`,
`clone_url`, `list_files` and `pull_requests`. Set the last two to `None` when the provider lists no files or
does not refresh pull requests. The host's `services/secure_work/repositories/hosts.py` holds the protocols.

From `backend`, with the locked build dependencies installed, build all wheels or a named subset.

```sh
python scripts/build_connector_providers.py all --offline --out-dir /tmp/provider-wheels
python scripts/build_connector_providers.py jira --offline --out-dir /tmp/one-provider
```

Development uses the source directories. The container build replaces them with independently
installed wheels discovered via `octryx.providers`. Install a provider once, as a directory or a
wheel. Duplicate provider keys or tool names are configuration errors. Keep the shared settings
module in the host. Use the Docker build argument `OCTRYX_PROVIDERS` to select native wheels.
The default is `all`. Set it to `none` for the base host or a comma-separated list such as
`jira,confluence`. Include supporting packages explicitly. Changing this baked-in selection requires
rebuilding and restarting the image. A trusted server-only wheel can also be installed in a
separate operator directory without an image rebuild. See [the local example](examples/fieldnotes/README.md). The same argument selects both the native wheels and the browser
modules. An installation without providers still includes the shared settings, storage adapters,
generic screens and code for reading historical data. A selection is not a data purge.
Disabling or uninstalling a provider does not delete its data. Stop its schedules and watchers first.
For independent integrations, prefer the narrower `octryx.connectors` interface described above.

To verify a clean host, start with an environment without installed native wheels. Build the
wheels in a fresh directory and run the following from `backend` using the host test settings.
The probe hides the source packages and checks a fresh process for each selection.

```sh
for selection in none jira servicenow confluence jira,servicenow,confluence; do
    python tests/services/secure_work/probe_provider_wheels.py /tmp/provider-wheels "$selection" || exit 1
done
```

Run `python -m unittest discover -s connector-sdk/tests` and the host tests
`tests/services/rest_connector/test_sdk_packages.py` and
`tests/services/secure_work/test_provider_packages.py` before distributing a package.

## Validate trusted provider extensions

Use `octryx-connector provider check` in the target Python environment for all installed
`octryx.providers` wheels, or append one entry-point key. Missing requested packages, duplicate
keys or tools in the selection, unsupported contract versions, missing exports and incompatible
hook signatures cause a nonzero exit. The check imports trusted Python modules and does not
call their operations. Use the matching host dependencies and settings. A structural check
cannot establish authorization or the correctness of a provider's decisions.

Package tests can call `octryx_connectors.contracts.validate_provider(PROVIDER, __name__)`
from the package root. This strict preflight is separate from lazy runtime discovery, which
can ignore a newer contract version. Existing REST connector commands are unchanged.
[Field notes](examples/fieldnotes/README.md) demonstrates five contracts, offline install,
a host test, and safe removal. The native CLI stages one trusted wheel per dedicated path.

## Optional contributions

A trusted native connector can implement multiple SDK contracts. Each consumer owns the
contract and requests an exact version. The host only resolves installed packages. Adding
another implementation of a supported contract requires no host registration.

```python
from octryx_connectors import Extension, Provider

PROVIDER = Provider(
    key="reports",
    label="Reports",
    extensions=(
        Extension("knowledge.source", "documents"),
        Extension("review.specification", "specifications"),
        Extension("workflow.rules", "rules"),
    ),
)
```

Each module is a direct child of the provider package. The default contract version is 1.
A consumer calls `provider_modules(point="review.specification", version=1)` in its host
adapter. No SDK imports another SDK to register itself. A new contract needs a consumer,
tests and a documented interface. A declaration alone cannot add behavior to an SDK.
An unknown version is ignored. Duplicate contracts and missing declared modules fail
validation. In packages without declarations, existing v1 hook filenames still work.
When migrating, list all hooks together. Do not declare a Knowledge source twice.

The restricted `octryx.connectors` REST contract keeps its existing feeds and operations.
These Python hooks belong to operator-installed `octryx.providers` packages only. They
are trusted code, not a sandbox. Never grant a workspace access just by installing a module.

| Contract | v1 interface |
|---|---|
| `tools.policy`, `tools.catalog`, `tools.groups`, `tools.definitions` | Policy fields, `DOMAINS`, `ENTRIES` and `DEFINITIONS` |
| `connections.settings`, `connections.descriptor`, `connections.errors`, `connections.accounts` | `PRESET`, `DESCRIPTOR`, `SENTENCES` and `PLATFORMS` |
| `events.alert`, `events.normalize` | Alert `SOURCE` and `normalize(payload, watcher_scope=...)` |
| `channels.reply` | A `COMMENT_TOOL` and an explicit opt-in decision from `decide(config)` |
| `knowledge.router`, `knowledge.records` | A connection `router` or synchronous `extract(text, cite, profile, pattern)` |
| `work.personal`, `work.eligibility` | Account selection and `has_acceptance(item)` |
| `review.tickets` | Async `projects(db, project_id)` and `fetch(db, run, key)`. Ambiguous matches do not trigger a fetch. |
| `workflow.start` | `SOURCE` matching the provider key, `PROJECT` pattern, `LABEL`, async `read`, `scope`, `create` and `link` |
| `workflow.webhook`, `workflow.documentation` | Event filters and reader, or publication settings, scope validation and content digest |
| `knowledge.source` | Export the sync adapter `KIND` with its scope validation |
| `review.bot`, `review.events`, `review.specification` | Export `BOT` and `COMMENTS`, `READER`, or async `read_pages`, respectively |
| `workflow.rules`, `workflow.scm`, `workflow.watch`, `workflow.tickets` | Provide rules, repository tools, watch reader or ticket operations |
| `work.events`, `work.fields` | Supply event mappings or stored field aliases |
| `code_intelligence.evidence` | Pure `locate(ticket, remote, selected)` returns a hashable target or None. Async `read(db, user, workspace, targets)` authorizes and reads that batch. `source_url(target)` builds the link from the verified target. |

The registry loads contributions from active packages. A capability describes support. A
workspace grant, the caller's permission and the connection policy still govern each operation.
Keep discovery free of network and database calls.

A saved workflow confirmation retains its original provider key. Legacy confirmations use the
original source identity. Removal must never retarget a pending write. Keep receipt slots, API
field names and database identifiers stable for upgrades. Removing a package does not erase
records or revoke credentials in the upstream system. A browser contribution still requires a
matching frontend build. The server-only example needs a restart of consuming processes.

Run the host contract gate from the backend directory. It validates each bundled provider
and checks that a removed provider cannot silently redirect writes.

```sh
python -m pytest tests/services/secure_work/test_provider_installation_contract.py
python -m pytest tests/services/secure_work/test_example_provider.py
```

| Package module | Responsibility |
|---|---|
| `workflow_rules.py` | Capabilities, action context and watch conditions |
| `workflow_scm.py`, `workflow_watch.py` | Repository actions and inbound event interpretation |
| `workflow_tickets.py` | Ticket reads, writes and confirmations |
| `runtime/services/workflow_runs/platform/<key>_ci.py` | A `CI` object with status vocabulary and read functions |
| `pull_request_events.py`, `review_bot.py` | Parse pull requests and review commands for this provider |
| `review_spec.py` | Read linked specification pages within workspace permissions |
| `work_events.py` | Incident types and optional service desk source mapping |
| `work_fields.py` | Public compatibility aliases for installed providers |

Use neutral field names in new Work requests. An explicit empty list clears a selection even if
an older client also sent an alias. Old SQL column names, audit keys and confirmed write slots
are durable. Renaming a slot could replay a completed external write. Removing a provider must
leave these records readable without reactivating its actions or resolving another connection.

### Provider-owned defaults

Register only the extension points your package implements. The host resolves these v1
contracts from installed manifests. Test the wheel in a fresh interpreter both alone and
with the other providers you support.

| Extension | Contract |
|---|---|
| `connections.signin` | Supply the provider `KEY`, ordered `MODES` mapping modes to principal and secret field names, and `LABELS`. Use a null principal for bearer tokens. An optional `url_problem(url)` requires `URL_ERROR`. |
| `knowledge.origin` | Implement `container(external_id, scope)` and optionally `instance(read_base)` for source identity. |
| `knowledge.records` | In addition to `extract`, optionally contribute `TICKET_TYPES`, `matches_issue(key, url)` or `scoped_patterns(scopes)`. Keep matching scoped to the selected workspace. |
| `knowledge.read_search` | Declare an origin-relative `SEARCH_PATH` on the configured connection. |
| `tools.policy` | Supply tool groups and optional `SEED_BINDINGS` from logical names to actions. Duplicate mapping keys fail resolution. `SEAT_ANALYSIS_TOOLS` must be a subset of the manifest's MCP tools. |

A policy contribution does not grant access. Check workspace permissions and connection
scope when executing the operation. Removing a provider must also remove its active
suggestions, tool registrations and configuration forms. The host keeps historical storage,
wire formats, safety restrictions and completed write receipts under `app/compatibility`.
Do not add new integration behavior there. Preserve published workflow checksums.

### Browser modules

Run `npm run providers:check` from `frontend/chat` for in-memory production builds with no
providers and each tested provider alone. The checks cover desktop and mobile entries,
imported provider modules and emitted text.
The test leaves the installed frontend intact.

Use the same key as the native manifest. The UI discovers default exports by filename.
The registries live alongside the areas they extend under `frontend/chat/src/`.

| Directory | Optional entries |
|---|---|
| `providers/<key>/` | `brand.tsx`, `facts.ts` |
| `features/providers/<key>/` | `knowledge.ts` |
| `admin/providers/<key>/` | `knowledgeUi.tsx`, `model.ts`, `signinFields.ts`, `access.ts`, `limits.ts`, `ui.tsx` |
| `chat/providers/<key>/` | `chat.tsx`, `work.tsx` |

Only provide the parts you implement. Keep optional imports inside the
pack. Shared screens use the corresponding registry. Maintain the static full registry for
direct TypeScript imports outside Vite. The provider registry test checks parity.

From `frontend/chat`, run the following against the same checkout as the backend.

```sh
npm run providers:sync
node --import ./tests/unit/register-ts.mjs --test tests/unit/providerPacks.test.mjs
OCTRYX_PROVIDERS=none npm run build -- --outDir /tmp/octryx-ui-none --sourcemap
```

An import from an excluded pack fails the build. Check the source maps for provider-specific
files outside the pack directories as well. Shared localization and stored wire names can
still mention old integrations. Only advertise an action after checking the server's installed
capabilities. Run the application and the browser build from the same selection.

## Public modules

- `octryx_connectors` exports Extension, Connector, WorkFeed, Item, Operation, KnowledgeFeed, Events, Provider, discovery and API metadata.
- `octryx_connectors.provider` exports Extension, Provider and resolve for trusted native adapters.
