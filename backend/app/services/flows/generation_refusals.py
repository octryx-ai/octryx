"""The flow generator's explicit refusals on the seat path: each names its reason and the next step that helps."""

from __future__ import annotations

from typing import Any

STATE_NEEDS_CONFIGURATION = "needs_configuration"
STATE_DENIED = "denied"
SEAT_POLICY_PLACE = "the seat switches and seat models on the Workspace's Data classification card"
_SEAT_NEXT_STEP = {
    "seat_no_device": "Connect a device with the Octryx launcher and its seat profile, then try again.",
    "seat_profile_not_on_device": "Turn on the seat profile on your device, then try again.",
    "seat_device_offline": "Start your device's Octryx launcher (or resume it), then try again.",
    "seat_usage_limit": "Your subscription is at its usage limit; try again once it resets.",
}
# Dispatch refusals that a setting on the person's own device resolves; any other refusal is the Workspace's policy.
_DEVICE_NEXT_STEP = {
    "device_busy": "Your device runs as many jobs as its parallel jobs setting allows; wait for one to finish or "
                   "raise that setting on the device.",
    "device_offline": "Start your device's Octryx launcher.",
    "device_paused": "Resume your device.",
    "device_profile_unavailable": "Turn on the seat profile on your device.",
    "folder_not_allowlisted": "Add a folder to your device's allowed folders.",
}
_RETRY_REASONS = ("seat_timeout", "seat_turn_failed:")


class FlowGenerationRefusedError(Exception):
    def __init__(self, status: int, detail: dict[str, Any], *, after_calls: bool = False) -> None:
        super().__init__(str(detail.get("code")))
        # after_calls: model calls were already made (and recorded) before this refusal.
        self.status, self.detail, self.after_calls = status, detail, after_calls



def model_not_cleared(refused: Any) -> FlowGenerationRefusedError:
    return FlowGenerationRefusedError(409, {
        "state": STATE_NEEDS_CONFIGURATION, "code": "flow_model_not_cleared", "model": refused.model,
        "data_class": refused.data_class, "message": refused.message()})

def seat_not_allowed() -> FlowGenerationRefusedError:
    return FlowGenerationRefusedError(403, {
        "state": STATE_DENIED, "code": "seat_generation_not_allowed",
        "message": "This installation does not let people generate flows on their own seat; generate without it."})


def seat_required(reason: str, *, admitted: list[str] | None = None) -> FlowGenerationRefusedError:
    detail: dict[str, Any] = {"state": STATE_NEEDS_CONFIGURATION, "code": "seat_required", "reason": reason}
    if admitted is not None:
        detail["admitted"] = admitted
        next_step = (f"None of the seat models this Workspace admits ({', '.join(admitted) or 'none'}) runs on your "
                     f"engine; an admin adds one in {SEAT_POLICY_PLACE}.")
    else:
        next_step = _SEAT_NEXT_STEP.get(reason, "Set up your device's seat, then try again.")
    return FlowGenerationRefusedError(409, {**detail, "message": "Generating on your own seat needs a usable device "
                                                                 "and model. " + next_step})


def seat_failed(reason: str, state: str = "", *, after_calls: bool = False) -> FlowGenerationRefusedError:
    refused = reason.removeprefix("seat_refused:")
    if reason.startswith("seat_refused:") and state in (STATE_NEEDS_CONFIGURATION, STATE_DENIED):
        next_step = _DEVICE_NEXT_STEP.get(refused, f"An admin changes this in {SEAT_POLICY_PLACE}.")
        return FlowGenerationRefusedError(409 if state == STATE_NEEDS_CONFIGURATION else 403, {
            "state": state, "code": "seat_refused", "reason": reason,
            "message": f"Your seat was refused ({refused}). {next_step}"}, after_calls=after_calls)
    message = ("Your seat did not answer; try again, or build the flow block by block instead."
               if reason.startswith(_RETRY_REASONS) else f"Your seat could not take the call ({refused}).")
    return FlowGenerationRefusedError(409, {"code": "flow_generation_unavailable", "reason": reason,
                                            "message": message}, after_calls=after_calls)


__all__ = ["FlowGenerationRefusedError", "model_not_cleared", "seat_failed", "seat_not_allowed", "seat_required"]
