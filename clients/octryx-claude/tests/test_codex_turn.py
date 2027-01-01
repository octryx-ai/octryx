from __future__ import annotations

import asyncio

import pytest

from octryx_claude import codex_driver, codex_errors
from octryx_claude.codex_appserver import UnknownServerRequestError

COMMAND = "item/commandExecution/requestApproval"


def _driver(verdict="allow"):
    driver = codex_driver.CodexDriver("/nowhere/codex")
    asked = []

    async def decide(tool, tool_input, item_id):
        asked.append((tool, tool_input, item_id))
        if isinstance(verdict, Exception):
            raise verdict
        return verdict, ""

    driver._decide = decide
    return driver, asked


@pytest.mark.parametrize(("verdict", "decision"), [
    ("allow", "accept"), ("allow_job_edits", "accept"), ("deny", "decline"), (RuntimeError("no chat"), "decline"),
])
def test_a_command_runs_only_with_an_explicit_approval(verdict, decision):
    driver, asked = _driver(verdict)
    reply = asyncio.run(driver._server_request(COMMAND, {"command": "ls", "cwd": "/work", "itemId": "i1"}))
    assert reply == {"decision": decision}
    assert asked == [("Bash", {"command": "ls", "cwd": "/work", "reason": None}, "i1")]


@pytest.mark.parametrize("state", ["_read_only", "_stopped"])
def test_a_read_only_or_stopped_turn_never_asks(state):
    driver, asked = _driver()
    setattr(driver, state, True)
    assert asyncio.run(driver._server_request(COMMAND, {"command": "ls"})) == {"decision": "decline"}
    assert asked == []


def test_an_unknown_request_is_refused():
    driver, asked = _driver()
    with pytest.raises(UnknownServerRequestError):
        asyncio.run(driver._server_request("item/unknown", {}))
    assert asked == []


def test_a_stopped_driver_without_a_client_raises_its_stop():
    driver, _asked = _driver()
    asyncio.run(driver.interrupt())
    with pytest.raises(codex_driver.CodexStoppedError):
        driver._check_stop()
    with pytest.raises(codex_driver.CodexStoppedError):
        asyncio.run(driver._turn_once("x", emit=None, result={}, usage={}))


def test_the_driver_still_offers_the_error_labels():
    assert codex_driver.error_kind is codex_errors.error_kind
    assert codex_driver.error_kind(None) == codex_errors.ERROR_OTHER
