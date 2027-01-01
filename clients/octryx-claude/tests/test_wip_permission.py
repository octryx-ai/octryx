"""The device's fallback push of a run's work asks the platform right before it pushes, and any doubt means no push."""

from __future__ import annotations

import asyncio

import httpx
import pytest

from octryx_claude import device_channel_auth, device_state, run_wip, wip_permission
from octryx_claude.tokens import TokenUnavailableError
from tests.device_jobs_support import Prepare, _manager, _offer, _settle
from tests.handoff_support import git, repos  # noqa: F401 - the shared temporary repositories

from .gitrepo import requires_git

RUN = "run-1"
GRANTED = {"allowed": True, "workflow_run_id": RUN, "turn_id": "t1"}


class Platform:
    def __init__(self, answer) -> None:
        self.answer = answer
        self.requests: list[httpx.Request] = []

    def __call__(self) -> httpx.Client:
        return httpx.Client(transport=httpx.MockTransport(self._reply))

    def _reply(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answer(request) if callable(self.answer) else httpx.Response(200, json=self.answer)


@pytest.fixture
def device(state, monkeypatch):
    device_state.save_device(state, {"device_id": "dev_x", "base_url": "https://octryx.example.test/"})
    monkeypatch.setattr(device_channel_auth, "channel_token", lambda *_args, **_kwargs: "device-access")
    return state


def _allowed(state, platform) -> bool:
    return wip_permission.live_check(state, {"job_id": "dj_1", "workflow_run": RUN}, "t1", platform)()


def test_the_check_uses_the_device_credential_and_is_asked_anew_each_time(device):
    platform = Platform(GRANTED)
    assert _allowed(device, platform) is True
    platform.answer = {**GRANTED, "allowed": False}
    assert _allowed(device, platform) is False
    request = platform.requests[0]
    assert request.method == "GET"
    assert str(request.url) == "https://octryx.example.test/api/v1/devices/jobs/dj_1/wip-permission"
    assert request.headers["authorization"] == "Bearer device-access"


@pytest.mark.parametrize("answer", [
    {}, [], None, {"allowed": True}, {**GRANTED, "allowed": "true"}, {**GRANTED, "allowed": 1},
    {**GRANTED, "workflow_run_id": "run-2"}, {**GRANTED, "turn_id": "t2"},
])
def test_only_an_exact_grant_for_this_run_and_turn_counts(device, answer):
    assert _allowed(device, Platform(answer)) is False


@pytest.mark.parametrize("status", [201, 302, 401, 403, 404, 409, 500, 503])
def test_any_other_status_is_a_refusal_even_with_a_granting_body(device, status):
    platform = Platform(lambda _request: httpx.Response(status, json=GRANTED, headers={"location": "/elsewhere"}))
    assert _allowed(device, platform) is False
    assert len(platform.requests) == 1  # a redirect never carries the credential on


def test_an_unreachable_platform_or_a_broken_answer_is_a_refusal(device):
    def unreachable(request):
        raise httpx.ConnectError("down", request=request)

    assert _allowed(device, Platform(unreachable)) is False
    assert _allowed(device, Platform(lambda _request: httpx.Response(200, text="not json"))) is False


def test_without_a_device_credential_nothing_is_asked_and_nothing_allowed(device, monkeypatch):
    def refused(*_args, **_kwargs):
        raise TokenUnavailableError("device_credential_revoked")

    monkeypatch.setattr(device_channel_auth, "channel_token", refused)
    platform = Platform(GRANTED)
    assert _allowed(device, platform) is False and platform.requests == []


@requires_git
def test_a_refused_push_keeps_the_work_locally_and_leaves_the_remote_alone(repos):  # noqa: F811
    user, remote = repos["user"], repos["remote"]
    before = git(user, "status", "--porcelain")
    refused = run_wip.push_run_wip(str(user), RUN, "", lambda: False)
    assert (refused["state"], refused["reason"]) == ("failed", "push_not_permitted")
    assert git(remote, "for-each-ref", "refs/heads/octryx-wip") == ""
    assert git(user, "show", f"octryx-wip/{RUN}:src/app.py") == "print('v2 work in progress')"
    assert git(user, "status", "--porcelain") == before
    assert run_wip.push_run_wip(str(user), RUN, "", lambda: True)["state"] == "pushed"  # allowed again later


@requires_git
def test_a_push_without_a_check_is_refused(repos):  # noqa: F811
    assert run_wip.push_run_wip(str(repos["user"]), RUN)["reason"] == "push_not_permitted"
    assert git(repos["remote"], "for-each-ref", "refs/heads/octryx-wip") == ""


@requires_git
def test_the_check_is_the_last_step_before_the_push(repos, monkeypatch):  # noqa: F811
    steps = []
    real_git, real_push = run_wip.git, run_wip.push_branch
    monkeypatch.setattr(run_wip, "git", lambda *a, **k: steps.append(a[1]) or real_git(*a, **k))
    monkeypatch.setattr(run_wip, "push_branch", lambda *a: steps.append("push") or real_push(*a))
    run_wip.push_run_wip(str(repos["user"]), RUN, "", lambda: steps.append("check") or True)
    assert steps[-3:] == ["update-ref", "check", "push"]


@requires_git
@pytest.mark.parametrize("allowed", [True, False])
def test_a_device_turn_pushes_only_with_the_live_grant(device, tmp_path, repos, allowed):  # noqa: F811
    def prepare(*args, **kwargs):
        session = Prepare()(*args, **kwargs)
        session.extra["workflow_capability"] = "change"
        return session

    async def turn():
        manager, channel, _repo = _manager(device, tmp_path, prepare=prepare, folders=[str(repos["user"])])
        manager.http_factory = platform
        await manager.handle("job_offer", _offer(repos["user"], workflow_run_id=RUN))
        await _settle(manager)
        return channel

    platform = Platform({**GRANTED, "allowed": allowed})
    channel = asyncio.run(turn())
    asked = [request for request in platform.requests if request.url.path.endswith("/wip-permission")]
    assert [request.url.path for request in asked] == ["/api/v1/devices/jobs/dj_1/wip-permission"]
    # The platform tries its own push on either event, so a refusal here still lets it recover the work.
    [event] = [body for body in channel.of("job_event") if str(body.get("kind")).startswith("wip_")]
    assert event["kind"] == ("wip_pushed" if allowed else "wip_failed")
    assert bool(git(repos["remote"], "for-each-ref", "refs/heads/octryx-wip")) is allowed
    assert channel.of("turn_finished")[0]["status"] == "success"
