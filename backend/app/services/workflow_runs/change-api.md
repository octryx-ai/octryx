# Reviewing the recorded changes of a run

Both reads require access to the workflow run and its repositories. API keys also require source-control read access. Successful responses are private and must not be cached.

## Select repositories

Request `GET /api/v1/workflow-runs/{run_id}/change/repositories`. Use the returned repository IDs, never a repository name, path or Git ref. A repository may be readable without any change record. When `complete` is false, the traversal limit prevented an exhaustive inventory.

## Read the diff

Request `GET /api/v1/workflow-runs/{run_id}/change`. Supply one `repository_ids` query parameter per selected repository, up to 20 distinct IDs. Omit `expected_revision` on the first request. The response includes the run ID, an opaque revision, completeness, the number of readable repositories in the inventory (`repository_count`), and the selected checkouts.

A checkout identifies one repository and one run. The service reads recorded commits or a device-reported patch. A missing checkout, restricted path, truncated hunk or unavailable source is not evidence of an empty change. Preserve these distinctions in the review.

## Refresh and review

Recheck the same selection with the returned revision as `expected_revision`. Changes to the accessible inventory, completeness or selected records invalidate the view. On HTTP 409 with `change_view_stale`, keep the old review separate, refresh the inventory explicitly and request a new view. Attach feedback only to its original run, repository, revision and path.

For impact analysis, match the indexed commit to the checkout head or base. Use the path from that same side of the diff. A graph index-run identifier cannot substitute for a commit.
