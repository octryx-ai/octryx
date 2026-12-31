"""The reviewer's verdict: a closed schema, parsed strictly."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

VERDICT_PASS, VERDICT_CHANGES = "pass", "changes"
SEVERITIES = ("high", "medium", "low")
BLOCKING_SEVERITIES = frozenset({"high", "medium"})
ACCEPTANCE_STATES = ("covered", "partial", "missing")
MAX_ACCEPTANCE, MAX_ACCEPTANCE_TEXT = 30, 300
MAX_REPLIES, MAX_REPLY_CHARS = 3, 500


@dataclass(frozen=True, slots=True)
class Finding:
    severity: str
    file: str
    line: int
    fix: str
    #: Stable over the rounds of one review (``F1``, ``F2``, ...): a follow-up review answers each previous id.
    #: Empty on a finding parsed from a first answer before the caller numbers it.
    id: str = ""
    #: The replacement of the lines ``start_line``..``line``; empty without one. Kept after ``id``: callers build
    #: findings positionally ``Finding(severity, file, line, fix, id)``.
    suggestion: str = ""
    start_line: int = 0
    #: What people answered in the finding's thread; a follow-up review weighs them. Empty without a thread.
    replies: tuple[str, ...] = ()

    def render(self) -> str:
        return f"{self.file}:{self.line} [{self.severity}] {self.fix}"

    def to_dict(self) -> dict[str, Any]:
        record = asdict(self)
        record["replies"] = list(self.replies)
        return {key: value for key, value in record.items()
                if value or key not in ("id", "suggestion", "start_line", "replies")}


@dataclass(frozen=True, slots=True)
class Verdict:
    verdict: str
    summary: str
    findings: tuple[Finding, ...]
    assumptions: tuple[str, ...] = ()
    walkthrough: tuple[tuple[str, str], ...] = ()
    acceptance: tuple[tuple[str, str, str], ...] = ()

    @property
    def passed(self) -> bool:
        return self.verdict == VERDICT_PASS

    def to_dict(self) -> dict[str, Any]:
        record = {"verdict": self.verdict, "summary": self.summary,
                  "findings": [finding.to_dict() for finding in self.findings]}
        record = {**record, "assumptions": list(self.assumptions)} if self.assumptions else record
        if self.walkthrough:
            record["walkthrough"] = [{"file": file, "change": change} for file, change in self.walkthrough]
        if self.acceptance:
            record["acceptance"] = [{"criterion": criterion, "status": status, "evidence": evidence}
                                    for criterion, status, evidence in self.acceptance]
        return record


def finding_from(raw: Any) -> Finding | None:
    if not isinstance(raw, dict):
        return None
    severity, file, fix, line = (str(raw.get("severity") or "").strip().lower(), str(raw.get("file") or "").strip(),
                                 str(raw.get("fix") or "").strip(), raw.get("line"))
    if severity not in SEVERITIES or not fix:
        return None
    # A finding without a line concerns the file or the work item as a whole: line 1, file "(work item)".
    if type(line) is not int or line < 1:
        line = 1
    suggestion, start = _suggestion(raw, line)
    return Finding(severity, (file or "(work item)")[:300], line, fix, str(raw.get("id") or "").strip()[:20],
                   suggestion, start, _replies(raw.get("replies")))


def _replies(raw: Any) -> tuple[str, ...]:
    if not isinstance(raw, list):
        return ()
    texts = [str(item).strip()[:MAX_REPLY_CHARS] for item in raw if isinstance(item, str) and item.strip()]
    return tuple(texts[-MAX_REPLIES:])


def _suggestion(raw: dict, line: int) -> tuple[str, int]:
    text = raw.get("suggestion")
    if not isinstance(text, str) or not text.strip():
        return "", 0
    start = raw.get("start_line")
    start = start if type(start) is int and 1 <= start <= line else line
    return text, start


def parse_verdict(answer: Any) -> Verdict | None:
    if not isinstance(answer, dict):
        return None
    verdict = str(answer.get("verdict") or "").strip().lower()
    raw = answer.get("findings") if answer.get("findings") is not None else []
    if verdict not in (VERDICT_PASS, VERDICT_CHANGES) or not isinstance(raw, list):
        return None
    findings = [finding_from(item) for item in raw]
    if any(item is None for item in findings):
        return None
    blocking = [item for item in findings if item.severity in BLOCKING_SEVERITIES]
    if (verdict == VERDICT_PASS and blocking) or (verdict == VERDICT_CHANGES and not findings):
        return None
    return Verdict(verdict, str(answer.get("summary") or "").strip(), tuple(findings),
                   parse_assumptions(answer.get("assumptions")), _walkthrough(answer.get("walkthrough")),
                   parse_acceptance(answer.get("acceptance")))


def parse_acceptance(raw: Any) -> tuple[tuple[str, str, str], ...]:
    """The (criterion, status, evidence) rows of an answer; unusable rows are left out."""
    if not isinstance(raw, list):
        return ()
    rows = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        criterion = str(item.get("criterion") or "").strip()[:MAX_ACCEPTANCE_TEXT]
        status = str(item.get("status") or "").strip().lower()
        if criterion and status in ACCEPTANCE_STATES:
            rows.append((criterion, status, str(item.get("evidence") or "").strip()[:MAX_ACCEPTANCE_TEXT]))
    return tuple(rows[:MAX_ACCEPTANCE])


def _walkthrough(raw: Any) -> tuple[tuple[str, str], ...]:
    if not isinstance(raw, list):
        return ()
    entries = [(str(item.get("file") or "").strip(), str(item.get("change") or "").strip())
               for item in raw if isinstance(item, dict)]
    return tuple((file, change) for file, change in entries if file and change)


def parse_assumptions(raw: Any) -> tuple[str, ...]:
    """The non-empty assumption texts of an answer."""
    if not isinstance(raw, list):
        return ()
    texts = [str(item).strip() for item in raw if isinstance(item, (str, int, float)) and str(item).strip()]
    return tuple(texts)


def verdict_from_record(record: Any) -> Verdict | None:
    return parse_verdict(record) if isinstance(record, dict) else None


__all__ = ["ACCEPTANCE_STATES", "BLOCKING_SEVERITIES", "MAX_ACCEPTANCE", "MAX_ACCEPTANCE_TEXT", "MAX_REPLIES",
           "MAX_REPLY_CHARS", "SEVERITIES", "VERDICT_CHANGES", "VERDICT_PASS", "Finding", "Verdict", "finding_from",
           "parse_acceptance", "parse_assumptions", "parse_verdict", "verdict_from_record"]
