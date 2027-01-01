"""The closed verdict of an artefact review, and what a run's recorded one means for a check."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from octryx_review.verdict import BLOCKING_SEVERITIES, SEVERITIES

_FINDING_TEXTS = ("field_or_claim_id", "reason", "requested_change")


@dataclass(frozen=True)
class Finding:
    severity: str
    field_or_claim_id: str
    reason: str
    requested_change: str

    def render(self) -> str:
        return f"{self.field_or_claim_id} [{self.severity}] {self.reason}: {self.requested_change}"


@dataclass(frozen=True)
class Verdict:
    verdict: str
    summary: str
    findings: tuple[Finding, ...]

    @property
    def passed(self) -> bool:
        return self.verdict == "pass"

    def to_dict(self) -> dict:
        return {"verdict": self.verdict, "summary": self.summary, "findings": [asdict(f) for f in self.findings]}


def verdict_rejection(raw: Any) -> str:
    # A fixed code, never the model's text.
    if raw is None:
        return "no_json_object"
    if not isinstance(raw, dict) or set(raw) != {"verdict", "summary", "findings"}:
        return "top_level_keys"
    if raw["verdict"] not in {"pass", "changes"}:
        return "verdict_value"
    if not isinstance(raw["summary"], str) or not raw["summary"].strip():
        return "summary"
    if not isinstance(raw["findings"], list) or len(raw["findings"]) > 30:
        return "findings_list"
    for item in raw["findings"]:
        if not isinstance(item, dict) or set(item) != {"severity", *_FINDING_TEXTS}:
            return "finding_keys"
        if item["severity"] not in SEVERITIES:
            return "finding_severity"
        if any(not isinstance(item[k], str) or not item[k].strip() for k in _FINDING_TEXTS):
            return "finding_text"
        if any(len(item[k]) > 1000 for k in _FINDING_TEXTS):
            return "finding_too_long"
    if raw["verdict"] == "pass" and any(item["severity"] in BLOCKING_SEVERITIES for item in raw["findings"]):
        return "pass_with_blocking_finding"
    if raw["verdict"] == "changes" and not raw["findings"]:
        return "changes_without_finding"
    return ""


def parse_verdict(raw: Any) -> Verdict | None:
    if verdict_rejection(raw):
        return None
    findings = tuple(Finding(**item) for item in raw["findings"])
    return Verdict(raw["verdict"], raw["summary"][:1000], findings)


def recorded_verdict(record: dict[str, Any]) -> Verdict | None:
    return parse_verdict({key: record.get(key) for key in ("verdict", "summary", "findings")})


def evaluate(record: dict[str, Any] | None) -> tuple[str, str]:
    if not record or record.get("mode") != "artefact" or record.get("binding_verified") is not True:
        return "failed", "no current independent artifact review"
    verdict = recorded_verdict(record)
    if verdict is None:
        return "failed", "invalid artifact verdict"
    return ("passed", "") if verdict.passed else ("failed", "; ".join(f.render() for f in verdict.findings))


__all__ = ["Finding", "Verdict", "evaluate", "parse_verdict", "recorded_verdict", "verdict_rejection"]
