"""The series of what agents do (``octryx_*``): model calls, tool calls, turns, sessions, runs and approvals."""

from __future__ import annotations

from .metric_types import Counter, Histogram, Metric

ATTRIBUTED_SERIES = 2000
LLM_SECONDS = (0.25, 0.5, 1, 2.5, 5, 10, 20, 30, 60, 120, 300)
TOOL_SECONDS = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 300)
RUN_SECONDS = (10, 30, 60, 300, 900, 1800, 3600, 7200, 21600, 86400)
APPROVAL_SECONDS = (10, 60, 300, 900, 3600, 14400, 86400, 259200)

LLM_REQUESTS = Counter("octryx_llm_requests_total", "LLM requests by provider, model, route (gateway, review,"
                       " engine_chain, governed) and outcome (ok, error, timeout, cancelled)",
                       ("provider", "model", "route", "outcome"))
LLM_SECONDS_METRIC = Histogram("octryx_llm_request_duration_seconds", "LLM request duration in seconds",
                               ("provider", "model", "route"), LLM_SECONDS)
LLM_TOKENS = Counter("octryx_llm_tokens_total", "LLM tokens by provider, model, route, type (input, output,"
                     " cache_read, cache_write), engine (claude_code, codex, governed), role (work, review, spec,"
                     " engine_chain, none) and Workspace (no epic: it grows with every epic; per epic see the"
                     " run gauges)",
                     ("provider", "model", "route", "type", "engine", "role", "workspace"),
                     max_series=ATTRIBUTED_SERIES)
LLM_USAGE_EVENTS = Counter("octryx_llm_usage_events_total", "Recorded model calls (usage rows; a review may record"
                           " one row for several calls) by engine, model, role and Workspace",
                           ("engine", "model", "role", "workspace"), max_series=ATTRIBUTED_SERIES)
UNATTRIBUTED = Counter("octryx_metrics_unattributed_total", "Model calls counted without a run context (no run, or"
                       " none known in this process), by source", ("source",))
LLM_COST = Counter("octryx_llm_cost_usd_total", "Attributed LLM cost in USD by provider, model and route",
                   ("provider", "model", "route"))
SEAT_USAGE_LIST_USD = Counter(
    "octryx_seat_usage_list_usd_total", "What the seat calls would have cost through the API at list price (USD; the"
    " seat's API equivalent, never part of octryx_llm_cost_usd_total), by seat (a short pseudonym of the person's"
    " seat account), provider and model", ("seat", "provider", "model"))
SEAT_USAGE_UNPRICED = Counter(
    "octryx_seat_usage_unpriced_total", "Seat calls whose model has no list price (no API equivalent), by provider and"
    " model", ("provider", "model"))
TOOL_CALLS = Counter("octryx_tool_calls_total", "Agent tool calls by tool and status", ("tool", "status"))
TOOL_DURATION = Histogram("octryx_tool_call_duration_seconds", "Agent tool call duration in seconds", ("tool",),
                          TOOL_SECONDS)
TURNS = Counter("octryx_agent_turns_total", "Agent turns by agent (agent, workflow or client) and outcome",
                ("agent", "outcome"))
SESSIONS = Counter("octryx_agent_sessions_started_total", "Agent sessions started by agent type, origin and kind"
                   " (main, sub_agent)", ("agent_type", "origin", "kind"))
RUNS_STARTED = Counter("octryx_workflow_runs_started_total", "Workflow runs started by workflow and Workspace",
                       ("workflow", "workspace"))
RUNS_FINISHED = Counter("octryx_workflow_runs_finished_total", "Workflow runs finished by workflow, Workspace and"
                        " status (completed, stopped, failed)", ("workflow", "workspace", "status"))
RUN_DURATION = Histogram("octryx_workflow_run_duration_seconds", "Workflow run duration from start to finish in"
                         " seconds", ("workflow", "status"), RUN_SECONDS)
APPROVALS_REQUESTED = Counter("octryx_approvals_requested_total", "Approvals requested by what asks (session,"
                              " task_run, review)", ("source",))
APPROVALS_DECIDED = Counter("octryx_approvals_decided_total", "Approvals decided by outcome", ("status",))
APPROVAL_WAIT = Histogram("octryx_approval_wait_seconds", "Time from approval request to decision in seconds",
                          ("status",), APPROVAL_SECONDS)

METRICS: tuple[Metric, ...] = (LLM_REQUESTS, LLM_SECONDS_METRIC, LLM_TOKENS, LLM_COST, TOOL_CALLS, TOOL_DURATION,
                               TURNS, SESSIONS, RUNS_STARTED, RUNS_FINISHED, RUN_DURATION, APPROVALS_REQUESTED,
                               APPROVALS_DECIDED, APPROVAL_WAIT, SEAT_USAGE_LIST_USD,
                               SEAT_USAGE_UNPRICED, LLM_USAGE_EVENTS, UNATTRIBUTED)
