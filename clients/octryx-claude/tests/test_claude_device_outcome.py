"""A Claude Code device turn reports how it really ended, whatever its SessionEnd hook already sent."""

import asyncio

import pytest

from octryx_claude import claude_lifecycle, plain_driver
from octryx_claude.device_outbox import OutboxFullError
from octryx_claude.device_sdk import DriverStartError, DriverUnavailableError
from octryx_claude.platform import PlatformResult
from tests.device_jobs_support import FakeDriver, _manager, _offer, _settle
from tests.test_governed_selection import _device


class EndingDriver(FakeDriver):
    def __init__(self, *, status="success", error=None, hold=None):
        super().__init__(hold=hold)
        self.status, self.error = status, error

    async def run_turn(self, prepared, **kwargs):
        result = await super().run_turn(prepared, **kwargs)
        if self.error is not None:
            raise self.error
        return {**result, "status": self.status}


@pytest.fixture
def endings(launch_env, monkeypatch):
    sent = []

    def record(_state, context, _method, path, *, body, **_options):
        assert path == "/sessions/finalize"
        sent.append((context.session_key, body))
        return PlatformResult("ok", state="finalized", status_code=200)

    monkeypatch.setattr(claude_lifecycle, "call_control_plane", record)
    return sent


def _job(launch_env, tmp_path, driver):
    prepared = _device(launch_env["state"], [], ["only"], "")
    manager, channel, repo = _manager(launch_env["state"], tmp_path, driver=driver,
                                      prepare=lambda *_args, **_kwargs: prepared)
    return prepared, manager, channel, repo


@pytest.mark.asyncio
@pytest.mark.parametrize(("options", "reason"), [
    ({}, "process_exit"),
    ({"status": "error"}, "process_error"),
    ({"error": RuntimeError("crash")}, "process_error"),
    ({"error": DriverStartError("claude_start_failed")}, "process_error"),
])
async def test_the_turn_result_decides_the_outcome(launch_env, tmp_path, endings, options, reason):
    prepared, manager, channel, repo = _job(launch_env, tmp_path, EndingDriver(**options))
    await manager.handle("job_offer", _offer(repo))
    await _settle(manager)
    assert len(channel.of("turn_finished")) == 1
    # Only the reason: the hook's digest, summary and Claude session id stay as they are on the platform.
    assert endings == [(prepared.session_key, {"end_reason": reason})]


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [None, RuntimeError("closed"), OutboxFullError()])
async def test_a_stopped_turn_is_cancelled_however_its_driver_ends(launch_env, tmp_path, endings, error):
    driver = EndingDriver(error=error, hold=asyncio.Event())
    prepared, manager, _channel, repo = _job(launch_env, tmp_path, driver)
    await manager.handle("job_offer", _offer(repo))
    async with asyncio.timeout(10):
        while not driver.calls:
            await asyncio.sleep(0.01)
    assert endings == []  # a running turn keeps its session
    await manager.handle("cancel", {"job_id": "dj_1", "turn_id": "t1"})
    await _settle(manager)
    assert endings == [(prepared.session_key, {"end_reason": "cancelled"})]


@pytest.mark.asyncio
async def test_work_lost_after_a_successful_answer_is_an_error(launch_env, tmp_path, monkeypatch, endings):
    prepared, manager, channel, repo = _job(launch_env, tmp_path, EndingDriver())

    async def broken(*_args):
        raise OSError

    monkeypatch.setattr(manager, "_report_work", broken)
    await manager.handle("job_offer", _offer(repo))
    await _settle(manager)
    assert channel.of("turn_finished")[0]["status"] == "error"
    assert endings == [(prepared.session_key, {"end_reason": "process_error"})]


@pytest.mark.asyncio
async def test_a_turn_rejected_after_registration_is_an_error(launch_env, tmp_path, monkeypatch, endings):
    prepared, manager, channel, repo = _job(launch_env, tmp_path, FakeDriver())

    def missing(*_args):
        raise DriverUnavailableError("claude_agent_sdk_missing")

    monkeypatch.setattr(manager, "_pick_driver", missing)
    await manager.handle("job_offer", _offer(repo))
    await _settle(manager)
    assert channel.of("job_rejected") and endings == [(prepared.session_key, {"end_reason": "process_error"})]


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "reason"), [("success", "process_exit"), ("error", "process_error")])
async def test_a_plain_turn_replays_its_hook_before_the_outcome(launch_env, tmp_path, monkeypatch, endings, status,
                                                                reason):
    driver = plain_driver.PlainCliDriver()
    seen = []

    async def finished(*_args, **_kwargs):
        return {"status": status, "result_text": "", "claude_session_id": "cs-1"}

    def replay(_prepared, _cwd):
        seen.append(list(endings))
        return True

    monkeypatch.setattr(driver, "_run_process", finished)
    monkeypatch.setattr(plain_driver, "replay_session_end", replay)
    prepared, manager, _channel, repo = _job(launch_env, tmp_path, driver)
    await manager.handle("job_offer", _offer(repo))
    await _settle(manager)
    assert seen == [[]] and endings == [(prepared.session_key, {"end_reason": reason})]
