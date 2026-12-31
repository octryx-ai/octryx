"""The ``llm_risk`` verdict: a model's answer and the configured thresholds as one finding."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..command_analysis.contract import SecurityAnalyzerFinding
from ..command_analysis.decision import action_rank


def _score_to_action(*, score: int, review_threshold: int, deny_threshold: int) -> str:
    if score >= deny_threshold:
        return "deny"
    if score >= review_threshold:
        return "review"
    return "allow"


def _score_to_risk_level(score: int) -> str:
    if score >= 90:
        return "critical"
    if score >= 70:
        return "high"
    if score >= 40:
        return "medium"
    return "low"


def _score(payload: Mapping[str, Any], default: int) -> int:
    try:
        score = int(float(payload.get("score")))
    except (TypeError, ValueError):
        score = default
    return max(0, min(score, 100))


def risk_finding(payload: Mapping[str, Any], *, review_threshold: int, deny_threshold: int) -> SecurityAnalyzerFinding:
    # The stricter of the score's action and the model's own; an answer without a score asks for review.
    score = _score(payload, review_threshold)
    threshold_action = _score_to_action(score=score, review_threshold=review_threshold, deny_threshold=deny_threshold)
    suggested_action = str(payload.get("recommended_action") or "").strip().lower()
    suggested_action = suggested_action if suggested_action in {"allow", "review", "deny"} else "allow"
    risk_level = str(payload.get("risk_level") or "").strip().lower()
    if risk_level not in {"low", "medium", "high", "critical"}:
        risk_level = _score_to_risk_level(score)
    raw_signals = payload.get("signals")
    signals = raw_signals if isinstance(raw_signals, list) else []
    return SecurityAnalyzerFinding(
        analyzer="llm_risk",
        action=max(threshold_action, suggested_action, key=action_rank),
        risk_level=risk_level,
        reason=str(payload.get("reason") or "").strip() or "LLM risk analyzer provided no reason.",
        details={
            "score": score,
            "threshold_action": threshold_action,
            "review_threshold": review_threshold,
            "deny_threshold": deny_threshold,
            "recommended_action": suggested_action,
            "confidence": payload.get("confidence"),
            "signals": [str(item).strip() for item in signals if str(item).strip()],
            "provider_name": payload.get("provider_name"),
            "provider_display_name": payload.get("provider_display_name"),
            "model": payload.get("model"),
        },
    )


__all__ = ["risk_finding"]
