"""Loads the policy-engine snapshot and publishes it to ``policy_evaluation``, which decides on it."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, replace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.content_detection.custom_definitions import EMPTY_DEFINITIONS, DetectorDefinitions, DetectorSetError
from app.services.content_detection.custom_validation import check_detector_set

from ...models import AuditLog, LLMProvider, PolicySetVersion
from ...models.runtime.governed_revision import REVISION_STATE_DRAFT, REVISION_STATE_IN_REVIEW
from .decision_log import flush_decision_log, pending_records, retention_days
from .draft_shadow import draft_prune_due, flush_draft_impact, pending_buckets
from .engine import PolicySetInvalidError, compile_policy_set
from .published_set import published_version
from .runtime_state import (
    DEFAULT_MODE,
    MODE_CONFIG_KEY,
    MODE_ENFORCE,
    MODE_OFF,
    MODE_SHADOW,
    MODES,
    RuntimeState,
    load_mode,
    parse_mode,
    publish_state,
)

logger = logging.getLogger(__name__)

REFRESH_SECONDS = 15.0
AUDIT_CUSTOM_SET_INVALID = "policy_engine.custom_set_invalid_fallback"


@dataclass(frozen=True, slots=True)
class PolicyRuntime(RuntimeState):
    # The custom content detectors of the published version and of the draft.
    custom_detectors: DetectorDefinitions = EMPTY_DEFINITIONS
    draft_detectors: DetectorDefinitions = EMPTY_DEFINITIONS


_current = PolicyRuntime()


def current_runtime() -> PolicyRuntime:
    return _current


def set_policy_runtime(runtime: PolicyRuntime) -> None:
    global _current
    _current = runtime
    publish_state(runtime)


def reset_policy_runtime() -> None:
    set_policy_runtime(PolicyRuntime())


async def _draft_fields(db: AsyncSession, published_digest: str | None) -> dict:
    stmt = (select(PolicySetVersion)
            .where(PolicySetVersion.state.in_([REVISION_STATE_DRAFT, REVISION_STATE_IN_REVIEW]))
            .order_by(PolicySetVersion.version.desc()).limit(1))
    draft = (await db.execute(stmt)).scalar_one_or_none()
    if draft is None or draft.digest == published_digest:
        return {}
    text = str(draft.policies_text or "")
    try:
        compile_policy_set(text)
        detectors = check_detector_set(draft.content_detectors)
    except (PolicySetInvalidError, DetectorSetError):
        return {}
    return {"draft_text": text, "draft_ids": frozenset(str(item) for item in draft.policy_ids or ()),
            "draft_version": int(draft.version), "draft_digest": str(draft.digest), "draft_detectors": detectors}


async def alias_approvals(db: AsyncSession) -> dict[str, frozenset[str]]:
    from ..gateway_contract.alias_catalog import admitted_alias_entries
    from ..gateway_contract.driver import LITELLM_GATEWAY_DRIVER

    stmt = select(LLMProvider.config_json).where(LLMProvider.is_active.is_(True),
                                                 LLMProvider.driver == LITELLM_GATEWAY_DRIVER)
    approvals: dict[str, frozenset[str]] = {}
    for config in (await db.execute(stmt)).scalars():
        for entry in admitted_alias_entries(config):
            current = approvals.get(entry.alias)
            approved = entry.approved_data_categories
            approvals[entry.alias] = approved if current is None else current & approved
    return approvals


async def load_policy_runtime(db: AsyncSession) -> PolicyRuntime:
    from ..data_classification.levels import refresh_level_registry

    await refresh_level_registry(db)  # the classification levels the generated policies and ranks use
    from ..tool_approval_policy import refresh_platform_default

    await refresh_platform_default(db)  # the tool-approval platform default the synchronous gate reads
    from ..data_classification.instance_default import instance_default_for

    await instance_default_for(db)  # the Instance default the synchronous MCP decision falls back to
    mode = await load_mode(db)
    version = await published_version(db)
    approvals = await alias_approvals(db)
    if version is None:
        return PolicyRuntime(mode=mode, loaded_at=time.monotonic(), alias_approvals=approvals,
                             **await _draft_fields(db, None))
    text = str(version.policies_text or "")
    invalid = False
    detectors = EMPTY_DEFINITIONS
    try:
        compile_policy_set(text)
        detectors = check_detector_set(version.content_detectors)
    except (PolicySetInvalidError, DetectorSetError):
        invalid = True
    return PolicyRuntime(
        mode=mode,
        custom_text=text,
        custom_ids=frozenset(str(item) for item in version.policy_ids or ()),
        custom_version=int(version.version),
        custom_digest=str(version.digest),
        custom_invalid=invalid,
        custom_detectors=detectors,
        alias_approvals=approvals,
        loaded_at=time.monotonic(),
        **await _draft_fields(db, str(version.digest)),
    )


async def refresh_policy_runtime(db: AsyncSession) -> PolicyRuntime:
    previous = _current
    runtime = await load_policy_runtime(db)
    set_policy_runtime(runtime)
    if runtime.custom_invalid and (not previous.custom_invalid or previous.custom_digest != runtime.custom_digest):
        await _alert_custom_set_invalid(runtime)
    return runtime


async def _alert_custom_set_invalid(runtime: PolicyRuntime) -> None:
    from ...db import core as db_core

    logger.error("policy_engine_custom_set_invalid version=%s mode=%s: custom policies fall back to shadow",
                 runtime.custom_version, runtime.mode)
    try:
        async with db_core.async_session_factory() as session:
            version = await published_version(session)
            if version is None or not version.published_by:
                return
            session.add(AuditLog(user_id=version.published_by, action=AUDIT_CUSTOM_SET_INVALID,
                                 resource_type="policy_set_version", resource_id=version.id,
                                 details={"version": version.version, "digest": version.digest, "mode": runtime.mode,
                                          "fallback": MODE_SHADOW}))
            await session.commit()
    except Exception:  # noqa: BLE001 - the alert must never break a live decision
        logger.warning("policy_engine_custom_set_invalid_audit_failed", exc_info=True)


def _stale(runtime: PolicyRuntime) -> bool:
    return runtime.loaded_at is None or time.monotonic() - runtime.loaded_at >= REFRESH_SECONDS


# One maintenance at a time per process. Each run opens its own sessions while the caller still holds its request's
# connection; when every parallel request ran it (stale snapshot, 15 s), 15 requests held the whole pool and each
# waited for a second connection: deadlock, every request 500. With
# one run at a time at most one extra connection is needed, and the other callers do not wait for it: they decide
# on the current snapshot, finish and free their connections.
_maintaining = False


async def maintain_policy_runtime(*, force: bool = False) -> None:
    global _maintaining
    if _maintaining:
        return
    _maintaining = True
    try:
        await _maintain(force=force)
    finally:
        _maintaining = False


async def _maintain(*, force: bool) -> None:
    from ...db import core as db_core

    if force or _stale(_current):
        try:
            async with db_core.async_session_factory() as session:
                await refresh_policy_runtime(session)
        except Exception:  # noqa: BLE001 - the policy engine must never break a live decision
            # Keep the last snapshot and retry after the interval, not on every decision.
            set_policy_runtime(replace(_current, loaded_at=time.monotonic()))
            logger.warning("policy_engine_runtime_refresh_failed", exc_info=True)
    if pending_records():
        try:
            await flush_decision_log()
        except Exception:  # noqa: BLE001 - see above
            logger.warning("policy_engine_decision_log_flush_failed", exc_info=True)
    await _flush_draft_impact(db_core)


async def _flush_draft_impact(db_core) -> None:
    prune = draft_prune_due()
    if not pending_buckets() and not prune:
        return
    try:
        async with db_core.async_session_factory() as session:
            await flush_draft_impact(session, prune_days=await retention_days(session) if prune else None)
            await session.commit()
    except Exception:  # noqa: BLE001 - the draft shadow is informational: dropped, never raised
        logger.warning("policy_engine_draft_impact_flush_failed", exc_info=True)


__all__ = [
    "AUDIT_CUSTOM_SET_INVALID",
    "DEFAULT_MODE",
    "MODES",
    "MODE_CONFIG_KEY",
    "MODE_ENFORCE",
    "MODE_OFF",
    "MODE_SHADOW",
    "PolicyRuntime",
    "alias_approvals",
    "current_runtime",
    "load_mode",
    "load_policy_runtime",
    "maintain_policy_runtime",
    "parse_mode",
    "published_version",
    "refresh_policy_runtime",
    "reset_policy_runtime",
    "set_policy_runtime",
]
