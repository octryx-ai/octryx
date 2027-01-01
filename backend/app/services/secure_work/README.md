# Secure Work

Work Items, their intakes, change plans, coding runs, pull request records and the write-back of Work states to the
source tracker. Each tracker and repository host lives in its connector pack; without the pack, this package names no
source, repository connection or pull request host.

## Invariants

- A Work Item or related row of a Workspace outside the caller's scope answers the same 404 as a missing one
  (`access.require_work_item_scope`, `related_rows.load_related`).
- A transition whose workflow belongs to another Workspace than the item's is refused, also when the user ACL is
  skipped (`workflow_access.require_workflow_scope`).
- An intake insert that collides with an item of another Workspace is refused (`workspace_immutable.insert_source_item`).
- A review event never keeps a decision record the caller sent, and the reviewer gate counts only that server-written
  record (`review_feedback.py`, `coding/coding_review_evidence.py`).
- A generic REST write-back that no person decided is only proposed, never sent (its pack's `write_back.py`).
- A write-back to an issue outside the connection's project allowlist sends no request (the tracker pack's state sync).
- A transition preview and an intake read hold no transaction while the tracker answers. A caller
  with uncommitted changes keeps its transaction; the read never commits them (`tracker_read.py`).
- A recorded pull request whose provider is not installed is refused as `provider_unsupported` and stays as recorded
  (`repositories/hosts.py`).
- After such a read, access, the item, the workflow or the intake's settings are checked again before anything is stored
  (`transition_preview.py`, `intake/settings_check.py`).
- A login page or an answer without the expected list is a refusal, never an empty listing (`tracker_read.py`).
- A work note is posted only on a confirmed request, never with text the secret scan flags (the pack's `worknote.py`).
- An Epic's progress is derived only from its children's recorded events (work state, latest run, pull request
  record, CI), first matching rule wins, and the derivation writes nothing (`epic_progress/rules.py`).

## Interrupted writes

A tracker write reserves an action before sending. The action records the individual steps. If a response
is lost, inspect the source before reconciling the result. A confirmed step prevents releasing the action as
unsent. A matching delivery receipt can finish the local transition after rollback without contacting the
tracker again. An emergency stop blocks new dispatches while allowing that local recovery. A stop cannot
recall a request already in flight.

Plan generation has no chat session. Its usage is recorded in the plan audit trail. Billed answers rejected
during parsing or after a conflicting edit leave a separate refusal record, without persisting answer text.

## Optional Work integrations

Local items use `platform`. An installed adapter, a named connection and a Knowledge source
grant no Work activation. Save a Work intake in the intended Workspace, preview its settings,
then enable it. A deliberate setup preview can read the source before enablement. New drafts
default to `dry_run_only` for write-back. Set `how.sync_mode` to `execute` to allow writes,
or explicitly to null to follow the workflow policy. Omitting it on edit preserves the setting.
Existing intakes retain their stored policy. Status moves without a workflow require an explicit
`execute` on the intake. A connector can impose further restrictions.

Disabling stops future runs and dispatches. It cannot recall requests already sent. Stored items
keep their Workspace, history and source references. Reimport unbound historical items through
their own intake before using remote actions. Removing an adapter does not delete its configuration.

### Register an adapter

Use a trusted Python package installed in the API and worker environments. Octryx loads package
code in its own process. Never accept an import path from a Workspace. Publish this package metadata.

```toml
[project.entry-points."octryx.work_sources"]
sample_tracker = "sample_provider.manifest:ENTRY"
```

In `sample_provider/manifest.py`, declare the implementation without opening a connection.

```python
from app.services.secure_work.intake.registry import GENERIC_SYNC_TASK_TYPE, SourceEntry

ENTRY = SourceEntry("sample_tracker", "Sample tracker", GENERIC_SYNC_TASK_TYPE, "sample_provider.adapter:SOURCE")
```

Export an instance implementing `intake.protocol.WorkIntakeSource` as `SOURCE`. Keep import,
construction and capability checks free of I/O. Implement `ConnectionListingSource` for custom
connection discovery. Use the shared intake pipeline for scoped reads and recheck settings before
storing results. A read-only adapter omits all three `WriteBackSource` methods. A writing adapter
implements all three, consumes `source_sync_preview` and uses `action_transport.send_effect` for
each external effect. Optional `TransitionCheckSource` can veto a transition. `CategoryMoveSource`
supports moves without a workflow. Both `unattended_write_back` and `close_by_category` default
to false. Test the installed package against the host version before enabling it in a Workspace.
