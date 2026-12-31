# Octryx Plugins SDK

The Python distribution is `octryx-plugins`. Import `octryx_plugins` with
Python 3.12 or later. The SDK uses only the standard library. It does not
start a server or require a database.

## Public modules

A host may import the names in `__all__` of the modules listed here. Every other module is internal
and can change without notice.

- `octryx_plugins`: plugin and channel contracts, manifest checks and event publishing
- `octryx_plugins.base`: the plugin and channel classes on their own
- `octryx_plugins.delivery`: signature header names and signed requests
- `octryx_plugins.events`: event validation, limits and refusal codes for a receiving host
- `octryx_plugins.events_version`: schema versions of declared and stored events
- `octryx_plugins.integrations`: manifests, settings and catalog of integrations a host ships itself
- `octryx_plugins.lifecycle`: comparison of plugin contributions
- `octryx_plugins.manifest`: manifest model, issues and shared name patterns
- `octryx_plugins.manifest_parse`: checks for a decoded manifest

## Publish an event

A publisher can check a decoded `octryx-plugin.yaml` mapping and prepare
a signed request. The host reads YAML. An authoring tool may use its own
decoder. The following example takes the installation secret from the caller.

```python
from octryx_plugins import API_VERSION, parse_manifest, prepare_event


def delivery(secret: str, delivery_id: str, occurred_at: str):
    manifest = parse_manifest({
        "apiVersion": API_VERSION,
        "id": "example.queue",
        "name": "Queue",
        "publisher": "Example",
        "version": "1.0.0",
        "contributes": {"triggers": [{
            "type": "entry.received",
            "title": "Entry received",
            "subject_kind": "entry",
            "schema_version": 2,
            "accepts": [1],
            "fields": ["priority"],
        }]},
    })
    return prepare_event(manifest, {
        "id": delivery_id,
        "type": "entry.received",
        "schema_version": 2,
        "occurred_at": occurred_at,
        "subject": {"id": "entry-42"},
        "data": {"priority": 3},
    }, secret=secret)
```

Pass an ISO 8601 timestamp with a UTC offset. POST the returned bytes and
headers to `/api/v1/plugin-events/{installation_id}` using HTTPS. Do not
serialize the payload again. Keep credentials outside manifests and logs.
For a retry, keep the event ID and content stable and refresh the signature
with `event_headers(body, secret=secret)`. Generate a new ID for a new event.
The host deduplicates accepted events while their outbox records exist.
Changing the schema version does not create a new identity.

`ManifestError.issues` reports manifest problems. `PluginEventRefusedError`
provides the HTTP status, code and message for a rejected event. Event IDs
and subject IDs are limited to 200 characters, trigger types to 40. Excess
characters are refused. Omitted schema versions mean version 1. Use
`accepted_versions(trigger)` to inspect compatibility before a rollout.

## Host integration

New extensions import the contracts from `octryx_plugins`. The earlier paths `app.plugins`, `app.plugins.core`
and `app.plugins.core.base` keep naming the same classes for existing extensions.

Use `contribution_changes(current, proposed)` with pairs of contribution
kind and key to preview retained, added and removed entries. The host
checks ownership, conflicts and permissions before applying any change.

Trusted Python extensions can implement `BasePlugin` or `ChannelPlugin`.
`PluginMetadata` describes a plugin and `PluginToolDefinition` describes
its tools. These interfaces do not grant permission to install code or
execute tools. Channel credentials, registration, startup and shutdown
remain the responsibility of the host. An uploaded package is declarative.
It cannot load arbitrary Python through its manifest.

On the host, register a trusted channel class during startup with
`app.plugins.plugin_manager.register_channel_class(plugin_id, channel_class)`.
Registration is local to the manager. Register in each process that needs
the channel before configuration is applied. Bundled channel IDs are
reserved. An installed Python distribution is never loaded automatically.

Declare tool risk explicitly. For write and admin tools, unspecified
`mutates_state` and `audit_required` default to true. Those flags do not
override the host's approval policy.

## Describe a trusted integration

A host can offer integrations that are part of its own code. Each one has a
manifest with its capabilities, the permissions it needs and its public
settings. This complements installed plugin packages.

```python
from octryx_plugins.integrations import IntegrationCatalog, IntegrationManifest, Setting

manifest = IntegrationManifest(
    key="example.line-length",
    name="Line length",
    version="1.0.0",
    capabilities=("review.check",),
    permissions=("review.diff.read",),
    settings=(Setting("max_length", "integer", "Longest allowed line", 120),),
)
catalog = IntegrationCatalog([manifest])
settings = catalog.get("example.line-length").configure({"max_length": 100})
```

Setting kinds are `string`, `integer` and `boolean`. Values are never
converted: `"100"` and `true` are not integers. `configure` adds defaults
and refuses unknown keys. Invalid manifests, settings and duplicate keys
raise `ValueError`. Messages do not repeat the refused setting value.

`manifest.digest` is a SHA-256 over all manifest fields, including the order
of lists. Store it with the permissions a user accepted and ask again when it
differs. A manifest does not grant permissions or load code. The host checks
consent and runs the integration. Settings are public, so do not declare
credentials as settings.

## Run the tests

Run the standalone tests against an installed wheel from this directory
with `python -I -m unittest discover -s tests`.

## Use the workspace catalog

The host ships two local review integrations. Both are off until a workspace
admin or owner enables them. Both read added lines in a Git patch. They do
not contact another service.

| Key | Effect on a code review |
| --- | --- |
| `octryx.conflict-markers` | Reports unresolved Git conflict markers as blocking findings. |
| `octryx.trailing-whitespace` | Adds one advisory note per affected file. |

Both accept the Boolean setting `enabled_in_tests`, which defaults to true.
They apply to code reviews, excluding document and design reviews. The
catalog is separate from external application accounts, API keys and
uploaded plugin packages. Upgrading the database to
`a0034integration_catalog` creates an empty workspace configuration table.
Run the migration before starting the new worker.

Workspace members can read the catalog. Use an authenticated Octryx
session for these requests. Set `base` to
`/api/v1/workspaces/{workspace_id}/integration-catalog` and `item` to
`{base}/octryx.conflict-markers`.

1. Read `GET {base}` for the list or `GET {item}` for the current record.
   Review the manifest, version, settings and permissions. Settings are
   visible to members. Never put credentials in them.
2. Send `PUT {item}` with the reviewed manifest digest and the exact
   permissions. The following body illustrates first activation. Replace
   the digest with the value you reviewed in `manifest.digest`.

   ```json
   {
     "enabled": true,
     "expected_revision": 0,
     "manifest_digest": "<reviewed digest>",
     "permissions": ["review.diff.read"],
     "settings": {"enabled_in_tests": true}
   }
   ```

3. Verify that `state` is `ready`. For subsequent writes, include
   `expected_id` from `entry_id` and `expected_revision` from `revision`.
   Send the complete settings object to replace settings. Omit it to
   reuse stored values. For a changed manifest, inspect and approve the
   new digest and permissions before enabling it again.
4. To disable, send `enabled: false` with the two concurrency fields.
   This withdraws permissions. To remove the stored settings too, send
   `DELETE {item}?expected_id={entry_id}&expected_revision={revision}`.
   A conflict means you must reload and review the current record before
   making another change. Removing and recreating a record changes its ID.

An enabled review integration in state `changed`, `missing`,
`invalid_settings` or `unhealthy` cannot approve a review. Restore the
provider, correct the settings, renew consent or explicitly disable it
before resuming. The worker reads the current configuration on each
review. Audit entries describe changes without recording setting values.

## Register a trusted check

A host that already has a configured session factory can register the
line-length example above on first bootstrap. Install the same trusted
code on every API and worker process. The provider receives public settings
and the check receives the review request. Neither the API nor the manifest
imports code by name. Use a new version when the implementation changes.

```python
from app.runtime_bootstrap import bootstrap_platform_runtime
from app.services.integration_catalog.registry import IntegrationProvider
from octryx_review import CheckResult, Issue, added_lines


class LineLength:
    key = manifest.key

    def __init__(self, values):
        self.limit = values["max_length"]

    def check(self, request):
        return CheckResult(tuple(
            Issue(self.key, "low", path, number, "Line exceeds the configured length.", "Split the line.")
            for path, lines in added_lines(request.diff).items()
            for number, line in lines.items() if len(line) > self.limit
        ))


def check_settings(values):
    if values["max_length"] < 1:
        raise ValueError("The line length must be positive.")


def start(session_factory):
    provider = IntegrationProvider(manifest, review_check=LineLength, check_settings=check_settings)
    return bootstrap_platform_runtime(session_factory, integrations=(provider,))
```

Provider code runs inside the host process with its privileges. Register
only reviewed code. Declared permissions record consent and do not sandbox
Python. The [Review SDK](../review-sdk/README.md) describes patch coverage,
severity and revision checks.
