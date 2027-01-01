"""Stored values are masked and unfenced by policies below the models, which load no service."""

from __future__ import annotations

import subprocess
import sys

import pytest

from app.models import Message, Notification, ToolCall
from app.models.runtime.workflow_run import WorkflowRunEvent
from app.services.content_fencing.knowledge import fence_knowledge_result
from app.services.content_fencing.untrusted import untrusted_section

SECRET = "ghp_" + "a1B2" * 9
BODY = "Track expiry dates."


@pytest.mark.parametrize("module", ["app.fence_marks", "app.secret_text", "app.stored_masking"])
def test_a_value_policy_loads_no_service_model_or_database(module):
    script = (f"import sys, {module}\n"
              "print([name for name in sys.modules if name.startswith(('app.services', 'app.models', 'app.db'))])")
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=60, check=False)
    assert (done.returncode, done.stdout.strip()) == (0, "[]"), done.stderr


@pytest.mark.parametrize(("model", "field"), [
    (ToolCall, "parameters"), (ToolCall, "result"), (WorkflowRunEvent, "detail"),
])
def test_a_stored_payload_is_masked_and_the_callers_value_is_not_changed(model, field):
    payload = {"body": f"use {SECRET} now", "password": "hunter2-raw", "items": [SECRET], "count": 3}
    stored = getattr(model(**{field: payload}), field)
    assert SECRET not in str(stored) and "hunter2-raw" not in str(stored)
    assert stored["count"] == 3 and payload["body"] == f"use {SECRET} now" and payload["items"] == [SECRET]


@pytest.mark.parametrize("value", [None, {}, []])
def test_an_empty_payload_stays_as_it_is(value):
    assert ToolCall(result=value).result is value


def _fenced_texts() -> list[str]:
    knowledge = fence_knowledge_result("knowledge_search", {"text": BODY})
    live = fence_knowledge_result("get_jira_ticket", {"description": BODY})
    return [f"{knowledge['content_is_data']}\n{knowledge['text']}", f"{live['content_is_data']}\n{live['description']}",
            untrusted_section("alert", BODY, source="the alert source")]


@pytest.mark.parametrize("text", _fenced_texts(), ids=["knowledge", "live", "untrusted"])
def test_every_fence_and_notice_is_taken_off_what_a_person_reads(text):
    assert Message(role="assistant", content=text).content == BODY
    assert Message(content=text, role="assistant").content == BODY
    assert Message(role="user", content=text).content == text
    note = Notification(title=text, body=text)
    assert (note.title, note.body) == (BODY, BODY)
