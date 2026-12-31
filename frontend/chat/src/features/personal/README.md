# Personal priorities

Open the workspace home sheet or select a workspace on the phone Home tab.
The all-workspaces phone view keeps its existing inbox. The desktop contribution
uses the Foundry workspace.home slot. The phone opens its own chat, run and
task pages and shows evidence inline.

The companion can request the initial attention list with
`X-Octryx-Defer-Signals: 1`. Clients without this header keep the combined
response. The workspace view reads two independent, private resources.

- GET /api/v1/attention/personal?workspace_id=… returns decisions, paused
  runs, overdue and upcoming work, active runs and other assignments. Each
  row carries the reason for its position. A run supersedes its task. A
  decision supersedes the run. A calendar date is displayed without a time.
  The service scans eligible tasks, runs and session decisions in batches.
  Each source retains up to 100 ranked candidates after permission checks.
  The combined view shows up to 50 cards and marks omissions. Work items
  and Runs open the corresponding workspace lists.
- GET /api/v1/attention/personal?workspace_id=…&decision_after=0 opens the
  decision list. Pass the returned next value, URL encoded, until it is null.
  The first cursor is nonempty because the desktop removes blank query values.
  The detail list includes individual pending requests grouped on the summary.
  Every page rechecks access. Data is live, so refresh after a deadline changes.
- GET /api/v1/attention/signals?workspace_id=… returns evidence for changes.
  Partial results are marked. The observation time, when available, belongs
  to the evidence. Otherwise the UI labels the time it checked for updates.
  Hiding a fingerprint for seven days affects only the viewer. Material
  evidence changes can produce a new fingerprint.

Both endpoints require interactive access and recheck workspace scope.
On a phone only the two exact GET paths and the existing dismissal request
are needed. Ownership and authorization of decisions remain with the source
module. Never infer permission to act from a displayed card.


## Connector contract

Store an explicit due date in source_fields_json.due_at. Shared intake adapters
can pass _due_at to the upsert pipeline. A null value clears the stored deadline
and omission leaves it unchanged. The accepted forms are an ISO calendar date
or an ISO timestamp with a UTC offset. Calendar dates stay due through the UTC
day. Timestamps are normalized to UTC and displayed in the viewer's timezone.
The next three days count as due soon. Sprint ends are never inferred.

The Jira adapter requests duedate and can still read older raw payloads.
ServiceNow Table API reads the UTC value alongside the display value.
Scripted endpoints must return a date or an unambiguous instant. Other
connectors can use the same contract. A new adapter does not populate
historical records until their next synchronization.

## Assignment and coverage

Personal priorities and change checks match a trimmed username or email
without regard to case. An active claim counts only for its holder, item and
workspace. Release or expiry removes that reason on the next read. Independent
reasons such as a workflow or an administrator's deployment watch may remain.

An explicit linked identifier takes precedence over a coincident local
username on its platform. Assignment via a verified alias requires the
same workspace, connector lookup and connection ID. Only a route that
returned the identifier qualifies. When the router uses `default` for a
named connection, the check records its concrete ID. The alias counts on
subsequent reads only while it still points to the verified connection.
The current sync configuration determines
the connection, since the original source instance can survive a reroute.
Items without a sync configuration use their source instance. Missing or
inconsistent sync configurations cannot establish a match.

The task list can still use a saved preference or an earlier lookup without
route information when imported items have exactly one connection for that
source in this workspace. Failed lookups do not count. Change discovery
requires a positive routed check. Recheck a saved link through the existing
account verification action. A new check replaces the previous result, and
changing the identifier clears it. Lookup confirms existence, not ownership.
Access checks and active claims remain independent. The identity key is the
connection ID. Operators changing the target behind an existing ID should
recheck the account. This feature does not create additional account slots.

The signals response may include `partial: true` and a list of `reasons`.
`limit` indicates a bounded selection, `repositories` a repository set above
the supported size, `timeout` an exhausted time budget and `source` an
incomplete check or unavailable evidence. Keep usable cards visible even
if another check fails. Unknown reason codes use generic copy. The time
budget is checked between operations. A slow operation may finish later.
A refresh checks the latest selection again and does not page through history.
