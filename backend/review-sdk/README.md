# Octryx Review

Review a fixed revision locally or as part of a workflow. The Python package requires Python 3.12 or newer and uses the standard library only. It does not open a repository, load plugins, contact a model or post a comment on its own.

## Public modules

- `octryx_review` exposes the common request, report, finding and verdict types.
- `octryx_review.engine` runs the supplied checks and validates issues against added lines in a unified Git patch.
- `octryx_review.verdict` parses model answers and stored review records, including suggestions and replies.
- `octryx_review.mechanical` classifies mechanical changes using a host-provided change source.

Only the names listed in each public module's `__all__` are supported.

## Try the import check

From a repository checkout with the SDK installed, run the example against two commits. Replace the path and module with the boundary you want to enforce.

```sh
python backend/review-sdk/examples/import_boundary.py HEAD~1 HEAD \
    --path backend/review-sdk/src --source-root backend/review-sdk/src --forbid app
```

The example resolves both revisions, reads source from Git, and checks additions without importing the reviewed Python. It returns JSON and exits with 0 for `pass`, 1 for `changes`, and 2 for `incomplete`, and 3 for invocation errors. A pass covers just the selected rules, paths and revision. Dynamic imports and paths without parseable source can limit coverage.

## Add a check

Implement a stable `key` and a synchronous `check` method. Hosts choose the enabled checks explicitly. Keep the set of required keys separate so a missing check cannot be silently dropped.

```python
from octryx_review import CheckResult, Issue, ReviewRequest, added_lines, review


class ConflictMarkers:
    key = "conflict-markers"

    def check(self, request: ReviewRequest) -> CheckResult:
        findings = []
        for path, lines in added_lines(request.diff).items():
            for number, text in lines.items():
                if text.startswith("<<<<<<< "):
                    findings.append(Issue(self.key, "high", path, number,
                                          "Unresolved merge marker", "Resolve the conflict and remove the marker."))
        return CheckResult(tuple(findings))


def assess(base, target, patch, current):
    request = ReviewRequest(base, target, patch)
    return review(request, [ConflictMarkers()], required=("conflict-markers",), current_revision=current)
```

Supply the exact unmodified patch for the named revisions. Set `truncated=True` if the host omitted content. The engine can detect malformed hunks but cannot infer that a complete file or hunk was omitted. Use `CheckResult(complete=False, reason=...)` for insufficient coverage. Only attach issues to lines added by the patch. Keep private content out of errors and issue messages.

The host owns permissions, model access, retries, persistence and publication. Pass a fresh revision to the engine and compare the target again before publishing. A run without a current revision cannot establish freshness. An incomplete check is never authorisation to merge.

## Connect a host

The default Octryx worker also reads the [workspace integration catalog](../plugins-sdk/README.md#use-the-workspace-catalog). Enabled workspace checks are required even when a host supplies its own factory. A host factory returning `None` adds no private checks. A workspace with no enabled review integrations and no private checks retains the model-only path.

Provide an asynchronous factory when constructing the platform runtime. The following example uses the check above. The host selects a policy from trusted configuration and reads the expected commit from a trusted source. Persist only configuration and identifiers. Do not load Python code named in a pull request or review prompt.

```python
from app.runtime_bootstrap import bootstrap_platform_runtime
from app.services.workflow_runs.review.checks import ReviewChecks


def start(session_factory, read_policy, read_expected_commit):
    async def checks_for_run(db, run):
        policy = await read_policy(db, run)
        if not policy.enabled:
            return None
        head = await read_expected_commit(db, run)
        if not head:
            raise ValueError("No current revision")
        return ReviewChecks(
            checks=(ConflictMarkers(),),
            required=("conflict-markers",),
            expected_revision=head,
        )

    return bootstrap_platform_runtime(session_factory, review_checks=checks_for_run)
```

Configure the worker on its first boot. Replacing a live policy factory through a second bootstrap raises an error. The factory can read different settings for each workspace on each review. A host can also pass it to `review_one` or `run_due_reviews`. No extra check is enabled on installation.

Checks are trusted in-process Python. The host prepares the full change against the pull request merge base where available. The SDK reports any issue as `changes`. The workflow retains its severity policy, so low findings are advisory and critical findings map to high. A stale or incomplete result cannot approve a change. Code checks require a revision-bound patch and do not run on standalone document or design reviews. Pass resolved revision IDs, never two copies of a mutable branch name. The report records both revisions and whether a freshness comparison succeeded. Callers must still recheck the head before publishing.

## Reviewing a change in Octryx

Start with the pull request summary. The walkthrough lists files, changes and line counts.
Use reading priorities when available to decide where to start. Check findings against the diff
and any acceptance criteria against their cited evidence. A missing criteria table leaves coverage
unknown.

In the Coding area, open **Change impact and tests** for a file or the whole change. Check the
selected repositories, revisions and any coverage warnings. Follow dependencies across repositories
and run the suggested tests before drawing conclusions about behavior. A test candidate is a
recommendation. Use actual test results for acceptance. For the reasoning behind a change, see
[change sources and evidence](../code-intelligence-sdk/SOURCE_RESOLUTION.md).

After a push, an incremental review compares against the last revision the bot reviewed and
published. Check what happened to previous findings. Request a full pass with `@octryx review full`
when you need the entire diff. Use `@octryx help` for commands on an enabled repository.

The [pull request bot](../app/services/pr_review_bot/) handles provider access, review comments
and follow-up on GitHub, GitLab and Bitbucket. Availability depends on configuration and permissions.
The [Review SDK](src/octryx_review/) validates revision-bound findings. The
[Code Intelligence SDK](../code-intelligence-sdk/README.md) supplies dependency analysis.
A review on one pull request does not approve changes in other repositories.
