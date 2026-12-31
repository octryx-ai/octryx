"""A server runner's start: a bounded, read-only wait for the platform, then its staggered registration requests."""
# Registration creates a record on every call, so a request is sent again only when the platform's rate limiter
# says it was refused before it reached the route; a timeout or any other answer is final.

from __future__ import annotations

import contextlib
import logging
import random
import signal
import ssl
import time
from collections.abc import Callable, Iterator
from types import TracebackType
from typing import Any

import httpx

logger = logging.getLogger(__name__)

# Served by the same router as the registration and answered only once the API has finished starting.
READY_PATH = "/.well-known/oauth-authorization-server"
READY_WINDOW_SECONDS = 120.0
PROBE_TIMEOUT_SECONDS = 5.0
INITIAL_DELAY_SECONDS = 1.0
MAX_DELAY_SECONDS = 5.0
# Runners share one address behind a gateway: they spread their first request, and every repeat, over these spans.
STAGGER_SECONDS = 15.0
RETRY_SPREAD_SECONDS = 10.0
RETRY_DELAY_SECONDS = 5.0  # when the limiter names no delay
ADMISSION_WINDOW_SECONDS = 300.0  # for all registration requests together
# A gateway whose API is away (502-504) or a server that says "later" (429); any other refusal is final.
TRANSIENT_STATUSES = frozenset({429, 502, 503, 504})
TRANSIENT_ERRORS = (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError)
STOP_SIGNALS = (signal.SIGTERM, signal.SIGINT)


class StartupError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class StartupCancelled(BaseException):  # noqa: N818 - like KeyboardInterrupt: no ``except Exception`` may swallow it
    # The runner was told to stop while it started.
    pass


class _ProbeExpired(BaseException):  # noqa: N818 - raised by the timer inside httpx, which must not swallow it
    # The whole probe took longer than its limit.
    pass


class RunnerStartup:
    # Used as a context manager, it owns the stop signals. The runner runs under ``tini``, which forwards SIGTERM;
    # the default action would kill it between the platform's commit and the saved credential. So a stop ends a wait
    # at once, but lets a request finish and its result be saved, and then ends the start.

    def __init__(
        self,
        http: httpx.Client,
        base_url: str,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[float, float], float] = random.uniform,
    ) -> None:
        self._http = http
        self._base_url = base_url
        self._clock = clock
        self._sleep = sleep
        self._jitter = jitter
        self._stopped = False
        self._waiting = False
        self._admission_deadline: float | None = None
        self._previous: dict[signal.Signals, Any] = {}

    def __enter__(self) -> RunnerStartup:
        self._previous = {signum: signal.getsignal(signum) for signum in (*STOP_SIGNALS, signal.SIGALRM)}
        for signum in STOP_SIGNALS:
            signal.signal(signum, self._stop)
        signal.signal(signal.SIGALRM, _expire)
        return self

    def __exit__(
        self, kind: type[BaseException] | None, _error: BaseException | None, _trace: TracebackType | None
    ) -> None:
        self._waiting = False
        for signum, handler in self._previous.items():
            signal.signal(signum, handler)
        if self._stopped and kind is None:
            raise StartupCancelled

    def wait_until_ready(self) -> None:
        deadline = self._clock() + READY_WINDOW_SECONDS
        delay = INITIAL_DELAY_SECONDS
        reason = ""
        while (remaining := deadline - self._clock()) > 0:
            with self._interruptible():
                reason = _probe(self._http, f"{self._base_url}{READY_PATH}", min(PROBE_TIMEOUT_SECONDS, remaining))
            if not reason:
                return
            pause = self._jitter(delay / 2, delay)
            if self._clock() + pause >= deadline:
                break
            logger.info("waiting for the platform: %s; next check in %.1f s", reason, pause)
            self._pause(pause)
            delay = min(delay * 2, MAX_DELAY_SECONDS)
        logger.error("the platform did not become ready: %s", reason)
        raise StartupError("platform_not_ready")

    def stagger(self) -> None:
        self._pause(self._jitter(0.0, STAGGER_SECONDS))

    def post(self, url: str, *, json: dict[str, Any], timeout: float) -> httpx.Response:
        # ``httpx.Client.post`` that waits out the platform's own rate limit; every other 429 is final.
        if self._admission_deadline is None:
            self._admission_deadline = self._clock() + ADMISSION_WINDOW_SECONDS
        while True:
            if self._stopped:
                raise StartupCancelled
            response = self._http.post(url, json=json, timeout=timeout)
            if response.status_code != 429:
                return response
            path = response.request.url.path
            if not _refused_by_limiter(response):
                logger.error("%s was refused with an unidentified 429; not sent again", path)
                raise StartupError("platform_rate_limited")
            pause = _retry_after(response) + self._jitter(0.0, RETRY_SPREAD_SECONDS)
            if self._clock() + pause >= self._admission_deadline:
                logger.error("%s stayed rate limited", path)
                raise StartupError("platform_rate_limited")
            logger.info("%s is rate limited; next attempt in %.1f s", path, pause)
            self._pause(pause)

    def _pause(self, seconds: float) -> None:
        with self._interruptible():
            self._sleep(seconds)

    @contextlib.contextmanager
    def _interruptible(self) -> Iterator[None]:
        self._waiting = True  # before the check, so no stop falls between the two
        try:
            if self._stopped:
                raise StartupCancelled
            yield
        finally:
            self._waiting = False

    def _stop(self, _signum: int, _frame: object) -> None:
        self._stopped = True
        if self._waiting:
            raise StartupCancelled


def _refused_by_limiter(response: httpx.Response) -> bool:
    # The platform's limiter answers instead of the route and names its scope in the header and in the body. Admitted
    # answers carry the header too, and a gateway's or the route's own 429 lacks the code, so both must agree.
    scope = response.headers.get("X-RateLimit-Scope")
    try:
        body = response.json()
    except ValueError:
        return False
    return bool(scope) and isinstance(body, dict) and body.get("code") == f"rate_limit_{scope}"


def _retry_after(response: httpx.Response) -> float:
    raw = response.headers.get("Retry-After", "")
    return max(1.0, float(raw)) if raw.isdecimal() else RETRY_DELAY_SECONDS


def _expire(_signum: int, _frame: object) -> None:
    raise _ProbeExpired


def _probe(http: httpx.Client, url: str, timeout: float) -> str:
    # httpx limits each phase and each read, so a server that trickles bytes never times out there. The timer
    # limits the whole request.
    try:
        signal.setitimer(signal.ITIMER_REAL, timeout)
        try:
            return _unavailable(http, url, timeout)
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    except _ProbeExpired:
        return "probe_timeout"


def _unavailable(http: httpx.Client, url: str, timeout: float) -> str:
    # Empty when ready, a reason when it may pass; a permanent failure raises.
    try:
        response = http.get(url, timeout=timeout, follow_redirects=False)
    except TRANSIENT_ERRORS as exc:
        if _certificate_refused(exc):
            raise StartupError("platform_certificate_refused") from exc
        return type(exc).__name__
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        raise StartupError("platform_probe_failed") from exc
    if response.status_code in TRANSIENT_STATUSES:
        return f"status_{response.status_code}"
    if response.status_code != 200:
        raise StartupError(f"platform_probe_refused_{response.status_code}")
    try:
        metadata = response.json()
    except ValueError as exc:
        raise StartupError("platform_probe_invalid") from exc
    if not isinstance(metadata, dict) or not metadata.get("registration_endpoint"):
        raise StartupError("platform_probe_invalid")
    return ""


def _certificate_refused(error: BaseException | None) -> bool:
    # httpx reports an untrusted certificate as a plain ConnectError; waiting never repairs it.
    while error is not None:
        if isinstance(error, ssl.SSLCertVerificationError):
            return True
        error = error.__cause__ or error.__context__
    return False


__all__ = ["READY_PATH", "RunnerStartup", "StartupCancelled", "StartupError"]
