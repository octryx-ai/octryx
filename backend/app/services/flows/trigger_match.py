"""A flow's When as stored on the flow and how an event is matched against it; nothing here reads the database."""

from __future__ import annotations

from typing import Any


def when_of(task: Any) -> list[dict[str, Any]]:
    flow = dict(dict(task.config or {}).get("flow") or {}) if isinstance(task.config, dict) else {}
    return [dict(item) for item in flow.get("when") or [] if isinstance(item, dict)]


def _text(value: Any) -> str:
    return str(value or "").strip().lower()


def matches(binding: dict[str, Any], event: Any) -> bool:
    if binding.get("type") != event.type or (binding.get("source") and binding["source"] != event.source):
        return False
    data = event.data if isinstance(event.data, dict) else {}
    previous = data.get("previous") if isinstance(data.get("previous"), dict) else {}
    wanted = binding.get("filter") if isinstance(binding.get("filter"), dict) else {}
    checks = {"kind": data.get("kind"), "status": data.get("status"), "status_from": previous.get("status"),
              "assignee": data.get("assignee")}
    if any(name in wanted and _text(wanted[name]) != _text(value) for name, value in checks.items()):
        return False
    if "customer" in wanted and _text(wanted["customer"]) not in _text(data.get("customer")):
        return False
    return "text" not in wanted or _text(wanted["text"]) in _text(data.get("title"))


__all__ = ["matches", "when_of"]
