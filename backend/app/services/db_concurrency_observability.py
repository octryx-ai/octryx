"""In-memory database concurrency counters for runtime observability."""

from __future__ import annotations

from collections import Counter

_DB_CONCURRENCY_COUNTER: Counter[tuple[str, str]] = Counter()


def record_db_concurrency_event(component: str, event: str) -> None:
    normalized_component = str(component or "unknown").strip().lower().replace(" ", "_") or "unknown"
    normalized_event = str(event or "unknown").strip().lower().replace(" ", "_") or "unknown"
    _DB_CONCURRENCY_COUNTER[(normalized_component, normalized_event)] += 1


def reset_db_concurrency_events() -> None:
    _DB_CONCURRENCY_COUNTER.clear()


def render_db_concurrency_metrics() -> list[str]:
    return [
        "# HELP octryx_db_concurrency_events_total Database concurrency events by component and event",
        "# TYPE octryx_db_concurrency_events_total counter",
        *(f'octryx_db_concurrency_events_total{{component="{component}",event="{event}"}} {count}'
          for (component, event), count in sorted(_DB_CONCURRENCY_COUNTER.items())),
    ]
