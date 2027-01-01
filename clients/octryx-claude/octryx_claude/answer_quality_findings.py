from __future__ import annotations

import re
from datetime import date

from .answer_quality_absence import _assumes_absence
from .answer_quality_bounds import unbounded_absence
from .answer_quality_claims import _reports_only_gaps, _unattributed_status, _uncited_location
from .answer_quality_evidence import _cited_reports, _graph_leads, _read_keys, _unread_reasons
from .answer_quality_parts import missing_part
from .answer_quality_quantities import quantity_conflict
from .answer_quality_scope import _scope_findings
from .answer_quality_status import _unsupported_nonimplementation
from .answer_quality_text import (
    _WORD,
    _cited,
    _conditional,
    _digest,
    _inferred_effect,
    _sentences,
    _word_count,
    prose,
)

_ABSENT_REASON = re.compile(
    r"\b(?:kein\w*|ohne|fehlt|no|missing|without)\b[^.?!\n]{0,50}"
    r"\b(?:begründung|herleitung|erklärung|grund|rationale|reason|explanation)\b"
    r"|\b(?:begründung|herleitung|erklärung|mechanismus|rationale|reason|mechanism)\b[^.?!\n]{0,75}"
    r"\b(?:fehlt|unklar|nicht (?:erklärt|dokumentiert|belegt)|missing|not (?:explained|documented))\b", re.I,
)


def _citation_findings(answer: str, records: list[dict], flags: dict, known: set[str], cited: set[str]) -> list[str]:
    leads = _graph_leads(records)
    issues = []
    if known and flags.get("keys") and not cited and not _reports_only_gaps(answer):
        issues.append("missing_key")
    if known and flags.get("keys") and re.search(r"(?:[(\[]|,\s*)\s*:\d+(?=[,;)\]])", answer):
        issues.append("short_key")
    if cited - known - leads:
        issues.append("unknown_key")
    if cited & leads:
        issues.append("graph_lead")
    if (known or leads) and flags.get("read") and not any(r["read"] for r in records):
        issues.append("missing_read")
    if flags.get("read") and (cited & known) - _read_keys(records):
        issues.append("unread_citation")
    if cited and (known or leads) and (flags.get("keys") or flags.get("read")) and _uncited_location(
            answer, keys_required=bool(flags.get("keys"))):
        issues.append("uncited_claim")
    return issues


def _names_author(answer: str, records: list[dict], salt: str) -> bool:
    authors = {a for r in records for a in r["authors"]}
    words = re.findall(_WORD, answer.casefold())
    return any(_digest(salt + " ".join(words[i:i+n])) in authors for i in range(len(words)) for n in (2, 3))


def _omits_latest_report(answer: str, cited: set[str], reports: list[tuple[str, str]]) -> bool:
    lead = re.sub(r"^#{1,6} [^\n]+\n+", "", answer.strip()).split("\n\n", 1)[0][:600]
    day, key = max(reports)
    local_day = date.fromisoformat(day).strftime("%d.%m.%Y")
    return key not in cited or (day not in lead and local_day not in lead and key not in lead)


def _omits_reason(text: str, records: list[dict], flags: dict, cited: set[str], reports: list[tuple[str, str]]) -> bool:
    # A later implementation note does not cover the earlier reasoning in the same revision.
    candidates = _unread_reasons(records, cited, flags)
    missing_context = flags.get("why") and any(
        key.partition(":")[0] == report.partition(":")[0]
        and int(key.partition(":")[2]) < int(report.partition(":")[2])
        for key in candidates for _, report in reports
    )
    return bool(candidates and (missing_context or _ABSENT_REASON.search(text)))


def _omits_consequence(text: str, records: list[dict], cited: set[str]) -> bool:
    return any(
        r.get("scope", {}).get("conditional") and cited.intersection(r.get("passages", ())) for r in records
    ) and not any(_conditional(line) or _inferred_effect(line) or re.search(
        r"\b(?:avoids?|prevents?|verhindert|vermeidet|sonst|andernfalls)\b", line, re.I
    ) for line in _sentences(text))


def findings(answer: str, records: list[dict], flags: dict, salt: str) -> list[str]:
    known = {k for r in records for k in r["keys"]}
    cited = _cited(answer)
    issues = _citation_findings(answer, records, flags, known, cited)
    unread = "unread_citation" in issues
    if flags.get("private") and _names_author(answer, records, salt):
        issues.append("author")
    reports = _cited_reports(records, cited)
    if reports and _omits_latest_report(answer, cited, reports):
        issues.append("chronology")
    if any(k in cited and later not in cited for r in records for k, later in r["links"]):
        issues.append("follow_up")
    if known:
        text = prose(answer)
        if (limit := flags.get("limit")) and _word_count(text) > limit:
            issues.append("too_long")
        if any(map(_unattributed_status, _sentences(text))):
            issues.append("unattributed_status")
        opened = {k for r in records for k in r.get("opened", [])}
        if opened and cited & known and not cited & opened and not unread:
            issues.append("decisive_key")
        if _omits_reason(text, records, flags, cited, reports):
            issues.append("unread_reason")
        if flags.get("consequence") and _omits_consequence(text, records, cited):
            issues.append("consequence_omitted")
        issues.extend(_scope_findings(text, cited, records, salt))
    # A search without hits has no known keys and is the most common origin of this conclusion.
    if _assumes_absence(prose(answer), records):
        issues.append("absence_inference")
    if records and quantity_conflict(answer, records, salt):
        issues.append("quantity_basis")
    if records and unbounded_absence(answer, records):
        issues.append("unbounded_absence")
    if known and missing_part(answer, flags, salt):
        issues.append("missing_part")
    if _unsupported_nonimplementation(answer, records):
        issues.append("nonimplementation_claim")
    return issues
