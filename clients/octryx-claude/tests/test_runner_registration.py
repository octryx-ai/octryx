"""A runner's registration requests: staggered, sent again only after the limiter's own 429, never cut off by a stop."""

from __future__ import annotations

import functools
import json
import signal

import httpx
import pytest

from octryx_claude import device_state, runner, runner_startup
from octryx_claude.runner_startup import READY_PATH, RunnerStartup, StartupCancelled
from octryx_claude.state import CREDENTIAL_SET_DEVICE, LocalState

BASE = "https://platform.test"
READY = (200, {"registration_endpoint": f"{BASE}/oauth/register"})
REGISTERED = (201, {"client_id": "client-1"})
ENROLLED = (201, {"device": {"id": "dev_1"}, "credential": {"refresh_token": "refresh-1"}})
LIMITED_BODY = {"detail": "Rate limit exceeded.", "code": "rate_limit_ip_write", "scope": "ip_write"}
SCOPE = {"X-RateLimit-Scope": "ip_write"}
LIMITED = (429, LIMITED_BODY, {**SCOPE, "Retry-After": "20"})
PROBE, REGISTER, ENROLL = READY_PATH, "/oauth/register", runner.ENROLL_PATH


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch) -> _Clock:
    # The start that ``runner.enroll`` makes runs on this clock, every pause at its longest.
    fake = _Clock()
    monkeypatch.setattr(runner, "RunnerStartup", functools.partial(
        RunnerStartup, clock=fake, sleep=fake.sleep, jitter=lambda _low, high: high))
    return fake


def _client(answers: list, seen: list, bodies: list | None = None) -> httpx.Client:
    # Answers in order, the last one for good; an exception is raised as the transport would, a callable is asked.
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if bodies is not None and request.method == "POST":
            bodies.append(json.loads(request.content))
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        status, body, *headers = answer() if callable(answer) else answer
        return httpx.Response(status, json=body, headers=headers[0] if headers else None)

    return httpx.Client(transport=httpx.MockTransport(handle))


def _enroll(tmp_path, http: httpx.Client) -> str:
    secret = tmp_path / "runner-join"
    secret.write_text("join-secret-value")
    return runner.enroll(LocalState(tmp_path / "state").ensure(), BASE, http=http, secret_file=secret)


def _refusal(tmp_path, answers: list, seen: list) -> str:
    with _client(answers, seen) as http, pytest.raises(runner.RunnerError) as failed:
        _enroll(tmp_path, http)
    assert not device_state.load_device(LocalState(tmp_path / "state"))
    return failed.value.code


def test_probes_and_the_first_registration_are_spread():
    clock, spans = _Clock(), []

    def jitter(low: float, high: float) -> float:
        spans.append((low, high))
        return low

    with _client([(503, {}), (503, {}), READY], []) as http, \
            RunnerStartup(http, BASE, clock=clock, sleep=clock.sleep, jitter=jitter) as startup:
        startup.wait_until_ready()
        startup.stagger()
    assert spans == [(0.5, 1.0), (1.0, 2.0), (0.0, runner_startup.STAGGER_SECONDS)]
    assert clock.slept == [0.5, 1.0, 0.0]


def test_a_request_the_limiter_refused_is_sent_again_unchanged(tmp_path, clock):
    seen, bodies = [], []
    with _client([READY, LIMITED, REGISTERED, LIMITED, ENROLLED], seen, bodies) as http:
        assert _enroll(tmp_path, http) == "dev_1"
    # One client is registered, although the enrollment was limited too.
    assert seen == [PROBE, REGISTER, REGISTER, ENROLL, ENROLL]
    assert bodies[0] == bodies[1] and bodies[2] == bodies[3]
    pause = 20.0 + runner_startup.RETRY_SPREAD_SECONDS
    assert clock.slept == [runner_startup.STAGGER_SECONDS, pause, pause]


@pytest.mark.parametrize("retry_after", ["20", "0", "later", "99999"])
def test_waiting_out_the_limiter_is_bounded(tmp_path, clock, retry_after):
    seen: list = []
    limited = (429, LIMITED_BODY, {**SCOPE, "Retry-After": retry_after})
    assert _refusal(tmp_path, [READY, limited], seen) == "platform_rate_limited"
    assert set(seen) == {PROBE, REGISTER}
    assert clock.now < runner_startup.STAGGER_SECONDS + runner_startup.ADMISSION_WINDOW_SECONDS


@pytest.mark.parametrize("registered", [False, True])
@pytest.mark.parametrize("answer", [
    (429, {}),
    (429, LIMITED_BODY),  # no scope header
    (429, {"error": "slow_down"}, SCOPE),  # the route's own answer, behind the limiter
    (429, LIMITED_BODY, {"X-RateLimit-Scope": "auth"}),
    (429, ["other"], {**SCOPE, "Retry-After": "1"}),
])
def test_a_429_that_is_not_the_limiters_is_named_and_final(tmp_path, clock, answer, registered):
    seen: list = []
    before = [READY, REGISTERED] if registered else [READY]
    assert _refusal(tmp_path, [*before, answer], seen) == "platform_rate_limited"
    assert seen == ([PROBE, REGISTER, ENROLL] if registered else [PROBE, REGISTER])


@pytest.mark.parametrize(("answer", "code"), [
    ((403, {"reason": "runner_enroll_refused"}), "runner_enroll_refused"),
    ((503, {}), "enroll_refused_503"),
    (httpx.ReadTimeout("slow"), "platform_unreachable"),
])
def test_a_failed_enrollment_is_never_sent_again(tmp_path, clock, answer, code):
    seen: list = []
    assert _refusal(tmp_path, [READY, REGISTERED, answer], seen) == code
    assert seen == [PROBE, REGISTER, ENROLL]


def _stopping(answer: tuple):
    def respond() -> tuple:
        signal.raise_signal(signal.SIGTERM)
        return answer

    return respond


def test_a_stop_during_the_enrollment_keeps_the_credential(tmp_path, clock):
    before = signal.getsignal(signal.SIGTERM)
    with _client([READY, REGISTERED, _stopping(ENROLLED)], []) as http, pytest.raises(StartupCancelled):
        _enroll(tmp_path, http)
    state = LocalState(tmp_path / "state")
    assert device_state.load_device(state)["device_id"] == "dev_1"
    assert state.with_credential_set(CREDENTIAL_SET_DEVICE).credentials()["refresh_token"] == "refresh-1"
    assert signal.getsignal(signal.SIGTERM) == before


@pytest.mark.parametrize("answer", [REGISTERED, LIMITED])
def test_a_stop_during_the_registration_sends_nothing_more(tmp_path, clock, answer):
    seen: list = []
    with _client([READY, _stopping(answer), ENROLLED], seen) as http, pytest.raises(StartupCancelled):
        _enroll(tmp_path, http)
    assert seen == [PROBE, REGISTER]
    assert clock.slept == [runner_startup.STAGGER_SECONDS]
