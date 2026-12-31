# Source-control actions

`scm.py` runs a run's branch, push and pull request steps. The run's `repository` names the provider and the
repository: `github:<owner>/<repo>`, `gitlab:<group>/<project>` or `bitbucket:<project key>/<repo slug>`. Each step
dispatches that provider's governed tools on the Workspace's named connection.

## Rules

- **Branch.** The name comes from the ticket key (`<type>/<KEY>-<slug>`), or from the repository record's
  `branch_naming_rule` with `{type}`, `{key}` and `{slug}` (`source_control/branch_naming.py`). The remote branch is
  created and the run's working copy is checked out on it.
- **Push.** The working copy is committed as `<KEY>: <title>` and pushed.
- **Succession.** An existing remote branch is adopted only when an earlier run of the same Work item created it and
  pushed every commit it has (`branch_adoption.py`); otherwise the step reports `branch_conflict`. An earlier run's
  open pull request on the branch is reused; one on another branch refuses (`pr_adoption.py`).
- **Pull request reviewers.** The requesting user is a reviewer through their linked SCM account (`pr_reviewers.py`;
  on Bitbucket Cloud their Atlassian account, `bitbucket_cloud.py`), plus the repository record's owners.
  - An unresolved requester never blocks the step: the pull request opens without them, mentions them and records
    `reviewer_skipped: requester_unresolved`.
  - When the connection signs in as the requester, they are the author (`tools/scm_requester_rule.py`): no reviewer
    is set for them, the description mentions them, the run records `reviewer_skipped: requester_is_author` and
    notifies them. The watched merge is unchanged.
  - The pull request is recorded on the Work item and on the run, for every provider.
- **Pull request comment.** `scm.comment` is sent once (`scm_writes.py`, `external_writes.py`). The pull request is
  pinned before the send and the comment carries a reference. After a lost reply or a crash, the comment is looked up
  on that pull request, also by another run (see "External writes"); without a match the step stops for a person.
  The review bot's own posts (`services/pr_review_bot`) and direct tool calls of an agent do not take this path.
- **Empty repository.** A repository without a commit has no default branch, so the remote branch cannot be created
  first. When creation fails and the prepare tool reports `repository_empty`, the run goes on in the prepared folder
  on its unborn branch (`context.repository_empty`). The base is Git's empty tree, so the review covers the whole
  first commit, and the push creates the branch. When the provider refuses a pull request because the target branch
  does not exist yet, the step fails with a sentence that says what a person does (create the default branch, then
  retry the step); it never opens a pull request into the branch itself.

## Installed providers

`availability.py` says which typed actions and watch conditions the installed provider packages can serve. The
designer and `workflow_action_request` offer only those. A provider's own actions, with their labels, come from its
package (`workflow_actions` of its manifest). A stored definition is not rewritten when a package is removed: its
history stays readable, webhook calls in the removed provider's format are ignored, and a step that needs it fails
closed or, where the step is optional, is skipped.

`repository_connection.py` resolves the connection that serves a run's repository, for every provider.
`bitbucket_cloud.py` holds only Bitbucket Cloud rules and is imported only when that provider is installed.

## External writes

Tracker issues and comments, pull request comments and configured tool steps that write are sent through `send_once`
(`external_writes.py`). A tool step that only reads, or whose tool may safely be repeated, does not take this path.

- **Intent first.** The intent and its reference are committed before the send. An unclear answer or a crash leaves
  the write open; it is looked up, never blindly sent again.
- **Which runs block each other.** Runs of the same Workspace, workflow and Work item, on the same slot (the step and
  its target). Runs without a Work item match other runs without one; for a tracker issue, whose slot names no target,
  the requester, title, repository, ticket, tracker project, trigger events and alert must match as well. A run with
  neither a Work item nor a Workspace matches no other run.
- **Simultaneous sends.** The check for open writes and the commit of the intent share one short lock
  (`write_lock.py`: a PostgreSQL advisory transaction lock; on SQLite the run claim's write transaction). One run
  sends; the other finds the open write and looks it up. No transaction of this layer stays open during a lookup or
  when a send starts.
- **What a found write answers.** With a Work item, a found write answers the step unless its stored text differs.
  Without one, only a write with the same stored text does; anything else waits for a person.
- **No lookup.** A configured tool step cannot ask its target: the run pauses until a person confirms the write, or
  until the other run has settled it and the step is retried.
- **Only open writes block.** A write that another run has finished does not suppress this run's own.
