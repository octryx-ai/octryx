"""Seat settings that workspace administrators may tighten without platform approval."""

from __future__ import annotations

from typing import Any

CODE = "platform_admin_required"


class LooseningRefusedError(Exception):
    def __init__(self, path: str, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.code = CODE
        self.path = path
        self.reason = reason


def check_seat_setting(key: str, before: Any, after: Any) -> None:
    if key in ("seat_mode", "codex_seat_mode") and before != "allowed" and after == "allowed":
        raise LooseningRefusedError(key, "only a platform admin can allow seats")
    if key == "requires_governed_routing" and before is True and after is not True:
        raise LooseningRefusedError(key, "only a platform admin can switch it off")
    if key == "seat_allows_governed_models" and before is not True and after is True:
        raise LooseningRefusedError(key, "only a platform admin can offer company models in /model")
    if key == "seat_models" and set(after or []) - set(before or []):
        raise LooseningRefusedError(key, "only a platform admin can add subscription models")
    # ``codex_seat_models``: ``None`` is every Codex model, so restricting to a list or removing ids tightens;
    # going back to every model or adding an id loosens.
    if key == "codex_seat_models" and before is not None and (after is None or set(after) - set(before)):
        raise LooseningRefusedError(key, "only a platform admin can allow more Codex models")


__all__ = ["CODE", "LooseningRefusedError", "check_seat_setting"]
