# From a change to its supporting evidence

A commit reference identifies a possible source. An exact match identifies the work item. Only
a quoted passage can show what the item says about the problem, cause or decision. The description
may have changed since the commit. Treat it as evidence from the available version. A link alone
does not establish why the author made a change.

## What works out of the box

The SDK runs offline. Octryx normally matches references against synchronized Work records in the
current workspace. Repository hosting and issue tracking are independent. For example, a commit
on GitLab can cite a Jira key.

| Source | Example reference | Scope to preserve |
| --- | --- | --- |
| Jira | `APP-123` or a `/browse/APP-123` link | Key and instance when specified |
| ServiceNow | `INC0012345` or a record link | Number or native `sys_id`, instance and record type when given |
| GitHub | `acme/shop#7` or an issue URL | Host, owner and repository |
| GitLab | `team/web/shop#7` or a `/-/issues/7` link | Host and full project path including subgroups |
| Bitbucket Cloud | `https://bitbucket.org/acme/shop/issues/7` | Workspace and repository on bitbucket.org |
| Azure Boards | `AB#7` or a `/_workitems/edit/7` link | Organization and project from the verified context |
| Octryx | `APP-123` | Unique platform record in the workspace |

Resolve `#7` relative to the **originating repository**. Never borrow a different selected
repository's remote. In particular, a number in Bitbucket Server or Data Center history does
not by itself identify a Cloud issue, pull request or Jira ticket. Prefer qualified links when
several trackers use the same keys.

## Integrate the SDK

Extract references from each commit before discarding the message. Keep the revision, file and
repository together. Use lookup keys only to fetch candidates. The example checks a stored URL
against the same reference from two repositories.

```python
from octryx_code_intelligence.history import issue_references
from octryx_code_intelligence.source_resolution import matches_source, scoped_keys

origin = dict(provider="github", remote_url="https://github.com/acme/shop.git")
other = dict(provider="github", remote_url="https://github.com/acme/api.git")
reference, = issue_references("Fixes #7")
assert "acme/shop#7" in scoped_keys(reference, **origin)

record = dict(
    source_key="7", source_type="github", source_instance="default",
    source_project_key="acme/shop", source_url="https://github.com/acme/shop/issues/7",
)
assert matches_source(reference, **origin, **record)
assert not matches_source(reference, **other, **record)
```

The host must restrict candidates to readable records in this workspace. For ServiceNow links
also query the native record ID. Check every candidate, then count distinct matching records.
Use exactly one match. Multiple matches are ambiguous even if their titles agree. Leave the
reference unresolved and skip remote lookup in that case.

## Octryx runtime

`POST /api/v1/workspaces/{workspace_id}/repositories/code-graph/change-impact` enriches change
history for a signed-in user with Work access. API keys can retrieve graph data without this
enrichment. A synchronized match supplies `work_item_id`. A live issue can supply `source_url`
without a local ID. Follow the source and check each `rationale` entry's `kind`, `quote` and
one-based `line`. Quotes appear once per item in a response. Check whether the cited commit
is earlier file history or part of the selected change.

Only GitHub.com has an on-demand reader for missing issues. It requires a selected, authorized
target repository, an unambiguous active connection and tool permission. Cross-repository links
require the target to be selected too. Authorization precedes cache use. Cached answers are
scoped to the workspace, user, connection and target for 120 seconds. Each request can read up
to ten uncached issues. Redirects and pull requests are rejected. Other systems require sync.

## When evidence is missing

1. Check the indexed revision and file history. Existing snapshots without references need a
   new revision or a forced history refresh by the host (`refresh_snapshot_graph` with
   `force=True`). Reopening the graph does not backfill history.
2. Check the commit text. Extraction keeps up to 20 distinct references per message. History
   coverage depends on the adapter. GitHub.com sync samples up to five commits per file across
   up to 500 files with authentication or 20 anonymously.
3. Check workspace access, tracker sync, origin remote and stored identity. Resolve duplicate
   or conflicting records at the source. Never choose the first database result.
4. Check request limits and `insights_unavailable`. Work lookup considers up to 100 references
   and 1,000 keys. More than 1,000 candidates skips enrichment to avoid deciding on partial data.
5. If the item is linked but no quote appears, check the first 8,000 description characters
   for explicit reasoning. An empty result can be correct. Never invent a cause from the title.

## Add a tracker

```python
import re
from octryx_code_intelligence.source_resolution import BUILT_IN, KeyTracker, SourceResolver

desk = KeyTracker("desk", frozenset({"desk"}), re.compile("DESK[0-9]+"))
resolver = SourceResolver((*BUILT_IN, desk))
assert resolver.lookup_keys("DESK42") == ("DESK42",)
```

Use that instance's `lookup_keys` and `matches` in the host. Module-level helpers still use the
built-ins. Implement `SourceSystem` for richer identity rules. If the syntax is new, extend
commit extraction separately and test the entire path through snapshot storage. Supply a sync
adapter or a separately authorized reader. Registering a matcher creates neither.

Before enabling a connector, verify a correct match, the same number in another repository,
a conflicting host, duplicate records, denied access and a source without a reason. For live
readers also check revoked access after a cache hit and unavailable upstreams. Record live
acceptance separately from tests with simulated HTTP. Keep private examples outside the SDK.
