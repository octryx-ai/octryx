"""The request and database concurrency counters render their own Prometheus lines."""

from __future__ import annotations

from collections import Counter

from app.services import db_concurrency_observability
from app.services.observability import request_metrics


def test_each_counter_renders_its_sorted_series(monkeypatch):
    monkeypatch.setattr(request_metrics, "_HTTP_REQUEST_COUNTER", Counter({("/b", "GET", "200"): 2, ("/a", "PUT", "500"): 1}))
    monkeypatch.setattr(db_concurrency_observability, "_DB_CONCURRENCY_COUNTER", Counter({("audit", "retry"): 3}))
    assert request_metrics.render_request_metrics() == [
        "# HELP octryx_api_requests_total Total API requests by endpoint, method and status code",
        "# TYPE octryx_api_requests_total counter",
        'octryx_api_requests_total{endpoint="/a",method="PUT",status_code="500"} 1',
        'octryx_api_requests_total{endpoint="/b",method="GET",status_code="200"} 2',
    ]
    assert db_concurrency_observability.render_db_concurrency_metrics() == [
        "# HELP octryx_db_concurrency_events_total Database concurrency events by component and event",
        "# TYPE octryx_db_concurrency_events_total counter",
        'octryx_db_concurrency_events_total{component="audit",event="retry"} 3',
    ]
