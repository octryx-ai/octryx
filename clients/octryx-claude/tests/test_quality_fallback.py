"""A failed wording revision falls back to the earlier grounded answer, which only the driver's memory holds."""

import asyncio

import pytest

from octryx_claude import answer_quality as qa
from octryx_claude import codex_driver, plain_driver
from tests.codex_appserver_fake import fake_appserver
from tests.codex_driver_support import codex_prepared, stop_replay
from tests.plain_driver_support import _prepared

KEY = "a" * 32 + ":7"
LATER = "a" * 32 + ":9"
LISTED = "c" * 32 + ":4"
UNKNOWN = "b" * 32 + ":2"
BRIEF = "Answer briefly with evidence keys and knowledge_read."
GROUNDED = f"According to the report, the export is not possible {KEY}. Implementation is not verified."
UNREAD = GROUNDED.replace(KEY, LISTED)
INVENTED = GROUNDED.replace(KEY, UNKNOWN)
LONG = GROUNDED + " word" * 130
UNATTRIBUTED = f"It is deployed. {KEY}"


def _observe(folder, tool, response):
    qa.observe(folder, {"prompt_id": folder.name, "hook_event_name": "PostToolUse",
                        "tool_name": f"mcp__octryx_knowledge__knowledge_{tool}", "tool_response": response})


def _evidence(folder):
    _observe(folder, "search", {"state": "ok", "evidence": [{"evidence_key": LISTED, "excerpt": "Hit"}]})
    _observe(folder, "read", {"state": "ok", "passage_keys": [KEY], "text": "The export is not possible."})


def _job(folder):
    (folder / "quality-job").touch()
    qa.instructions(folder, BRIEF, qa._digest(folder.name)[:24])
    _evidence(folder)


def _check(folder, answer, kept):
    result = {"status": "success", "result_text": answer}
    return qa.check_job(folder, result, kept), result


def _verdict(folder):
    return qa.read_json(next(folder.glob("quality-verdict-*")))


@pytest.mark.parametrize("last", [INVENTED, UNREAD, ""])
def test_a_regressed_length_revision_returns_the_grounded_answer_as_a_warning(tmp_path, last):
    _job(tmp_path)
    kept = {}
    assert _check(tmp_path, UNREAD, kept)[0] and kept == {}
    assert "unread_citation" in _verdict(tmp_path)["issues"]
    assert _check(tmp_path, LONG, kept)[0]
    assert _verdict(tmp_path)["issues"] == ["too_long"] and _verdict(tmp_path)["writing_retry"]
    assert all("word word" not in path.read_text() for path in tmp_path.iterdir())
    assert _check(tmp_path, last, kept) == (None, {"status": "success", "result_text": LONG})
    verdict = _verdict(tmp_path)
    assert verdict["state"] == "warning" and verdict["issues"] == ["too_long"]
    assert verdict["answer_digest"] == qa._digest(LONG)
    assert all("word word" not in path.read_text() for path in tmp_path.iterdir())
    assert not qa.revision_denies(tmp_path, "Bash")


def test_an_answer_that_never_was_grounded_is_not_returned(tmp_path):
    _job(tmp_path)
    kept = {}
    assert _check(tmp_path, UNREAD, kept)[0]
    final, result = _check(tmp_path, INVENTED, kept)
    assert final == "" and result["result_text"] == "" and result["error"] == "answer_quality_unresolved"


def test_the_earlier_answer_is_checked_against_evidence_opened_during_the_revision(tmp_path):
    _job(tmp_path)
    kept = {}
    assert _check(tmp_path, UNREAD, kept)[0] and _check(tmp_path, LONG, kept)[0]
    _observe(tmp_path, "read", {
        "state": "ok", "current": True, "passage_keys": [LATER], "text": "Data",
        "decision_context": {"chronology": {"histories": [{"latest_report_key": LATER, "events": [
            {"evidence_key": LATER, "recorded_on": "2025-01-10", "signals": ["implementation_report"]}]}]}}})
    final, result = _check(tmp_path, INVENTED, kept)
    assert final == "" and result["result_text"] == "" and result["error"] == "answer_quality_unresolved"


def test_an_accepted_revision_drops_the_earlier_answer(tmp_path):
    _job(tmp_path)
    kept = {}
    assert _check(tmp_path, UNREAD, kept)[0] and _check(tmp_path, LONG, kept)[0]
    assert _check(tmp_path, GROUNDED, kept)[0] is None and kept == {}
    final, result = _check(tmp_path, INVENTED, kept)
    assert final == "" and result["result_text"] == ""


def test_the_plain_driver_returns_the_earlier_answer_and_verifies_once(tmp_path, monkeypatch):
    prepared = _prepared(tmp_path)
    prepared.env["OCTRYX_CLAUDE_HOME"] = str(tmp_path)
    folder = tmp_path / "sessions" / prepared.session_key
    answers, prompts, verified = [UNREAD, LONG, INVENTED], [], []

    async def process(self, prepared, *, prompt, **kwargs):
        if not prompts:
            _evidence(folder)
        prompts.append(prompt)
        return {"status": "success", "claude_session_id": "thread", "result_text": answers[len(prompts) - 1]}

    monkeypatch.setattr(plain_driver.PlainCliDriver, "_run_process", process)
    monkeypatch.setattr(plain_driver, "replay_stop", lambda *_: verified.append(len(prompts)))
    monkeypatch.setattr(plain_driver, "replay_session_end", lambda *_: True)
    result = asyncio.run(plain_driver.PlainCliDriver().run_turn(prepared, cwd=str(tmp_path), prompt=BRIEF,
                                                                resume=None, emit=None))
    assert result["status"] == "success" and result["result_text"] == LONG and "error" not in result
    assert len(prompts) == 3 and verified == [3]
    assert [path.name.startswith("quality-verdict-") for path in folder.glob("quality-*")] == [True]


def test_the_codex_driver_returns_the_earlier_answer_and_verifies_once(tmp_path, monkeypatch):
    prepared = codex_prepared(tmp_path)
    folder = prepared.settings_path.parent
    verify, verified = stop_replay((None, True)), []
    original = codex_driver.CodexDriver._turn_once

    def judge(*args, **kwargs):
        verified.append(True)
        return verify(*args, **kwargs)

    async def turn_once(self, *args, **kwargs):
        if not list(folder.glob("quality-verdict-*")):
            _evidence(folder)
        return await original(self, *args, **kwargs)

    async def emit(_event):
        return None

    monkeypatch.setattr(plain_driver, "judged_stop", judge)
    monkeypatch.setattr(codex_driver, "MCP_READY_POLL_SECONDS", 0.01)
    monkeypatch.setattr(codex_driver.CodexDriver, "_turn_once", turn_once)
    turns = [[{"notify": "item/completed", "params": {"item": {
        "id": "m1", "type": "agentMessage", "text": text, "phase": None}}}]
        for text in (UNKNOWN, UNATTRIBUTED, UNKNOWN)]
    codex = fake_appserver(tmp_path / "bin", turns=turns)
    work = tmp_path / "work"
    work.mkdir()
    result = asyncio.run(codex_driver.CodexDriver(str(codex)).run_turn(
        prepared, cwd=str(work), prompt="Build S1", resume=None, emit=emit))
    assert result["status"] == "success" and result["result_text"] == UNATTRIBUTED and "error" not in result
    assert verified == [True]
