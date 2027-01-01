"""The review checks of a Workspace's enabled integrations, required beside those the host configured itself."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Final

from octryx_review.engine import CheckResult, ReviewCheck, ReviewRequest
from sqlalchemy.ext.asyncio import AsyncSession

from ...models import WorkflowRun
from ...models.integration.catalog import WorkspaceIntegrationEntry
from ..workflow_runs.review.checks import ReviewChecks, ReviewChecksFactory
from . import registry, store
from .errors import CatalogError
from .health import CHANGED, INVALID_SETTINGS, MISSING, READY, UNHEALTHY, state_of

_BLOCKED: Final = {
    MISSING: "the integration is enabled but not installed on this host",
    CHANGED: "the integration is not the one that was approved; approve its current manifest and permissions",
    INVALID_SETTINGS: "the integration's settings are not valid",
    UNHEALTHY: "the integration is not available",
}
_NARROWED: Final = "the host's base revision may not cover the whole change"


@dataclass(frozen=True, slots=True)
class BlockedCheck:
    key: str
    reason: str

    def check(self, request: ReviewRequest) -> CheckResult:
        return CheckResult(complete=False, reason=self.reason)


def _check_of(entry: WorkspaceIntegrationEntry) -> ReviewCheck | None:
    key = entry.integration_key
    # Use the approved capabilities even if a provider disappears or changes its purpose.
    if registry.REVIEW_CHECK not in entry.capabilities_json:
        return None
    manifest = registry.catalog().get(key)
    if (state := state_of(entry, manifest)) != READY:
        return BlockedCheck(key, _BLOCKED.get(state, state))
    try:
        return registry.review_check(key, dict(entry.settings_json or {}))
    except CatalogError:
        return BlockedCheck(key, _BLOCKED[UNHEALTHY])


async def _catalog_checks(db: AsyncSession, workspace_id: str) -> tuple[ReviewCheck, ...]:
    enabled = [entry for entry in await store.entries(db, workspace_id) if entry.enabled]
    return tuple(check for check in map(_check_of, enabled) if check is not None)


def _covers_change(run: WorkflowRun, base: str | None) -> bool:
    context = dict(run.context or {})
    whole = dict(context.get("pr_review") or {}).get("merge_base") or context.get("base_sha")
    return base is None or base == whole


def with_integrations(host: ReviewChecksFactory | None) -> ReviewChecksFactory:
    async def checks_for_run(db: AsyncSession, run: WorkflowRun) -> ReviewChecks | None:
        configured = await host(db, run) if host is not None else None
        added = await _catalog_checks(db, run.project_id) if run.project_id else ()
        if not added:
            return configured
        own = configured or ReviewChecks()
        if not _covers_change(run, own.base_revision):
            added = tuple(BlockedCheck(check.key, _NARROWED) for check in added)
        return replace(own, checks=(*own.checks, *added),
                       required=(*own.required, *(check.key for check in added)))

    return checks_for_run


__all__ = ["ReviewChecksFactory", "with_integrations"]
