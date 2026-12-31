from __future__ import annotations

import asyncio
import json

import pytest

from octryx_claude import codex_driver, plain_driver
from tests.codex_appserver_fake import fake_appserver
from tests.codex_driver_support import codex_prepared, stop_replay

SECRET = "sk-secret-in-text"
OUTPUT_LIMIT = "stream disconnected before completion: Incomplete response returned, reason: max_output_tokens"


@pytest.mark.parametrize(("error", "kind"), [
    # Structured kinds, plain or as an object with details.
    ({"codexErrorInfo": "contextWindowExceeded"}, "contextWindowExceeded"),
    ({"codexErrorInfo": {"httpConnectionFailed": {"httpStatusCode": 502}}}, "httpConnectionFailed"),
    ({"codexErrorInfo": {"responseStreamDisconnected": {"httpStatusCode": None}}}, "responseStreamDisconnected"),
    ({"codexErrorInfo": {"responseTooManyFailedAttempts": {"httpStatusCode": 503}}}, "responseTooManyFailedAttempts"),
    # Codex's own wording, where the structured kind does not say what failed.
    ({"codexErrorInfo": "other", "message": OUTPUT_LIMIT}, "maxOutputTokens"),
    ({"message": OUTPUT_LIMIT}, "maxOutputTokens"),
    ({"codexErrorInfo": {"responseStreamDisconnected": {}}, "message": OUTPUT_LIMIT}, "maxOutputTokens"),
    ({"codexErrorInfo": "other", "message": "x", "additionalDetails": OUTPUT_LIMIT}, "maxOutputTokens"),
    ({"message": "Codex ran out of room in the model\u2019s context window. Start a new thread."},
     "contextWindowExceeded"),
    ({"message": "stream disconnected before completion: stream closed before response.completed"},
     "responseStreamDisconnected"),
    # A specific structured kind wins over the message.
    ({"codexErrorInfo": "badRequest", "message": OUTPUT_LIMIT}, "badRequest"),
    ({"message": "Incomplete response, reason: max_output_tokens"}, "maxOutputTokens"),
    ({"incomplete_details": {"reason": "max_output_tokens"}}, "maxOutputTokens"),
    ({"incomplete_details": {"reason": SECRET}}, "other"),
    ({"message": OUTPUT_LIMIT + "_other"}, "other"),
    # Nothing is guessed.
    ({"codexErrorInfo": "other", "message": "stopped after 8192 tokens"}, "other"),
    ({"message": "stream disconnected before completion: Incomplete response returned, reason: content_filter"},
     "other"),
    ({"message": f"stream disconnected before completion: {SECRET}"}, "other"),
    ({"message": f"The tool printed: {OUTPUT_LIMIT}"}, "other"),
    ({"codexErrorInfo": SECRET, "message": SECRET}, "other"),
    ({"codexErrorInfo": {SECRET: {}}}, "other"),
    ({"codexErrorInfo": ["badRequest"], "message": {"text": OUTPUT_LIMIT}}, "other"),
    (None, "other"),
    (SECRET, "other"),
])
def test_an_error_gets_a_fixed_label(error, kind):
    assert codex_driver.error_kind(error) == f"codex_error_{kind}"


def _error(**error):
    return {"notify": "error", "params": {"willRetry": False, "error": error}}


@pytest.mark.parametrize(("turn", "error"), [
    ([_error(message=OUTPUT_LIMIT, codexErrorInfo="other"), {"status": "failed"}], "codex_error_maxOutputTokens"),
    ([{"status": "failed", "error": {"message": SECRET, "codexErrorInfo": "contextWindowExceeded"}}],
     "codex_error_contextWindowExceeded"),
    # The turn's failure completes an unclear error event and never replaces a clear one.
    ([_error(message=SECRET), {"status": "failed", "error": {"message": OUTPUT_LIMIT}}],
     "codex_error_maxOutputTokens"),
    ([_error(message=SECRET, codexErrorInfo="serverOverloaded"),
      {"status": "failed", "error": {"message": OUTPUT_LIMIT}}], "codex_error_serverOverloaded"),
    ([_error(message=SECRET), {"status": "failed", "error": {"message": SECRET}}], "codex_error_other"),
    ([{"status": "failed", "error": {"message": SECRET, "codexErrorInfo": "other"}}], "codex_turn_failed"),
    ([{"status": "interrupted", "error": {"message": SECRET, "codexErrorInfo": "badRequest"}}],
     "codex_turn_interrupted"),
])
def test_a_failed_turn_reports_the_clearest_label_and_no_free_text(tmp_path, monkeypatch, turn, error):
    monkeypatch.setattr(plain_driver, "judged_stop", stop_replay((None, True)))
    monkeypatch.setattr(codex_driver, "MCP_READY_POLL_SECONDS", 0.01)
    codex = fake_appserver(tmp_path / "bin", turns=[turn])
    work = tmp_path / "work"
    work.mkdir()
    events: list[dict] = []

    async def emit(event):
        events.append(event)

    result = asyncio.run(codex_driver.CodexDriver(str(codex)).run_turn(
        codex_prepared(tmp_path), cwd=str(work), prompt="Build S1", resume=None, emit=emit))
    assert (result["status"], result["error"]) == ("error", error)
    assert SECRET not in json.dumps([result, events])


@pytest.mark.parametrize(("kind", "detail", "expected"), [
    ("httpConnectionFailed", "malformed", ""),
    ("responseStreamDisconnected", {"httpStatusCode": 429}, "rate_limit"),
    ("responseTooManyFailedAttempts", {"httpStatusCode": 429}, "rate_limit"),
    ("responseTooManyFailedAttempts", {"httpStatusCode": 503}, ""),
])
def test_limit_details(kind, detail, expected):
    assert codex_driver.limit_code({"codexErrorInfo": {kind: detail}}) == expected
