"""Conditional explanations: the guidance reaches first attempts and revisions, and never rejects an answer."""

from __future__ import annotations

import asyncio
import io
import json

import httpx
import pytest

from octryx_claude import answer_quality as qa
from octryx_claude import codex_driver, hooks, plain_driver, session_hooks
from octryx_claude.answer_quality_rules import _CONDITIONAL, _INTERPRET
from octryx_claude.state import LocalState
from tests.codex_appserver_fake import calls, fake_appserver
from tests.codex_driver_support import codex_prepared, stop_replay
from tests.plain_driver_support import _prepared

from .conftest import BASE_URL

SESSION = "00000000-0000-4000-8000-0000000000dd"
KEY = "a" * 32 + ":7"
UNKNOWN = "b" * 32 + ":2"
PROMPT = "Answer briefly with evidence keys and knowledge_read."
SILENT = "If no lock is held, the job does not start."
MECHANISM = SILENT + " A missing lock is the sole condition that blocks a start."
UNVERIFIED = f"If no lock is held, the job does not start {UNKNOWN}."
BARE_EN = f"If no lock is held, the job does not start {KEY}. Then the job would start {KEY}."
INFERRED_EN = (f"If no lock is held, the job does not start {KEY}. "
               f"A missing lock is the sole condition that blocks a start {KEY}. "
               "Inference: if a lock is held, the job would start.")
OPEN_EN = (f"If no lock is held, the job does not start {KEY}. "
           "The sources do not establish what happens if a lock is held.")
BARE_DE = f"Wenn keine Sperre besteht, startet der Auftrag nicht {KEY}. Dann würde der Auftrag starten {KEY}."
INFERRED_DE = (f"Wenn keine Sperre besteht, startet der Auftrag nicht {KEY}. "
               f"Nur eine fehlende Sperre blockiert den Start {KEY}. "
               "Ableitung: Wenn eine Sperre besteht, würde der Auftrag starten.")
OPEN_DE = (f"Wenn keine Sperre besteht, startet der Auftrag nicht {KEY}. "
           "Was bei bestehender Sperre geschieht, ist nicht belegt.")
CONDITIONAL_QUESTIONS = [
    "Was wäre, wenn keine Sperre besteht? Nutze knowledge_read.",
    "Nutze knowledge_read und erkläre, was wäre, wenn keine Sperre besteht.",
    "Does the job start if no lock is held? Use knowledge_read.",
    "If version 1.2 holds no lock, does the job start? Use knowledge_read.",
    "Startet der Auftrag, wenn keine Sperre besteht? Nutze knowledge_read.",
    "Startet der Auftrag, falls keine Sperre besteht? Nutze knowledge_read.",
]


def _read_event(turn, text=MECHANISM):
    return {"prompt_id": turn, "hook_event_name": "PostToolUse",
            "tool_name": "mcp__octryx-knowledge__knowledge_read",
            "tool_response": {"state": "ok", "passage_keys": [KEY], "text": text}}


def _hook_env(monkeypatch, hook_input):
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(json.dumps(hook_input).encode())))
    monkeypatch.setenv("OCTRYX_BASE_URL", BASE_URL)
    monkeypatch.setenv("OCTRYX_SESSION_KEY", SESSION)
    monkeypatch.setenv("OCTRYX_WORKSPACE_ID", "ws-1")


def _no_platform_call(request):
    raise AssertionError(f"unexpected platform call: {request.url.path}")


def test_guidance_requires_support_for_the_opposite_case():
    for clause in (
        "State each condition together with its consequence.",
        "in the answer language",
        "Keep each negation and its scope as in the source.",
        "Evidence for one case does not establish the opposite.",
        "State the opposite only if a cited passage states it, "
        "or label it an inference if a cited mechanism supports it.",
        "If it was requested but is unsupported, say the sources do not establish it. Otherwise omit it.",
        "Losing a guarantee does not prove failure.",
        "Even in an inference, say 'may' or 'can' unless the evidence establishes certainty.",
    ):
        assert clause in _CONDITIONAL
    assert len(_CONDITIONAL.split()) <= 105
    assert "give the outcome the sources support or say that they do not establish it" in _INTERPRET


@pytest.mark.parametrize("prompt", [
    PROMPT,
    "Antworte knapp mit knowledge_read.",
    "Why does the job stop? Use knowledge_read.",
    "Warum stoppt der Auftrag? Nutze knowledge_read.",
    "What happens without a lock? Use knowledge_read.",
    "Was passiert ohne Sperre? Nutze knowledge_read.",
    *CONDITIONAL_QUESTIONS,
])
def test_first_attempt_is_guided_once(prompt):
    guided = qa.guide_job(prompt)
    assert guided.count(_CONDITIONAL) == 1
    # The prompt hook of a managed session sees the guided prompt and must not repeat the brief.
    assert qa.guide_job(guided) == guided and not qa.research_brief(guided)


@pytest.mark.parametrize("prompt", [
    "Build it", "Why does the job stop?", "Explain knowledge_read", "Does the job start if no lock is held?",
    "If needed, use knowledge_read.", "If needed, use knowledge_read. Which job runs first?",
])
def test_other_prompts_stay_unchanged(prompt):
    assert qa.guide_job(prompt) == prompt


@pytest.mark.parametrize("prompt", CONDITIONAL_QUESTIONS)
def test_conditional_questions_add_no_review_flag(tmp_path, prompt):
    qa.instructions(tmp_path, prompt, "turn")
    flags = qa.read_json(tmp_path / "quality-request-turn.json")
    assert [name for name, value in flags.items() if value] == ["read"]


def test_native_hooks_guide_the_first_attempt_and_the_revision(state, monkeypatch, capsys):
    with httpx.Client(transport=httpx.MockTransport(_no_platform_call)) as http:
        _hook_env(monkeypatch, {"hook_event_name": "UserPromptSubmit", "prompt_id": "q", "prompt": PROMPT})
        assert session_hooks.run_user_prompt_submit(state, http) == 0
        first = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
        assert first.count(_CONDITIONAL) == 1

        qa.observe(state.session_dir(SESSION), _read_event("q"))
        _hook_env(monkeypatch, {"hook_event_name": "Stop", "prompt_id": "q", "last_assistant_message": UNVERIFIED})
        assert hooks.run_stop(state, http) == 0
    correction = json.loads(capsys.readouterr().out)
    assert correction["decision"] == "block" and correction["reason"].count(_CONDITIONAL) == 1
    assert "no lock is held" not in correction["reason"]  # the draft is never echoed


@pytest.mark.parametrize("prompt", [PROMPT, "Why does the job stop? Use knowledge_read."])
def test_prompt_hook_does_not_repeat_the_guidance_of_a_managed_revision(state, monkeypatch, capsys, prompt):
    folder = state.session_dir(SESSION)
    (folder / "quality-job").touch()
    qa.instructions(folder, prompt, qa._turn({"prompt_id": folder.name}))
    qa.observe(folder, _read_event(folder.name))
    correction = qa.check_job(folder, {"result_text": UNVERIFIED})
    assert correction.count(_CONDITIONAL) == 1 and "knowledge_read" in correction

    _hook_env(monkeypatch, {"hook_event_name": "UserPromptSubmit", "prompt_id": "q2", "prompt": correction})
    with httpx.Client(transport=httpx.MockTransport(_no_platform_call)) as http:
        assert session_hooks.run_user_prompt_submit(state, http) == 0
    assert "Octryx Knowledge:" not in capsys.readouterr().out


def test_managed_claude_guides_each_round_once(tmp_path, monkeypatch):
    prepared = _prepared(tmp_path)
    prepared.env["OCTRYX_CLAUDE_HOME"] = str(tmp_path)
    folder = LocalState(tmp_path).session_dir(prepared.session_key)
    prompts = []

    async def process(self, prepared, *, prompt, **kwargs):
        prompts.append(prompt)
        qa.observe(folder, _read_event(folder.name))
        return {"status": "success", "claude_session_id": "thread",
                "result_text": UNVERIFIED if len(prompts) == 1 else INFERRED_EN}

    monkeypatch.setattr(plain_driver.PlainCliDriver, "_run_process", process)
    monkeypatch.setattr(plain_driver, "replay_stop", lambda *_: None)
    monkeypatch.setattr(plain_driver, "replay_session_end", lambda *_: True)
    result = asyncio.run(plain_driver.PlainCliDriver().run_turn(
        prepared, cwd=str(tmp_path), prompt=PROMPT, resume=None, emit=None))
    assert [prompt.count(_CONDITIONAL) for prompt in prompts] == [1, 1]
    assert [qa.research_brief(prompt) for prompt in prompts] == ["", ""]  # what the prompt hook would add
    assert result["status"] == "success" and result["result_text"] == INFERRED_EN


def test_managed_codex_guides_each_round_once(tmp_path, monkeypatch):
    prepared = codex_prepared(tmp_path)
    folder = prepared.settings_path.parent
    work = tmp_path / "work"
    work.mkdir()
    original = codex_driver.CodexDriver._turn_once

    async def turn_once(self, *args, **kwargs):
        qa.observe(folder, _read_event(folder.name))
        return await original(self, *args, **kwargs)

    async def emit(event):
        pass

    monkeypatch.setattr(codex_driver.CodexDriver, "_turn_once", turn_once)
    monkeypatch.setattr(codex_driver, "MCP_READY_POLL_SECONDS", 0.01)
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay((None, True)))
    turns = [[{"notify": "item/completed", "params": {"item": {"id": "m1", "type": "agentMessage", "text": text}}}]
             for text in (UNVERIFIED, INFERRED_EN)]
    codex = fake_appserver(tmp_path / "bin", turns=turns)
    result = asyncio.run(codex_driver.CodexDriver(str(codex)).run_turn(
        prepared, cwd=str(work), prompt=PROMPT, resume=None, decide=None, emit=emit))
    prompts = [call["params"]["input"][0]["text"] for call in calls(tmp_path / "bin")
               if call.get("method") == "turn/start"]
    assert [prompt.count(_CONDITIONAL) for prompt in prompts] == [1, 1]
    assert result["status"] == "success" and result["result_text"] == INFERRED_EN


@pytest.mark.parametrize("managed", [False, True])
@pytest.mark.parametrize(("source", "answer"), [
    (MECHANISM, INFERRED_EN), (MECHANISM, INFERRED_DE),
    (SILENT, OPEN_EN), (SILENT, OPEN_DE),
    # Not supported by the source. No check judges that, so only the guidance addresses it.
    (SILENT, BARE_EN), (SILENT, BARE_DE),
])
def test_conditional_wording_alone_never_requests_a_revision(tmp_path, managed, source, answer):
    qa.instructions(tmp_path, PROMPT, qa._turn({"prompt_id": tmp_path.name}))
    if managed:
        (tmp_path / "quality-job").touch()
    qa.observe(tmp_path, _read_event(tmp_path.name, source))
    if managed:
        result = {"result_text": answer}
        assert qa.check_job(tmp_path, result) is None and result == {"result_text": answer}
    else:
        assert qa.review(tmp_path, {"prompt_id": tmp_path.name, "hook_event_name": "Stop",
                                    "last_assistant_message": answer}) is None
    verdict = qa.read_json(next(tmp_path.glob("quality-verdict-*")))
    assert verdict["issues"] == [] and verdict["state"] == "checked"
