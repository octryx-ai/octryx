"""The teamwork git work on the main thread: queued ops, the launcher turn that runs them and its report."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ....models import WorkflowRun
from ....time_utils import utc_now
from ..records import record_event
from ..states import STATUS_RUNNING
from . import work_of
from .device_work_state import (
    EVENT_COMMIT_GUARDED,
    EVENT_SEQUENTIAL,
    FALLBACK_BRANCH_FAILED,
    PROVENANCE,
    _main_thread,
    _set_state,
    _state,
    _turn_of,
    item_branch,
)


def queue_op(run: WorkflowRun, op: str, key: str, *, sync: bool = False) -> None:
    state = _state(run)
    entry = {"op": op, "key": key, "branch": item_branch(run, key), **({"sync": True} if sync else {})}
    sent = list(dict(state.get("sent") or {}).get("ops") or [])
    queued = list(state.get("ops") or [])
    if entry not in queued and entry not in sent:
        _set_state(run, {**state, "ops": [*queued, entry]})


def contract_view(run: WorkflowRun) -> dict[str, Any] | None:
    sent = dict(_state(run).get("sent") or {})
    if not sent.get("ops"):
        return None
    return {"node_id": sent.get("node_id"), "entry": sent.get("entry"), "seq": sent.get("seq"), "ops": sent["ops"]}


async def flush(db: AsyncSession, run: WorkflowRun) -> str | None:
    from app.services.devices.job_state import ACTIVE_STATUSES

    from ...devices.chat_turn import DeviceTurnStarted, start_device_turn
    from ...devices.jobs import thread_job

    state = _state(run)
    if not state.get("ops") or state.get("sent"):
        return None
    thread, target = await _main_thread(db, run)
    busy = await thread_job(db, thread.id) if thread is not None else None
    if target is None or (busy is not None and busy.status in ACTIVE_STATUSES):
        return None  # the coordinator's turn (or another step) still runs: sent when it ends (``job_ended``)
    seq = int(state.get("seq") or 0) + 1
    started = await start_device_turn(
        db, user_id=thread.user_id, target=target, session_id=thread.id, fresh_session=True,
        prompt=f"Platform git work of run {run.id} (item worktrees and merges; the launcher runs it, no agent).",
        idempotency_key=f"{PROVENANCE}:git:{run.id}:{seq}"[:100])
    if not isinstance(started, DeviceTurnStarted):
        record_event(db, run, "teamwork_git_waiting", node_id=run.current_node_id, detail={"reason": started.reason})
        return None
    _set_state(run, {**state, "seq": seq, "ops": [], "sent": {
        "seq": seq, "ops": state["ops"], "job_id": started.job_id, "turn_id": await _turn_of(db, started.job_id),
        "node_id": run.current_node_id, "entry": dict(run.node_state or {}).get("entry"),
        "at": utc_now().isoformat()}})
    return started.job_id


def _record_change(run: WorkflowRun, change: Any, entry: Any, delta: Any = None) -> None:
    from ..octryx.facts import MAX_PATCH
    from ..octryx.map_delta import DELTA_KEY, accepted_delta

    if not isinstance(change, dict):
        return
    context = dict(run.context or {})
    base = str(change.get("base") or "")
    patch = change.get("patch") if isinstance(change.get("patch"), str) else ""
    unavailable = bool(change.get("base_unavailable")) or base != str(context.get("base_sha") or "")
    context["device_change"] = {
        "node_id": run.current_node_id, "entry": entry, "base": base, "patch": "" if unavailable else patch[:MAX_PATCH],
        "truncated": change.get("truncated") is True or len(patch) > MAX_PATCH, "base_unavailable": unavailable,
        "at": utc_now().isoformat()}
    # Only the merged change's own facts are reviewed with it, never those of an earlier change.
    context.pop(DELTA_KEY, None)
    if (map_delta := accepted_delta(delta)) is not None:
        context[DELTA_KEY] = map_delta
    run.context = context


_OUTCOMES = {"branch": ("branched", "failed"), "merge": ("merged", "conflict", "failed")}


def _pending_results(run: WorkflowRun, sent: dict, report: dict) -> list[dict] | None:
    # Validate the entire batch before recording any change or consuming a pending operation.
    if run.status != STATUS_RUNNING or not sent:
        return None
    if type(report.get("seq")) is not int or report["seq"] != sent.get("seq"):
        return None
    if sent.get("node_id") != run.current_node_id or sent.get("entry") != (run.node_state or {}).get("entry"):
        return None
    # A sequence-only report still has to match the stored node and pass above.
    if any(field in report and report[field] != sent.get(field) for field in ("node_id", "entry")):
        return None
    ops, results = sent.get("ops") or [], report.get("results")
    if not ops or not isinstance(results, list) or len(results) != len(ops):
        return None
    for op, result in zip(ops, results, strict=True):
        if not isinstance(result, dict) or any(result.get(k) != op.get(k) for k in ("op", "key")):
            return None
        if result.get("state") not in _OUTCOMES.get(op.get("op"), ()):
            return None
        if "branch" in result and "branch" in op and result["branch"] != op["branch"]:
            return None
        for field in ("kept_files", "conflicts", "files"):
            names = result.get(field)
            if names is not None and (not isinstance(names, list) or not all(isinstance(n, str) for n in names)):
                return None
    if "change" in report and not any(item["state"] == "merged" for item in results):
        return None
    return results


def _record_branch(db: AsyncSession, run: WorkflowRun, key: str, result: dict, branched: dict, resync: set) -> None:
    conflicts = [str(name)[:300] for name in result.get("conflicts") or []]
    branched[key] = {"folder": str(result.get("folder") or ""), "branch": str(result.get("branch") or ""),
                     "head": str(result.get("head") or ""), "plan_version": work_of(run).get("plan_version"),
                     **({"conflicts": conflicts} if conflicts else {})}
    if key in resync:
        resync.discard(key)
        record_event(db, run, "teamwork_item_synced", node_id=run.current_node_id, detail={
            "item": key, "conflicts": conflicts, "failed": str(result.get("sync_failed") or "")[:500] or None})


async def work_git_reported(db: AsyncSession, run: WorkflowRun, report: dict[str, Any]) -> str:
    from .item_results import merge_reported
    from .scheduler import advance

    state = _state(run)
    sent = dict(state.get("sent") or {})
    results = _pending_results(run, sent, report)
    if results is None:
        return "stale"
    branched = dict(state.get("branched") or {})
    resync = set(state.get("resync") or [])
    merges: list[tuple[str, bool, list[str] | None, str | None]] = []
    fallback = state.get("fallback")
    for result in results:
        key, outcome = str(result.get("key") or ""), str(result.get("state") or "")
        if result.get("kept_files"):
            # The launcher refused a work-plan commit's deletion of merged items' files and put them back.
            record_event(db, run, EVENT_COMMIT_GUARDED, node_id=run.current_node_id, detail={
                "op": str(result.get("op") or ""), "item": key,
                "files": [str(name)[:300] for name in result.get("kept_files") or []]})
        if outcome == "branched":
            _record_branch(db, run, key, result, branched, resync)
        elif result.get("op") == "branch":
            fallback = fallback or FALLBACK_BRANCH_FAILED
            record_event(db, run, EVENT_SEQUENTIAL, node_id=run.current_node_id,
                         detail={"reason": FALLBACK_BRANCH_FAILED, "item": key,
                                 "detail": str(result.get("detail") or "")[:500]})
        else:  # The only other validated operation is a merge.
            merged = outcome == "merged"
            if merged or outcome == "conflict":
                # A conflicted item is branched again with the story's work merged in, or it conflicts again.
                branched.pop(key, None)
            if outcome == "conflict":
                resync.add(key)
            files = [str(name)[:300] for name in result.get("files") or []] or None
            merges.append((key, merged, files, str(result.get("head") or "") or None))
    if "change" in report:
        _record_change(run, report["change"], sent.get("entry"), report.get("code_map_delta"))
    _set_state(run, {**state, "sent": None, "branched": branched, "resync": sorted(resync),
                     **({"fallback": fallback} if fallback else {})})
    for key, merged, files, sha in merges:
        await merge_reported(db, run, key=key, merged=merged, conflicts=None if merged else (files or []),
                             merged_sha=sha if merged else None)
    await flush(db, run)
    await advance(db, run)
    return "recorded"
