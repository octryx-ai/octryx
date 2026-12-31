"""The JSON of a thread's usage totals and its workflow ROI comparison."""

from __future__ import annotations

from typing import Any

__all__ = ["serialize_thread_stats"]


def _cost_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "provider": row.get("provider") or "",
        "model": row.get("model") or "",
        "requestCount": int(row.get("request_count") or 0),
        "inputTokens": int(row.get("input_tokens") or 0),
        "outputTokens": int(row.get("output_tokens") or 0),
        "cost": float(row.get("cost") or 0),
    }


def serialize_thread_stats(stats: dict[str, Any] | None) -> dict[str, Any] | None:
    if not stats:
        return None
    return {
        "contextTokens": int(stats.get("context_tokens") or 0),
        "inputTokens": int(stats.get("input_tokens") or 0),
        "outputTokens": int(stats.get("output_tokens") or 0),
        "cacheReadInputTokens": int(stats.get("cache_read_input_tokens") or 0),
        "cacheWriteInputTokens": int(stats.get("cache_write_input_tokens") or 0),
        "nonCachedInputTokens": int(stats.get("non_cached_input_tokens") or 0),
        "totalCost": float(stats.get("total_cost") or 0),
        "costByModel": [_cost_row(row) for row in stats.get("cost_by_model") or [] if isinstance(row, dict)],
        "requestCount": int(stats.get("request_count") or 0),
        "llmRequestCount": int(stats.get("llm_request_count") or stats.get("request_count") or 0),
        "toolCallCount": int(stats.get("tool_call_count") or 0),
        "turnTraceCount": int(stats.get("turn_trace_count") or 0),
        "deterministicStepCount": int(stats.get("deterministic_step_count") or 0),
        "zeroCostReason": stats.get("zero_cost_reason") or "",
        "workflowRoi": _serialize_workflow_roi(stats.get("workflow_roi")),
        "messageCount": int(stats.get("message_count") or 0),
        "userMessageCount": int(stats.get("user_message_count") or 0),
        "assistantMessageCount": int(stats.get("assistant_message_count") or 0),
        "lastModel": stats.get("last_model") or "",
        "lastProvider": stats.get("last_provider") or "",
    }


def _serialize_workflow_roi(roi: object) -> dict[str, Any] | None:
    if not isinstance(roi, dict):
        return None
    return {
        "status": roi.get("status") or "",
        "workflowId": roi.get("workflow_id") or "",
        "workflowClass": roi.get("workflow_class") or "",
        "baselineSampleCount": int(roi.get("baseline_sample_count") or 0),
        "current": _roi_metrics(roi.get("current")),
        "baseline": _roi_metrics(roi.get("baseline")),
        "savings": _roi_savings(roi.get("savings")),
        "quality": _roi_quality(roi.get("quality")),
    }


def _roi_metrics(metrics: object) -> dict[str, Any]:
    row = metrics if isinstance(metrics, dict) else {}
    return {
        "inputTokens": int(row.get("input_tokens") or 0),
        "outputTokens": int(row.get("output_tokens") or 0),
        "totalTokens": int(row.get("total_tokens") or 0),
        "totalCost": float(row.get("total_cost") or 0),
        "llmRequestCount": int(row.get("llm_request_count") or 0),
        "toolCallCount": int(row.get("tool_call_count") or 0),
        "deterministicStepCount": int(row.get("deterministic_step_count") or 0),
    }


def _roi_savings(savings: object) -> dict[str, Any]:
    row = savings if isinstance(savings, dict) else {}
    return {
        "tokenDelta": int(row.get("token_delta") or 0),
        "tokenReductionPercent": float(row.get("token_reduction_percent") or 0),
        "costDelta": float(row.get("cost_delta") or 0),
        "costReductionPercent": float(row.get("cost_reduction_percent") or 0),
        "llmRequestDelta": int(row.get("llm_request_delta") or 0),
        "toolCallDelta": int(row.get("tool_call_delta") or 0),
    }


def _roi_quality(quality: object) -> dict[str, Any]:
    row = quality if isinstance(quality, dict) else {}
    return {
        "status": row.get("status") or "not_measured",
        "current": _roi_quality_bucket(row.get("current")),
        "baseline": _roi_quality_bucket(row.get("baseline")),
    }


def _roi_quality_bucket(bucket: object) -> dict[str, Any]:
    row = bucket if isinstance(bucket, dict) else {}
    return {
        "runCount": int(row.get("run_count") or 0),
        "passedCount": int(row.get("passed_count") or 0),
        "failedCount": int(row.get("failed_count") or 0),
        "passRate": float(row.get("pass_rate") or 0),
    }
