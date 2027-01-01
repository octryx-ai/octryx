# Projection outbox

A committed revision leaves outbox obligations; the worker claims them and the projector applies them idempotently.

## States

| State | Meaning | Leaves by |
|---|---|---|
| `pending` | due at `next_attempt_at` | a claim (`outbox.claim_next`) |
| `claimed` | one worker holds it until `claimed_until` | `applied`; back to `pending` on progress, contention or a failure; `dead_letter` on the last failure |
| `applied` | done | a new need for the same work, or a requeue of a partial parse |
| `dead_letter` | the bounded attempts are spent; never retried by itself | a requeue (`recovery.py`) |

A failure stores a fixed failure token, never a server message, and schedules the next attempt with a backoff.

## Parser jobs

A parser worker rechecks the due time, previous owner, claim timestamps, attempt budget and progress when
claiming a candidate. A delayed worker cannot skip a newer backoff. Before submitting to the parser, the
worker renews ownership after reading the source object. The task reference, OCR decision or extracted spans
commit with the corresponding outbox transition. A failed or lost sandbox task, or a finished one whose result is
unusable, is removed by its exact reference in the transaction that records the failure.

A pending sandbox response schedules another poll without spending an attempt. If the wait limit is exceeded,
the retry keeps the task reference and polls again. Each expired parser lease counts as a failed attempt when
reclaimed. The last one moves the job to `dead_letter` for explicit recovery. Other operations retain their
existing reclaim behavior.

Submission to the external sandbox and the local database commit are separate operations. A crash after
acceptance but before saving the reference can still leave an untracked sandbox task. A durable reference
prevents resubmission while the sandbox still recognizes the task.

### Partial conversions

When the sandbox converts only part of a document, the spans it did produce are served and the parse obligation is
`applied` with `last_failure` `parser_partial`. The source detail reports this per revision under `processing`
(`processing_status.py`). A requeue parses the same original again:

- a complete result replaces the partial spans in the transaction that closes the parse. The new spans continue the
  ordinals, so an old evidence key stops resolving instead of pointing at other text. The revision leaves search until
  its new spans are projected; that projection also deletes the replaced index rows;
- another partial result, or a revision the source no longer says, changes no spans and stays `parser_partial`;
- a failed attempt leaves the served spans alone and follows the normal retry budget.

## Completeness

Before a projection is applied, `completeness.py` compares the revision's `span_count` with its ledger spans and with the
last projected ordinal. A mismatch fails the attempt (`ledger_inconsistent`), and the previous revision stays current.
The check reads the ledger, not the index rows.

A retirement checks before every delete that the source has not returned to its revision; a late one then deletes nothing.

## Ownership token

A claim is a conditional `UPDATE` that names the state it read and counts only when it changed exactly one row, so
two workers never hold the same entry, on PostgreSQL and SQLite alike, without `SELECT ... FOR UPDATE`.

The token of a claim is the exact lease deadline it installed (`claimed_until == ClaimedProjection.lease_until`),
not the worker id: the manual trigger uses one id per user (`api:<user_id>`), so two claims of one entry can carry
the same id. Every transition out of a claim compares id, `state == 'claimed'`, `claimed_by`, that deadline and a
still-live deadline. An expired lease is reclaimable, so a crashed worker does not strand its entry; the old holder
then gets `LEASE_LOST` and writes nothing. `renew_lease` returns a new claim with the new deadline and invalidates
the old one.

## Recovery

`recover_projection` (`recovery.py`) runs two compare-and-set transitions, each committed with exactly one redacted
audit record. Two callers can requeue: the explicit recovery API and an identical re-upload of the revision.

- **requeue**, operation `requeue_dead_letter` (API) or `requeue_dead_letter_on_reupload` (re-upload): `dead_letter`
  -> `pending`, due now, `attempt_count` 0, `last_failure` cleared; result `requeued`. `projected_through_ordinal`
  stays, so the next run continues where the failed one stopped. A repeat answers `already_pending`.
- **retry now**, operation `retry_now` (API only): a `pending` entry scheduled in the future becomes due now; result
  `retry_scheduled`. The attempt count stays, so the retry budget never widens. A repeat answers `already_due`.

- **partial parse**, operation `requeue_dead_letter` (API only): an `applied` parse with `parser_partial` goes back to
  `pending` while its revision is projected. The audit record's `previous_state` is `applied`. A re-upload does not do
  this, so repeated uploads of the same file cannot start a parse each time. A complete repeat removes the structured
  graph facts of the replaced spans in the same transaction; the applied projection requests their rebuild
  (`structured/reparse.py`).

`claimed` and every other `applied` entry answer `not_recoverable` without a write: clearing a live lease would give two
holders the same work.
