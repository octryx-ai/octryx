"""Collect delivery facts from inside the cluster, with the pod's own service account.

The collector's three kubectl reads are translated to fixed GET requests against the
in-cluster API server. Any other command is refused. Errors name the resource and the
HTTP status only, never the token, response content or underlying exception.
"""

from __future__ import annotations

import http.client
import re
import ssl
import subprocess
import time
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote

from .delivery_collect import _TAG, MAX_OUTPUT_BYTES, InputError, collect

API_HOST = "kubernetes.default.svc"
API_PORT = 443
CA_PATH = "/var/run/secrets/kubernetes.io/serviceaccount/ca.crt"
TOKEN_PATH = "/var/run/secrets/kubernetes.io/serviceaccount/token"  # noqa: S105 - a path, not a secret
SOCKET_TIMEOUT_SECONDS = 30

_MAX_TOKEN_BYTES = 16 * 1024
_CHUNK_BYTES = 64 * 1024
_TOKEN = re.compile(rb"[A-Za-z0-9._~+/=-]+")


def _token() -> str:
    raw = b""
    try:
        with open(TOKEN_PATH, "rb") as handle:
            raw = handle.read(_MAX_TOKEN_BYTES + 1)
    except OSError:
        pass
    value = raw.strip()
    # Validated here because http.client quotes a malformed header value in its error.
    if len(raw) > _MAX_TOKEN_BYTES or not _TOKEN.fullmatch(value):
        raise InputError("the service account token is missing or malformed")
    return value.decode("ascii")


def _tls_context() -> ssl.SSLContext:
    # Not create_default_context(): that honours SSLKEYLOGFILE, which would log session keys.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # Verifies the certificate and host name.
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    loaded = False
    try:
        context.load_verify_locations(cafile=CA_PATH)
        loaded = True
    except OSError:  # Includes ssl.SSLError.
        pass
    if not loaded:
        raise InputError("the service account CA is missing or malformed")
    return context


def _read_body(response: http.client.HTTPResponse, deadline: float) -> bytes | None:
    """Return the whole body, or None when it exceeds the size or time limit."""
    body = bytearray()
    while True:
        if time.monotonic() > deadline:
            return None
        chunk = response.read1(min(_CHUNK_BYTES, MAX_OUTPUT_BYTES + 1 - len(body)))
        if not chunk:
            return bytes(body)
        body += chunk
        if len(body) > MAX_OUTPUT_BYTES:
            return None


def _get(path: str, resource: str, timeout: float) -> bytes:
    """Send one GET. http.client uses no proxy settings and follows no redirects."""
    token, context = _token(), _tls_context()
    deadline = time.monotonic() + timeout
    status = body = None
    connection = http.client.HTTPSConnection(
        API_HOST, API_PORT, timeout=min(timeout, SOCKET_TIMEOUT_SECONDS), context=context
    )
    # Errors are raised outside the handler, so they do not carry the original exception.
    try:
        connection.request("GET", path, headers={"Accept": "application/json", "Authorization": f"Bearer {token}"})
        response = connection.getresponse()
        status = response.status
        if status == 200:
            body = _read_body(response, deadline)
    except (OSError, http.client.HTTPException):
        body = None
    finally:
        connection.close()
    if status is not None and status != 200:
        raise InputError(f"cluster read of {resource} returned HTTP {status}")
    if body is None:
        raise InputError(f"cluster read of {resource} failed, timed out or was too large")
    return body


class _ClusterReads:
    """A run adapter for one collection: Application, then Jobs, then the chosen Job's Pods.

    collect() validates the config before its first read, so its values are safe to use here.
    """

    def __init__(self, config: dict[str, str]) -> None:
        self._config = config
        self._step = 0

    def _command(self, namespace: str, *target: str) -> list[str]:
        return [
            "kubectl",
            f"--context={self._config['context']}",
            f"--namespace={namespace}",
            "--request-timeout=30s",
            "get",
            *target,
            "--output=json",
        ]

    def _path(self, command: Any) -> tuple[str, str]:
        """Return the API path and resource name for the next expected command."""
        config, step = self._config, self._step
        self._step += 1
        workload = config["namespace"]
        if step == 0:
            namespace, name = config["argo_namespace"], config["application"]
            if command == self._command(namespace, "applications.argoproj.io", name):
                path = f"/apis/argoproj.io/v1alpha1/namespaces/{quote(namespace, safe='')}/applications/"
                return path + quote(name, safe=""), "applications.argoproj.io"
        elif step == 1:
            if command == self._command(workload, "jobs.batch"):
                return f"/apis/batch/v1/namespaces/{quote(workload, safe='')}/jobs", "jobs.batch"
        elif step == 2 and isinstance(command, list) and len(command) == 9 and isinstance(command[7], str):
            selector = command[7]
            prefix = "job-name=" + config["job_prefix"]
            if (
                selector.startswith(prefix)
                and _TAG.fullmatch(selector[len(prefix) :])
                and command == self._command(workload, "pods", "-l", selector)
            ):
                path = f"/api/v1/namespaces/{quote(workload, safe='')}/pods"
                return f"{path}?labelSelector={quote(selector, safe='')}", "pods"
        raise InputError("unsupported cluster read")

    def __call__(
        self, command: Any, *, shell: bool, check: bool, stdin: Any, capture_output: bool, timeout: float
    ) -> SimpleNamespace:
        if shell or check or stdin != subprocess.DEVNULL or not capture_output:
            raise InputError("unsupported cluster read")
        path, resource = self._path(command)
        return SimpleNamespace(returncode=0, stdout=_get(path, resource, timeout))


def collect_cluster(config: dict[str, str]) -> dict[str, str | None]:
    """Return collect(config, include_pods=True), read through the in-cluster API.

    The config has exactly the collector's keys. "context" is still required and validated,
    but the API server is always the pod's own cluster.
    """
    try:
        return collect(config, run=_ClusterReads(config), include_pods=True)
    except (AttributeError, KeyError, TypeError):
        pass  # An unexpected Job or Pod shape; the exception could quote cluster content.
    raise InputError("the cluster response is malformed")


__all__ = ["InputError", "collect_cluster"]
