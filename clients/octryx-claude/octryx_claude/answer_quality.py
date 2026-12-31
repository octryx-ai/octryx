"""Evidence checks for native hooks and job drivers. Persist no document or answer text."""

from __future__ import annotations

import contextlib
import sys
from pathlib import Path
from typing import Any

from .answer_quality_claims import _REF as _REF
from .answer_quality_claims import _blocks as _blocks
from .answer_quality_claims import _consequential as _consequential
from .answer_quality_claims import _supported as _supported
from .answer_quality_claims import _unattributed_status as _unattributed_status
from .answer_quality_evidence import _TOOLS, _turn, observe
from .answer_quality_evidence import _result as _result
from .answer_quality_evidence import facts as facts
from .answer_quality_findings import findings as findings
from .answer_quality_request import guide_job as guide_job
from .answer_quality_request import instructions
from .answer_quality_request import research_brief as research_brief
from .answer_quality_request import word_limit as word_limit
from .answer_quality_review import advisory_only, reinstate, review
from .answer_quality_rules import _RULES as _RULES
from .answer_quality_rules import _SCOPE as _SCOPE
from .answer_quality_scope import _MAX_TEXT as _MAX_TEXT
from .answer_quality_scope import scope as scope
from .answer_quality_text import _cited as _cited
from .answer_quality_text import _digest
from .answer_quality_text import _sentences as _sentences
from .answer_quality_text import prose as prose
from .state import read_json
from .state import write_private_json as write_private_json


def on_hook(state, context, hook: dict) -> dict | None:
    try:
        if context is None or hook.get("agent_id"):
            return None
        folder = state.session_dir(context.session_key)
        if (folder / "quality-job").exists():
            # One fresh prepared session per device offer. Its driver reviews the exact
            # result before replaying Stop, even across native continuation turn IDs.
            observe(folder, {**hook, "prompt_id": folder.name})
            return None
        if hook.get("hook_event_name") == "Stop":
            return review(folder, hook)
        if hook.get("hook_event_name") == "UserPromptSubmit" and _turn(hook):
            instructions(folder, str(hook.get("prompt", "")), _turn(hook))
        else:
            observe(folder, hook)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        return None
    return None


def finish(folder: Path) -> None:
    with contextlib.suppress(OSError):
        for path in folder.glob("quality-*"):
            if path.name.startswith("quality-verdict-"):
                verdict = read_json(path)
                if verdict.get("state") in {"unresolved", "revise", "warning"}:
                    print("Octryx: answer quality concerns remain. Review the cited evidence.", file=sys.stderr)
            else:
                path.unlink(missing_ok=True)


def begin_job(prepared: Any, prompt: str) -> Path | None:
    home = prepared.env.get("OCTRYX_CLAUDE_HOME")
    if not home:
        return None
    folder = Path(home) / "sessions" / prepared.session_key
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "quality-job").touch(mode=0o600)
    instructions(folder, prompt, _digest(folder.name)[:24])
    return folder


def check_job(folder: Path | None, result: dict, kept: dict[str, str] | None = None) -> str | None:
    # ``kept`` is the driver's memory of the last answer with only advisory issues. It is never written to disk.
    kept = {} if kept is None else kept
    if folder is None:
        return None
    hook = {"hook_event_name": "Stop", "prompt_id": folder.name, "last_assistant_message": result.get("result_text")}
    feedback = review(folder, hook)
    verdict = read_json(folder / f"quality-verdict-{_turn(hook)}.json")
    revision = folder / "quality-revising"
    if feedback:
        revision.touch(mode=0o600)
        if advisory_only(verdict):
            kept["answer"] = result["result_text"]
        return feedback["reason"]
    revision.unlink(missing_ok=True)
    earlier = kept.pop("answer", "")  # Only for this correction, never for a later continuation.
    if verdict.get("issues") and verdict.get("state") != "warning":
        if earlier and reinstate(folder, _turn(hook), earlier):
            result["result_text"] = earlier
            return None
        result.update(status="error", error="answer_quality_unresolved", result_text="")
        return ""
    return None


def revision_denies(folder: Path, tool: str) -> bool:
    return (folder / "quality-revising").exists() and tool not in _TOOLS
