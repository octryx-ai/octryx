"""The one decision on a command from the findings of its analyzers."""

from __future__ import annotations

from collections.abc import Sequence

from .contract import SecurityAnalysisReport, SecurityAnalyzerFinding

_ACTION_ORDER = {"allow": 1, "review": 2, "deny": 3}
_RISK_ORDER = {"low": 1, "normal": 1, "medium": 2, "high": 3, "critical": 4}


def action_rank(action: str) -> int:
    return _ACTION_ORDER.get(str(action or "").strip().lower(), 1)


def risk_rank(risk_level: str) -> int:
    return _RISK_ORDER.get(str(risk_level or "").strip().lower(), 1)


def report_from_findings(findings: Sequence[SecurityAnalyzerFinding], chain: Sequence[str]) -> SecurityAnalysisReport:
    # The strictest action decides, then the highest risk; among equals the first analyzer of the chain.
    if not findings:
        return SecurityAnalysisReport(
            action="allow",
            risk_level="low",
            reason="No security analyzers were active for this request.",
            findings=[],
            analyzer_chain=list(chain),
        )
    stopping = [finding for finding in findings if finding.action != "allow"]
    decisive = max(stopping or findings, key=lambda item: (action_rank(item.action), risk_rank(item.risk_level)))
    return SecurityAnalysisReport(
        action=decisive.action if stopping else "allow",
        risk_level=decisive.risk_level,
        reason=decisive.reason,
        findings=list(findings),
        analyzer_chain=list(chain),
    )


__all__ = ["action_rank", "report_from_findings", "risk_rank"]
