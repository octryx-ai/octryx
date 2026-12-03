"""What ``session/load`` needs of an editor session after its ``octryx acp`` process ended: the engine's resume id,
the folder, who opened it where, and a bounded replay of prompts, answers and tool call outcomes."""

from __future__ import annotations

import base64
import binascii
import contextlib
import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import IO, Any

from .state import LocalState
from .tokens import GATEWAY_AUDIENCE

STORE_DIR = "acp-sessions"
MAX_SESSIONS = 50
MAX_AGE_SECONDS = 30 * 86400
MAX_ENTRIES = 200
MAX_TEXT_BYTES = 1_000_000
MAX_ENTRY_BYTES = 64_000
TRIMMED_NOTICE = "Octryx: earlier parts of this conversation are no longer kept for the editor.\n\n"
CUT_MARK = "\n[…]\n"
_SESSION_ID = re.compile(r"[A-Za-z0-9-]{1,64}")
_TEXT_FIELDS = {"user": ("text",), "agent": ("text",), "tool": ("id", "tool", "status")}


class StateUnreadableError(Exception):
    pass


def signed_in_user(state: LocalState) -> str:
    # Only compared with the user a session was opened by; the token itself is verified by the platform, not here.
    tokens = state.credentials().get("tokens")
    entry = tokens.get(GATEWAY_AUDIENCE) if isinstance(tokens, dict) else None
    token = str(entry.get("access_token") or "") if isinstance(entry, dict) else ""
    parts = token.split(".")
    if len(parts) != 3:
        return ""
    try:
        claims = json.loads(base64.urlsafe_b64decode(parts[1] + "=" * (-len(parts[1]) % 4)))
    except (ValueError, binascii.Error):
        return ""
    return str(claims.get("sub") or "") if isinstance(claims, dict) else ""


def history_prompt(blocks: list[dict[str, Any]]) -> str:
    # What the person typed and linked; an embedded file's text is never kept, only where it came from.
    parts = []
    for block in blocks:
        if block.get("type") == "text":
            parts.append(str(block.get("text") or ""))
        elif block.get("type") == "resource_link":
            parts.append(str(block.get("uri") or ""))
        elif block.get("type") == "resource":
            parts.append(f"[context: {dict(block.get('resource') or {}).get('uri') or 'embedded'}]")
    return "\n\n".join(parts)


def _size(entry: dict[str, Any]) -> int:
    return len(json.dumps(entry).encode())


def _capped(text: str) -> str:
    raw = text.encode()
    return text if len(raw) <= MAX_ENTRY_BYTES else raw[:MAX_ENTRY_BYTES].decode(errors="ignore") + CUT_MARK


class History:
    def __init__(self, entries: list[dict[str, Any]] | None = None, *, trimmed: bool = False) -> None:
        self.entries = list(entries or [])
        self.trimmed = trimmed
        self._sizes = [_size(entry) for entry in self.entries]
        self._bytes = sum(self._sizes)  # kept as entries change: the bound never re-reads the whole history
        self._streaming = False  # an answer arrives in chunks; a notice after it is a text of its own

    def user(self, text: str) -> None:
        self._add({"kind": "user", "text": _capped(text)})

    def agent(self, text: str) -> None:
        last = self.entries[-1] if self.entries else None
        if self._streaming and last is not None and last["kind"] == "agent":
            if self._sizes[-1] < MAX_ENTRY_BYTES:
                added = text if self._sizes[-1] + len(text.encode()) <= MAX_ENTRY_BYTES else CUT_MARK
                last["text"] += added
                self._grow(len(added.encode()))
        else:
            self._add({"kind": "agent", "text": _capped(text)})
        self._streaming = True
        self._bound()

    def end_text(self) -> None:
        self._streaming = False

    def event(self, event: dict[str, Any]) -> None:
        # A tool call keeps its name and outcome only: its input and output can carry file contents or secrets.
        if event.get("kind") == "tool_use":
            call_id = str(event["tool_use_id"])
            if not any(entry.get("id") == call_id for entry in self.entries):
                self._add({"kind": "tool", "id": call_id, "tool": str(event["tool"]), "status": "pending"})
        elif event.get("kind") == "tool_result":
            for entry in self.entries:
                if entry.get("id") == str(event["tool_use_id"]):
                    entry["status"] = "failed" if event.get("is_error") else "completed"

    def replay(self) -> list[dict[str, Any]]:
        from .acp_updates import agent_text, tool_kind

        updates = [agent_text(TRIMMED_NOTICE)] if self.trimmed else []
        for entry in self.entries:
            if entry["kind"] == "user":
                updates.append({"sessionUpdate": "user_message_chunk",
                                "content": {"type": "text", "text": entry["text"]}})
            elif entry["kind"] == "agent":
                updates.append(agent_text(entry["text"]))
            else:
                updates.append({"sessionUpdate": "tool_call", "toolCallId": entry["id"], "title": entry["tool"],
                                "kind": tool_kind(entry["tool"]), "status": entry["status"]})
        return updates

    def _add(self, entry: dict[str, Any]) -> None:
        self._streaming = False
        self.entries.append(entry)
        self._sizes.append(0)
        self._grow(_size(entry))
        self._bound()

    def _grow(self, size: int) -> None:
        self._sizes[-1] += size
        self._bytes += size

    def _bound(self) -> None:
        while len(self.entries) > 1 and (len(self.entries) > MAX_ENTRIES or self._bytes > MAX_TEXT_BYTES):
            self.entries.pop(0)
            self._bytes -= self._sizes.pop(0)
            self.trimmed = True


def load_refusal(record: dict[str, Any], *, engine: str, cwd: Any, user: str) -> str:
    # The engine's conversation is kept per engine, folder and person: any other combination resumes nothing of it.
    if record.get("engine") != engine:
        return "engine_changed"
    if record.get("cwd") != cwd:
        return "cwd_changed"
    if not user:
        return "not_signed_in"
    return "user_changed" if record.get("user_id") != user else ""


def opened_refusal(record: dict[str, Any], *, workspace_id: str, profile: str) -> str:
    if record.get("workspace_id") != workspace_id:
        return "workspace_changed"
    return "profile_changed" if record.get("profile") != profile else ""


def _readable(record: Any, session_id: str) -> bool:
    if not isinstance(record, dict) or record.get("session_id") != session_id:
        return False
    if not all(isinstance(record.get(name), str) for name in ("engine", "cwd", "user_id", "workspace_id", "profile")):
        return False
    history = record.get("history")
    return (record.get("resume_id") is None or isinstance(record.get("resume_id"), str)) and isinstance(
        history, list) and all(isinstance(entry, dict) and entry.get("kind") in _TEXT_FIELDS and all(
            isinstance(entry.get(name), str) for name in _TEXT_FIELDS[entry["kind"]]) for entry in history)


class AcpStore:
    def __init__(self, state: LocalState) -> None:
        self.state = state
        self.root = state.root / STORE_DIR

    def path(self, session_id: str, suffix: str = ".json") -> Path | None:
        return self.root / f"{session_id}{suffix}" if _SESSION_ID.fullmatch(session_id or "") else None

    def read(self, session_id: str) -> dict[str, Any] | None:
        path = self.path(session_id)
        if path is None or not path.exists():
            return None
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise StateUnreadableError(session_id) from None
        if not _readable(record, session_id):
            raise StateUnreadableError(session_id)
        return record

    def _private_root(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.root, 0o700)  # a conversation's text stays the person's own, whatever the state dir shares

    def write(self, record: dict[str, Any]) -> None:
        path = self.path(str(record["session_id"]))
        if path is None:
            return
        self._private_root()
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(self.root))
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump({**record, "updated_at": time.time()}, handle)
                handle.flush()
                os.fsync(handle.fileno())  # a crash never leaves an empty record behind the rename
            os.replace(tmp_name, path)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise
        self.prune()

    def hold(self, session_id: str) -> IO[str] | None:
        # Held for the session's life by the process that has it open; the lock goes with the process.
        path = self.path(session_id, ".lock")
        if path is None:
            return None
        self._private_root()
        handle = open(path, "a", encoding="utf-8")  # noqa: SIM115 - closed with the session's runtime
        os.chmod(path, 0o600)
        try:
            import fcntl  # noqa: PLC0415 - POSIX only; the native Windows pet imports this module without locking

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except ImportError:
            return handle
        except OSError:
            handle.close()
            return None
        return handle

    def forget(self, session_id: str) -> None:
        for suffix in (".json", ".lock"):
            if (path := self.path(session_id, suffix)) is not None:
                with contextlib.suppress(FileNotFoundError):
                    path.unlink()

    def prune(self, *, now: float | None = None) -> None:
        now = time.time() if now is None else now
        dated = []
        for found in self.root.glob("*.json"):
            with contextlib.suppress(FileNotFoundError):  # another process pruned it first
                dated.append((found.stat().st_mtime, found))
        for index, (moment, found) in enumerate(sorted(dated, reverse=True)):
            if index >= MAX_SESSIONS or now - moment > MAX_AGE_SECONDS:
                with contextlib.suppress(FileNotFoundError):
                    found.unlink()


__all__ = ["AcpStore", "History", "MAX_ENTRIES", "StateUnreadableError", "history_prompt", "load_refusal",
           "opened_refusal", "signed_in_user"]
