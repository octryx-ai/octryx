"""Exchange only normalized samples through a dedicated, resource-name-scoped ConfigMap."""

from __future__ import annotations

import http.client
import json
import re
import sys
from pathlib import Path

from .delivery_cluster import API_HOST, API_PORT, _get, _tls_context, _token, collect_cluster
from .delivery_watch import MAX_FILE, MAX_HISTORY

__all__ = ["publish", "read_channel"]

_NAMESPACE = Path("/var/run/secrets/kubernetes.io/serviceaccount/namespace")


def _path(key: str) -> str:
    namespace = _NAMESPACE.read_text().strip()
    if not re.fullmatch("[a-z0-9-]{1,63}", namespace) or not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid watch identity")
    return f"/api/v1/namespaces/{namespace}/configmaps/delivery-{key[:40]}"


def read_channel(key: str) -> tuple[list[dict], str]:
    document = json.loads(_get(_path(key), "delivery observations", 4))
    if document["metadata"]["annotations"]["octryx.io/target"] != key:
        raise ValueError("Wrong observation target")
    raw = document.get("data", {}).get("history.json", "[]")
    if not isinstance(raw, str) or len(raw) > MAX_FILE:
        raise ValueError("Invalid history size")
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) > MAX_HISTORY or not all(isinstance(r, dict) for r in rows):
        raise ValueError("Malformed observations")
    return rows, document["metadata"]["resourceVersion"]


def publish(config: dict, key: str) -> None:
    sample = collect_cluster(config)
    rows, version = read_channel(key)
    if rows and sample["observed_at"] <= rows[-1]["observed_at"]:
        raise ValueError("Non-monotonic sample")
    history = json.dumps([*rows[-(MAX_HISTORY - 1):], sample])
    if len(history) > MAX_FILE:
        raise ValueError("History too large")
    body = json.dumps({"metadata": {"resourceVersion": version}, "data": {"history.json": history}})
    client = http.client.HTTPSConnection(API_HOST, API_PORT, context=_tls_context(), timeout=10)
    try:
        client.request("PATCH", _path(key), body=body, headers={
            "Authorization": "Bearer " + _token(), "Content-Type": "application/merge-patch+json",
        })
        if client.getresponse().status != 200:
            raise ValueError("Snapshot update rejected")
    finally:
        client.close()


if __name__ == "__main__":
    try:
        publish(json.loads(Path(sys.argv[1]).read_text()), sys.argv[2])
    except Exception:
        sys.exit("Observation failed. Previous evidence retained.")
    print("Observation recorded.")
