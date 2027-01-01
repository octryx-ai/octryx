"""Cited decision histories, grouped by revision. Observation and effective dates are independent."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime

__all__ = ["QUALIFIERS", "REPORTS", "current_day", "eligible", "event", "event_day", "history"]

REPORTS = {"choice", "implementation_report", "workaround"}
QUALIFIERS = {"limitation", "open", "supersession", "ineffective"}
EXCLUDED = {"expired", "inconsistent", "not_yet_effective"}


def current_day():
    """The default observation day. Resolve it once at the entry point and pass it on."""
    return datetime.now(UTC).date()


def event_day(row):
    return row["recorded_on"] or row["valid_from"]


def eligible(row, observed_on):
    observed = observed_on.isoformat()
    if (row["recorded_on"] or "") > observed:
        return False
    if row["validity"] == "not_assessed":
        if (row["valid_from"] or "") > observed:
            return False
        if row["valid_through"] and row["valid_through"] < observed and "supersession" not in row["signals"]:
            return False
    if row["recorded_after_cutoff"]:
        return False
    return row["validity"] not in EXCLUDED or (
        row["validity"] == "expired" and "supersession" in row["signals"]
    )


def event(row):
    return {"date_basis": "recorded_on" if row["recorded_on"] else "valid_from", **{field: row[field] for field in (
        "evidence_key", "recorded_on", "valid_from", "valid_through", "signals", "excerpt", "validity",
        "date_state",
    )}}


def report_order(reports):
    """The latest report, the one effective last, and whether the two orders disagree. Expects date order."""
    latest = reports[-1] if reports else None
    effective = max(reports, key=lambda r: r["valid_from"] or event_day(r), default=None)
    ambiguous = bool(latest and effective is not latest and effective["valid_from"] != latest["valid_from"])
    return latest, effective, ambiguous


def history(rows, ranks, observed_on):
    """Keep unrelated documents apart. An undated description cannot override a dated change."""
    groups = defaultdict(list)
    # A lower ranked revision matters when it reports a withdrawal, whatever its title or position.
    withdrawing = {r["evidence_key"].partition(":")[0] for r in rows if "supersession" in r["signals"]}
    for row in rows:
        revision = row["evidence_key"].partition(":")[0]
        if ranks[revision] < 3 or revision in withdrawing:
            groups[revision].append(row)
    histories = []
    for group in groups.values():
        dated = [r for r in group if event_day(r) and (REPORTS | QUALIFIERS).intersection(r["signals"])]
        if not dated:
            continue
        ordered = sorted((r for r in dated if eligible(r, observed_on)), key=event_day)
        reports = [r for r in ordered if REPORTS.intersection(r["signals"])]
        caveats = [r for r in ordered if QUALIFIERS.intersection(r["signals"])]
        latest, effective, ambiguous = report_order(reports)
        qualification = caveats[-1] if caveats else None
        # A later open question must not push an earlier withdrawal out of the timeline.
        withdrawal = next((r for r in reversed(caveats) if "supersession" in r["signals"]), None)
        selected = [r for r in (latest, qualification, withdrawal) if r]
        # Preserve conflicting same-day reports. Source order cannot break a date tie.
        ties = [r for r in reports if latest and event_day(r) == event_day(latest) and r is not latest]
        if ambiguous:
            selected.append(effective)
        if ties:
            selected.append(ties[0])
        if reports and event_day(reports[0]) < event_day(latest):
            selected.append(reports[0])
        timeline = sorted([r for i, r in enumerate(selected) if r not in selected[:i]], key=event_day)
        histories.append({
            "events": [event(r) for r in timeline],
            "latest_report_key": latest["evidence_key"] if latest and not ties and not ambiguous else None,
            "date_order_conflict": ambiguous,
            "same_day_reports": bool(ties),
            "qualification_key": qualification["evidence_key"] if qualification else None,
            "withdrawal_key": withdrawal["evidence_key"] if withdrawal else None,
            "other_context_keys": list(dict.fromkeys(
                r["evidence_key"] for r in group if eligible(r, observed_on) and r not in timeline
            ))[:3],
            "excluded_keys": list(dict.fromkeys(
                r["evidence_key"] for r in dated if not eligible(r, observed_on)
            ))[:3],
            "omitted_events": len(ordered) - len(timeline),
        })
    if not histories:
        return None
    return {
        "guidance": (
            "Start the answer with the latest reported state for the requested subject and its date, as a report "
            "and not as the confirmed current state. If withdrawal_key is set, compare its date with that report. "
            "Label the original description as historical when a later change addresses it. Never call both "
            "states current. Check qualifications, same-day conflicts and related evidence before concluding. "
            "An open alternative does not undo a reported change. A report does not prove present deployment. "
            "Keep proposals, rejected options and unknown validity separate. Cite exact passage keys."
        ),
        "histories": histories,
    }
