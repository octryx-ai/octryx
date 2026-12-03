"""The OpenAI chat-completions shape over invocations: a model is an agent or a workflow of the key's Workspace."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

from fastapi.responses import JSONResponse
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ....models import AgentDefinition, FlowDefinition, FlowDefinitionVersion, User
from ...agent_visibility import visible_agent_clause, workspace_agent_clause

AGENT_PREFIX = "octryx-agent/"
WORKFLOW_PREFIX = "octryx-workflow/"
_TARGETS = {AGENT_PREFIX: "agent", WORKFLOW_PREFIX: "workflow"}
# Fields an OpenAI client may send that this endpoint cannot honour: refused by name, never silently dropped.
_REFUSED_FIELDS = {"tools": "tools_not_supported", "functions": "tools_not_supported",
                   "tool_choice": "tools_not_supported", "function_call": "tools_not_supported",
                   "logprobs": "logprobs_not_supported", "top_logprobs": "logprobs_not_supported"}


def openai_error(status: int, code: str, message: str, **extra: Any) -> JSONResponse:
    kind = "invalid_request_error" if status < 500 else "server_error"
    return JSONResponse(status_code=status, content={"error": {"message": message, "type": kind, "code": code,
                                                               "param": None, **extra}})


@dataclass(frozen=True)
class Target:
    kind: str
    key: str


def target_of(model: Any) -> Target | None:
    name = str(model or "")
    for prefix, kind in _TARGETS.items():
        if name.startswith(prefix) and len(name) > len(prefix):
            return Target(kind, name[len(prefix):])
    return None


def request_refusal(body: dict[str, Any]) -> JSONResponse | None:
    for name, code in _REFUSED_FIELDS.items():
        if body.get(name) not in (None, False, [], {}):
            return openai_error(400, code, f"This endpoint runs Octryx agents and workflows; it does not take {name}.")
    n = body.get("n", 1)
    if n is not None and (isinstance(n, bool) or n != 1):
        return openai_error(400, "n_not_supported", "Only one choice (n = 1) is answered.")
    if target_of(body.get("model")) is None:
        return openai_error(404, "model_not_found", "The model is an Octryx agent (octryx-agent/<id>) or workflow "
                                                    "(octryx-workflow/<key>) of the key's Workspace.")
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages or _text(messages[-1]) is None \
            or messages[-1].get("role") != "user":
        return openai_error(400, "last_message_not_user", "The last message is the user's input.")
    return None


def _text(message: Any) -> str | None:
    if not isinstance(message, dict):
        return None
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [part.get("text") for part in content if isinstance(part, dict) and part.get("type") == "text"]
        return "\n".join(str(part) for part in parts if part) or None
    return None


def prompt_of(messages: list[dict[str, Any]], *, in_thread: bool) -> str:
    last = str(_text(messages[-1]) or "")
    earlier = [] if in_thread else [m for m in messages[:-1] if _text(m)]
    if not earlier:
        return last
    # The caller's own conversation: context for this turn, in its words, not the agent's instructions.
    history = "\n".join(f"{m.get('role') or 'user'}: {_text(m)}" for m in earlier)
    return f"The conversation so far:\n{history}\n\nThe new message:\n{last}"


async def offered_models(db: AsyncSession, user: User, workspace_id: str) -> list[dict[str, Any]]:
    agents = (await db.execute(select(AgentDefinition.id, AgentDefinition.name).where(
        await visible_agent_clause(db, user.id), workspace_agent_clause(workspace_id))
        .order_by(AgentDefinition.name))).all()
    flows = (await db.execute(select(FlowDefinition.key, FlowDefinition.name, FlowDefinitionVersion.definition_json)
                              .join(FlowDefinitionVersion,
                                    FlowDefinitionVersion.id == FlowDefinition.current_version_id)
                              .where(FlowDefinition.status == "published", FlowDefinition.is_active.is_(True),
                                     FlowDefinitionVersion.status == "published",
                                     or_(FlowDefinition.project_id.is_(None),
                                         FlowDefinition.project_id == workspace_id))
                              .order_by(FlowDefinition.key))).all()
    created = int(time.time())
    models = [{"id": f"{AGENT_PREFIX}{agent_id}", "object": "model", "created": created, "owned_by": "octryx",
               "name": name} for agent_id, name in agents]
    seen: set[str] = set()
    for key, name, definition in flows:
        if key not in seen and dict(definition or {}).get("execution_kind") == "phased":
            seen.add(key)
            models.append({"id": f"{WORKFLOW_PREFIX}{key}", "object": "model", "created": created,
                           "owned_by": "octryx", "name": name})
    return models


def answer_text(result: dict[str, Any] | None) -> str:
    result = result or {}
    if isinstance(result.get("answer"), str):
        return result["answer"]
    return json.dumps({key: value for key, value in result.items() if value}, default=str)


def completion(invocation_id: str, model: str, text: str) -> dict[str, Any]:
    return {"id": f"chatcmpl-{invocation_id}", "object": "chat.completion", "created": int(time.time()),
            "model": model, "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                         "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}


def chunk(invocation_id: str, model: str, delta: dict[str, Any], finish: str | None = None) -> str:
    body = {"id": f"chatcmpl-{invocation_id}", "object": "chat.completion.chunk", "created": int(time.time()),
            "model": model, "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    return f"data: {json.dumps(body)}\n\n"


__all__ = [
    "AGENT_PREFIX", "WORKFLOW_PREFIX", "Target", "answer_text", "chunk", "completion", "offered_models",
    "openai_error", "prompt_of", "request_refusal", "target_of",
]
