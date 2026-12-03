"""``session/load`` and keeping an editor session for it: the parts of ``AcpAgent`` that read and write the launcher's
session store. A session is held by one ``octryx acp`` process at a time."""

from __future__ import annotations

import sys
from typing import Any

from .acp_session import EditorSession
from .acp_store import AcpStore, History, StateUnreadableError, load_refusal, opened_refusal, signed_in_user
from .acp_wire import RpcError

SESSION_NOT_LOADED = -32052
RESOURCE_NOT_FOUND = -32002  # ACP's own code for an unknown session
NOT_KEPT_NOTICE = "Octryx: this session could not be kept on this computer, so the editor cannot reopen it later.\n\n"


def _not_loaded(reason: str) -> RpcError:
    return RpcError(SESSION_NOT_LOADED, f"session not loaded: {reason.replace('_', ' ')}", {"reason": reason})


class SessionKeeping:
    _store: AcpStore | None
    _engine: str
    _sessions: dict[str, EditorSession]
    _loading: set[str]
    _unkept: set[str]

    async def _open(self, params: dict[str, Any]) -> EditorSession:
        raise NotImplementedError

    def _send(self, session: EditorSession, update: dict[str, Any]) -> None:
        raise NotImplementedError

    def _hold(self, session: EditorSession) -> bool:
        # Another `octryx acp` process that has this session open keeps it: two engines never resume one conversation.
        if self._store is None or not session.user_id:
            return True
        held = self._store.hold(session.session_id)
        if held is None:
            return False
        session.runtime.callback(held.close)
        return True

    async def _load_session(self, params: dict[str, Any]) -> dict[str, Any]:
        session_id = str(params.get("sessionId") or "")
        try:
            record = self._store.read(session_id) if self._store is not None else None
        except StateUnreadableError:
            raise _not_loaded("state_unreadable") from None
        if record is None:  # never made here, pruned or deleted
            raise RpcError(RESOURCE_NOT_FOUND, "unknown sessionId")
        user = signed_in_user(self._store.state)
        if session_id in self._sessions or session_id in self._loading:
            raise _not_loaded("session_open")
        if refusal := load_refusal(record, engine=self._engine, cwd=params.get("cwd"), user=user):
            raise _not_loaded(refusal)
        self._loading.add(session_id)
        try:
            session = await self._open(params)  # a fresh governed session: policy, seat and hooks decide again
            session.session_id, session.claude_session_id, session.user_id = session_id, record["resume_id"], user
            refusal = opened_refusal(record, workspace_id=session.workspace_id, profile=session.profile) or (
                "" if self._hold(session) else "session_open")
            if refusal:
                session.close()
                raise _not_loaded(refusal)
            session.history = History(record["history"], trimmed=record.get("trimmed") is True)
            replay = session.history.replay()
            self._sessions[session_id] = session
        finally:
            self._loading.discard(session_id)
        for update in replay:
            self._send(session, update)
        self._remember(session)
        return {}

    def _remember(self, session: EditorSession) -> None:
        if self._store is None or not session.user_id:  # signed out: nothing a later load could check it against
            return
        try:
            self._store.write({
                "session_id": session.session_id, "engine": self._engine, "cwd": session.cwd,
                "user_id": session.user_id, "workspace_id": session.workspace_id, "profile": session.profile,
                "resume_id": session.claude_session_id, "history": session.history.entries,
                "trimmed": session.history.trimmed})
        except OSError as exc:  # a turn that ran stays a turn that ran: only a later load is lost
            sys.stderr.write(f"octryx-claude: editor session {session.session_id} not kept: {exc}\n")
            if session.session_id not in self._unkept:
                self._unkept.add(session.session_id)
                session.notices.append(NOT_KEPT_NOTICE)


__all__ = ["NOT_KEPT_NOTICE", "RESOURCE_NOT_FOUND", "SESSION_NOT_LOADED", "SessionKeeping"]
