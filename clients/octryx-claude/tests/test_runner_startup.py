from __future__ import annotations

import signal
import ssl
import time

import httpx
import pytest

from octryx_claude import device_state, runner, runner_startup
from octryx_claude.runner_startup import READY_PATH, RunnerStartup, StartupCancelled, StartupError
from octryx_claude.state import LocalState

BASE = "https://platform.test"
READY = {"registration_endpoint": f"{BASE}/oauth/register"}


@pytest.fixture(autouse=True)
def _no_stagger(monkeypatch):
    monkeypatch.setattr(runner_startup, "STAGGER_SECONDS", 0.0)


def wait_until_ready(http: httpx.Client, base_url: str, **options) -> None:
    # Every pause at its longest, so the delays are exact.
    with RunnerStartup(http, base_url, jitter=lambda _low, high: high, **options) as startup:
        startup.wait_until_ready()


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def _client(answers: list, seen: list) -> httpx.Client:
    # Answers in order, the last one for good; an exception is raised as the transport would.
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path))
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        return httpx.Response(status, json=body)

    return httpx.Client(transport=httpx.MockTransport(handle))


def _secret(tmp_path):
    path = tmp_path / "runner-join"
    path.write_text("join-secret-value")
    return path


@pytest.mark.parametrize("away", [
    (429, {}), (502, {}), (503, {}), (504, {}),
    httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), httpx.RemoteProtocolError("closed"),
])
def test_a_transient_failure_is_waited_out_with_reads_only(away):
    clock, seen = _Clock(), []
    with _client([away, away, (200, READY)], seen) as http:
        wait_until_ready(http, BASE, clock=clock, sleep=clock.sleep)
    assert seen == [("GET", READY_PATH)] * 3
    assert clock.slept == [1.0, 2.0]


def test_the_wait_is_bounded():
    clock, seen = _Clock(), []
    with _client([(503, {})], seen) as http, pytest.raises(StartupError) as failed:
        wait_until_ready(http, BASE, clock=clock, sleep=clock.sleep)
    assert failed.value.code == "platform_not_ready"
    assert clock.now < runner_startup.READY_WINDOW_SECONDS
    assert max(clock.slept) == runner_startup.MAX_DELAY_SECONDS and len(seen) == len(clock.slept) + 1


def _trickle():
    # Each step is far below any single read timeout; the end only keeps a failing test from hanging.
    for _ in range(300):
        time.sleep(0.01)
        yield b" "


def _slow_answer(phase: str) -> httpx.Response:
    if phase == "headers":
        list(_trickle())
        return httpx.Response(200, json=READY)
    return httpx.Response(200, content=_trickle())


@pytest.mark.parametrize("phase", ["headers", "body"])
def test_a_trickling_answer_cannot_hold_the_probe_past_the_window(monkeypatch, phase):
    monkeypatch.setattr(runner_startup, "READY_WINDOW_SECONDS", 0.4)
    monkeypatch.setattr(runner_startup, "PROBE_TIMEOUT_SECONDS", 5.0)
    before = signal.getsignal(signal.SIGALRM)
    began = time.monotonic()
    with httpx.Client(transport=httpx.MockTransport(lambda _request: _slow_answer(phase))) as http, \
            pytest.raises(StartupError) as failed:
        wait_until_ready(http, BASE)
    assert failed.value.code == "platform_not_ready"
    assert time.monotonic() - began < 2
    assert signal.getsignal(signal.SIGALRM) == before and signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)


def test_a_trickling_answer_is_followed_by_another_probe(monkeypatch):
    monkeypatch.setattr(runner_startup, "PROBE_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(runner_startup, "INITIAL_DELAY_SECONDS", 0.0)
    answers = [lambda: _slow_answer("body"), lambda: httpx.Response(200, json=READY)]
    with httpx.Client(transport=httpx.MockTransport(lambda _request: answers.pop(0)())) as http:
        wait_until_ready(http, BASE)
    assert answers == []


def test_no_probe_is_sent_once_a_sleep_has_overrun_the_window():
    clock, seen = _Clock(), []
    with _client([(503, {})], seen) as http, pytest.raises(StartupError) as failed:
        wait_until_ready(http, BASE, clock=clock,
                         sleep=lambda _seconds: clock.sleep(runner_startup.READY_WINDOW_SECONDS))
    assert failed.value.code == "platform_not_ready" and len(seen) == 1


def _untrusted() -> httpx.ConnectError:
    error = httpx.ConnectError("certificate verify failed")
    error.__cause__ = ssl.SSLCertVerificationError("self-signed certificate")
    return error


@pytest.mark.parametrize(("answer", "code"), [
    ((302, {}), "platform_probe_refused_302"),
    ((401, {}), "platform_probe_refused_401"),
    ((404, {}), "platform_probe_refused_404"),
    ((500, {}), "platform_probe_refused_500"),
    ((200, {}), "platform_probe_invalid"),
    ((200, ["other"]), "platform_probe_invalid"),
    (httpx.UnsupportedProtocol("ftp"), "platform_probe_failed"),
    (_untrusted(), "platform_certificate_refused"),
])
def test_a_permanent_failure_ends_the_wait_at_once(answer, code):
    clock, seen = _Clock(), []
    with _client([answer], seen) as http, pytest.raises(StartupError) as failed:
        wait_until_ready(http, BASE, clock=clock, sleep=clock.sleep)
    assert failed.value.code == code
    assert len(seen) == 1 and clock.slept == []


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGINT])
def test_a_stop_signal_ends_the_wait_and_the_handlers_are_put_back(signum):
    before = [signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)]
    seen: list = []
    with _client([(503, {})], seen) as http, pytest.raises(StartupCancelled):
        wait_until_ready(http, BASE, sleep=lambda _seconds: signal.raise_signal(signum))
    assert len(seen) == 1
    assert [signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)] == before


def test_enrollment_waits_for_the_api_and_then_registers_once(tmp_path, monkeypatch):
    monkeypatch.setattr(runner_startup, "INITIAL_DELAY_SECONDS", 0.0)
    enrolled = {"device": {"id": "dev_1"}, "credential": {"refresh_token": "refresh-1"}}
    seen: list = []
    answers = [(502, {}), (502, {}), (200, READY), (201, {"client_id": "client-1"}), (201, enrolled)]
    state = LocalState(tmp_path / "state").ensure()
    with _client(answers, seen) as http:
        assert runner.enroll(state, BASE, http=http, secret_file=_secret(tmp_path)) == "dev_1"
    assert seen == [("GET", READY_PATH)] * 3 + [("POST", "/oauth/register"), ("POST", runner.ENROLL_PATH)]


@pytest.mark.parametrize(("answer", "code"), [
    ((400, {}), "client_registration_failed"),
    ((502, {}), "client_registration_failed"),
    (httpx.ReadTimeout("slow"), "platform_unreachable"),
])
def test_a_failed_registration_is_never_sent_again(tmp_path, answer, code):
    seen: list = []
    state = LocalState(tmp_path / "state").ensure()
    with _client([(200, READY), answer], seen) as http, pytest.raises(runner.RunnerError) as failed:
        runner.enroll(state, BASE, http=http, secret_file=_secret(tmp_path))
    assert failed.value.code == code
    assert seen == [("GET", READY_PATH), ("POST", "/oauth/register")]
    assert not device_state.load_device(state)


def test_a_missing_join_secret_is_refused_before_any_request(tmp_path):
    seen: list = []
    state = LocalState(tmp_path / "state").ensure()
    with _client([(503, {})], seen) as http, pytest.raises(runner.RunnerError) as failed:
        runner.enroll(state, BASE, http=http, secret_file=tmp_path / "missing")
    assert failed.value.code == "runner_join_secret_missing" and seen == []


@pytest.mark.parametrize(("ending", "exit_code"), [
    (StartupCancelled(), 0), (runner.RunnerError("platform_not_ready"), 2),
])
def test_a_runner_that_did_not_register_never_serves(tmp_path, monkeypatch, ending, exit_code):
    def enroll(*_args, **_kwargs):
        raise ending

    monkeypatch.setenv("OCTRYX_CLAUDE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("OCTRYX_BASE_URL", BASE)
    monkeypatch.setattr(runner, "enroll", enroll)
    monkeypatch.setattr(runner.asyncio, "run", lambda *_args: pytest.fail("served without a registration"))
    assert runner.main() == exit_code
