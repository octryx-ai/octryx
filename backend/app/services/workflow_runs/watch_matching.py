"""Which external event belongs to a run's current watch."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from ...models import WorkflowRun
from .graph import PhasedNode
from .platform.availability import condition_rules
from .watch_events import (
    APPROVAL_DECIDED,
    CI_FAILED,
    CI_SUCCEEDED,
    PR_APPROVED,
    PR_DECLINED,
    PR_MERGED,
    WatchEvent,
)
from .watch_provider import watch_providers


def ci_params(run: WorkflowRun, params: dict[str, Any]) -> dict[str, Any]:
    if params.get("target") != "deploy":
        return params
    deploy = dict(dict(run.context or {}).get("deploy") or {})
    return {"job": deploy.get("job"), "queue_url": deploy.get("queue_url"), "unpinned": True, "deploy": True,
            "build_number": deploy.get("build_number")}


def watch_target(run: WorkflowRun, node: PhasedNode) -> dict[str, Any]:
    from ..secure_work.pull_requests.record_identity import stored_identity

    params = ci_params(run, dict(node.config.get("params") or {}))
    return {
        "pr": stored_identity(run.pull_request),
        "repository": run.repository, "branch": run.branch, "ticket_key": run.ticket_key,
        "work_state": params.get("work_state"), "job": params.get("job"), "workflow": params.get("workflow"),
        "head_sha": None if params.get("unpinned") else dict(run.context or {}).get("head_sha"),
        "approval_id": dict(run.context or {}).get("last_approval_id"),
        "deploy": bool(params.get("deploy")), "build_number": params.get("build_number"),
    }


def same_value(left: Any, right: Any) -> bool:
    value = str(left or "").strip().casefold()
    return bool(value) and value == str(right or "").strip().casefold()


def event_pull_request(event: WatchEvent, number: str | None = None) -> dict[str, str]:
    # The host comes from the signed payload: an event without it names no pull request.
    from ..secure_work.pull_requests.record_identity import identity_of, web_host

    return identity_of(event.provider, web_host(event.pr_url), event.repository,
                       event.pr_id if number is None else number)


def matches(event: WatchEvent, target: dict[str, Any]) -> bool:
    if event.condition in (PR_APPROVED, PR_MERGED, PR_DECLINED):
        from ..secure_work.pull_requests.record_identity import same_pull_request

        return same_pull_request(event_pull_request(event), target.get("pr"))
    if event.condition in (CI_SUCCEEDED, CI_FAILED):
        return _ci_matches(event, target)
    if event.condition == APPROVAL_DECIDED:
        return same_value(event.approval_id, target.get("approval_id"))
    rules = condition_rules(event.condition)
    return rules is not None and rules.matches(event, target)


def _ci_matches(event: WatchEvent, target: dict[str, Any]) -> bool:
    # One workflow's success is not the commit's; a deploy counts only its own build.
    if target.get("deploy"):
        return (bool(event.job) and same_value(event.job, target.get("job")) and bool(target.get("build_number"))
                and same_value(event.build_number, target.get("build_number")))
    head = str(target.get("head_sha") or "")
    if head and not same_value(event.sha, head):
        return False  # another commit, or an event that does not say which commit it built
    if event.job or target.get("job"):
        if not same_value(event.job, target.get("job")):
            return False
    else:
        from ..repository_identity import parse_repository

        ref = parse_repository(target.get("repository"))
        if ref is None or event.provider != ref.provider or not same_value(event.repository, ref.path):
            return False
        if not event.branch or event.branch != target.get("branch"):
            return False  # Git refs are case-sensitive even on a case-insensitive checkout.
    # Whether one event settles the whole commit is the provider's rule; without the provider nothing is settled.
    provider = watch_providers().get(event.provider)
    return provider is not None and provider.ci_decides(event, target)


def current_target(run: WorkflowRun) -> dict[str, Any]:
    target = dict(dict(dict(run.node_state or {}).get("waiting") or {}).get("target") or {})
    if target.get("deploy"):
        target["build_number"] = dict(dict(run.context or {}).get("deploy") or {}).get("build_number")
    return target


def watch_snapshot(run: WorkflowRun) -> tuple[Any, ...]:
    # A network read can outlive the watch, including a loop back to the same node.
    context = run.context or {}
    return (run.current_node_id, (run.node_state or {}).get("entry"), run.flow_definition_version_id,
            run.project_id, run.work_item_id, run.repository, run.branch, context.get("head_sha"),
            deepcopy(run.pull_request), deepcopy(context.get("deploy")), deepcopy(current_target(run)))
