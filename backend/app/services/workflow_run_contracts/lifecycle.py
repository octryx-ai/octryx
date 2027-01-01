"""A run's stored kind and statuses, and the binding that makes a chat session its main thread."""

from __future__ import annotations

KIND_PHASED = "phased"

STATUS_RUNNING = "running"
STATUS_WAITING = "waiting"
STATUS_PAUSED = "paused"
STATUS_COMPLETED = "completed"
STATUS_STOPPED = "stopped"
STATUS_FAILED = "failed"
ACTIVE_STATUSES = frozenset({STATUS_RUNNING, STATUS_WAITING, STATUS_PAUSED})
TERMINAL_STATUSES = frozenset({STATUS_COMPLETED, STATUS_STOPPED, STATUS_FAILED})

ROLE_MAIN = "main"
RUNTIME_CHAT = "chat"
