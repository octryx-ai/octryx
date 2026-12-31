"""The platform's live word on this device's fallback push of a run's work in progress (``run_wip``): asked right before
the push, because an emergency stop may have come after the turn was offered. Any doubt is a no."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any
from urllib.parse import quote

import httpx

from . import device_channel_auth, device_state
from .state import LocalState

logger = logging.getLogger("octryx_claude.device")

PERMISSION_PATH = "/api/v1/devices/jobs/{job_id}/wip-permission"
TIMEOUT = 15.0


def _ask(state: LocalState, job_id: str, http_factory: Callable[[], httpx.Client]) -> Any:
    base = str(device_state.load_device(state).get("base_url") or "").rstrip("/")
    token = device_channel_auth.channel_token(state, False, http_factory=http_factory)
    with http_factory() as http:
        response = http.get(base + PERMISSION_PATH.format(job_id=quote(job_id, safe="")),
                            headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT, follow_redirects=False)
    return response.json() if response.status_code == 200 else None


def live_check(state: LocalState, offer: dict[str, Any], turn_id: str,
               http_factory: Callable[[], httpx.Client] = httpx.Client) -> Callable[[], bool]:
    job_id, run_id = str(offer.get("job_id") or ""), str(offer.get("workflow_run") or "")

    def allowed() -> bool:
        if not (job_id and run_id and turn_id):
            return False
        try:
            answer = _ask(state, job_id, http_factory)
        except Exception as exc:  # noqa: BLE001 - no answer is a refusal, and never fails the turn
            logger.warning("job %s: no permission to push the run's work (%s)", job_id, type(exc).__name__)
            return False
        # A grant for another run or an earlier turn of the job says nothing about this push.
        granted = (isinstance(answer, dict) and answer.get("allowed") is True
                   and answer.get("workflow_run_id") == run_id and answer.get("turn_id") == turn_id)
        if not granted:
            logger.warning("job %s: the platform did not permit pushing the run's work", job_id)
        return granted

    return allowed


__all__ = ["PERMISSION_PATH", "live_check"]
