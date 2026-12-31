"""Closed findings about decision evidence: what is documented, and what a bounded view leaves unresolved.

No state here says that a decision is in force. A bounded view can report a withdrawal, never rule one out."""

from __future__ import annotations

from .consolidation import REPORTS, eligible, event_day, report_order

__all__ = ["add_possible_withdrawals", "assess"]

LINKS = {
    "decision": {"choice"},
    "rationale": {"reason"},
    "implementation": {"implementation_report"},
    "effect": {"effect"},
    "counter_evidence": {"supersession", "limitation", "ineffective"},
}
LEADING_REVISIONS = 3
MAX_CHAINS = 4
MAX_KEYS = 3
GUIDANCE = (
    "State the assessed day and validity_state. unresolved, undated, contradictory and possible_withdrawal mean the "
    "validity is not established: say so and never call the decision current. For possible_withdrawal, read the keys "
    "and verify that they concern the same subject. Each link in a chain needs its own evidence: a decision is no "
    "proof of implementation, and an implementation is no proof of effect. Report not_found links as undocumented. "
    "Finding no withdrawal in this bounded view does not show that none exists."
)


def _revision(row):
    return row["evidence_key"].partition(":")[0]


def _keys(rows):
    return list(dict.fromkeys(row["evidence_key"] for row in rows))[:MAX_KEYS]


def _withdrawals(rows, day, observed_on):
    """Withdrawals that apply on the day, and those announced with a later end."""
    found = [r for r in rows if "supersession" in r["signals"] and eligible(r, observed_on)]
    announced = [r for r in found if not r["valid_from"] and (r["valid_through"] or "") >= day.isoformat()]
    return [r for r in found if r not in announced], announced


def _retroactive(row, day, observed_on):
    """Recorded after the assessed day, but explicitly effective by then."""
    if "supersession" not in row["signals"] or not row["recorded_after_cutoff"]:
        return False
    if row["recorded_on"] > observed_on.isoformat():
        return False
    start, end = row["valid_from"], row["valid_through"]
    return bool((start and start <= day.isoformat()) or (end and end < day.isoformat()))


def _claims(rows):
    return [r for r in rows if REPORTS.intersection(r["signals"])]


def _latest_day(rows):
    return max((event_day(r) for r in rows if event_day(r)), default=None)


def _contradictions(rows, usable, withdrawals, day, observed_on):
    reasons = []
    relevant = [r for r in rows if (REPORTS | {"supersession"}).intersection(r["signals"])]
    if any(r["validity"] == "inconsistent" for r in relevant):
        reasons.append("inconsistent_dates")
    if any(_retroactive(r, day, observed_on) for r in rows):
        reasons.append("retroactive_withdrawal")
    dated = sorted((r for r in usable if event_day(r)), key=event_day)
    if report_order(dated)[2]:
        reasons.append("effective_and_recorded_order_differ")
    latest = _latest_day(usable)
    if latest and latest == _latest_day(withdrawals) and any(
        event_day(r) == latest and r not in withdrawals for r in usable
    ):
        reasons.append("report_and_withdrawal_on_same_day")
    return reasons


def _state(rows, day, observed_on):
    """The state of one revision on one day, with the reasons that limit it."""
    claims = _claims(rows)
    usable = [r for r in claims if eligible(r, observed_on)]
    withdrawals, announced = _withdrawals(rows, day, observed_on)
    if reasons := _contradictions(rows, usable, withdrawals, day, observed_on):
        return "contradictory", reasons
    withdrawn, reported = _latest_day(withdrawals), _latest_day(usable)
    if withdrawn and withdrawn >= (reported or ""):
        return "withdrawal_reported", []
    reasons = ["withdrawal_announced"] if announced else []
    if withdrawals and any(not event_day(r) for r in withdrawals):
        return "unresolved", [*reasons, "undated_withdrawal"]
    if not claims:
        return ("unresolved", reasons) if reasons else ("not_documented", [])
    if not usable:
        ended = any(r["valid_through"] and r["valid_through"] < day.isoformat() for r in claims)
        return "stated_interval_ended" if ended else "no_evidence_for_day", reasons
    if not reported:
        return "undated", reasons
    return "unresolved", [*reasons, "no_withdrawal_found_in_bounded_view"]


def _links(rows, observed_on):
    links = {}
    for name, roles in LINKS.items():
        matching = [r for r in rows if roles.intersection(r["signals"])]
        usable = [r for r in matching if eligible(r, observed_on)]
        if not usable:
            links[name] = {"state": "excluded_by_date" if matching else "not_found"}
            continue
        dated = sorted((r for r in usable if event_day(r)), key=event_day, reverse=True)
        links[name] = {
            "state": "dated" if dated else "undated",
            "evidence_keys": _keys([*dated, *(r for r in usable if not event_day(r))]),
        }
    return links


def assess(rows, ranks, *, as_of, observed_on):
    """Judge every revision on its own. Evidence from another source is a lead, not a link in the chain."""
    day = as_of or observed_on
    groups = {}
    for row in rows:
        groups.setdefault(_revision(row), []).append(row)
    order = sorted(groups, key=ranks.__getitem__)
    lead = next((r for r in order if _claims(groups[r])), None)
    if lead is None:
        lead = next((r for r in order if any("supersession" in x["signals"] for x in groups[r])), order[0])
    state, reasons = _state(groups[lead], day, observed_on)
    claimed = _latest_day([r for r in _claims(groups[lead]) if eligible(r, observed_on)])
    elsewhere = [
        row for revision in order if revision != lead
        for row in _withdrawals(groups[revision], day, observed_on)[0]
        if not event_day(row) or not claimed or event_day(row) >= claimed
    ]
    shown = [lead, *(
        r for r in order
        if r != lead and (ranks[r] < LEADING_REVISIONS or any("supersession" in x["signals"] for x in groups[r]))
    )]
    chains = []
    for revision in shown[:MAX_CHAINS]:
        own_state, own_reasons = _state(groups[revision], day, observed_on)
        chains.append({
            "revision_id": revision, "validity_state": own_state, "reasons": own_reasons,
            "links": _links(groups[revision], observed_on),
        })
    assessment = {
        "day": day.isoformat(), "observed_on": observed_on.isoformat(),
        "validity_state": state, "reasons": reasons, "possible_withdrawal_keys": [],
        "chains": chains, "chains_not_shown": len(groups) - len(chains), "guidance": GUIDANCE,
    }
    add_possible_withdrawals(assessment, _keys(elsewhere))
    return assessment


def add_possible_withdrawals(assessment, keys):
    """A withdrawal in another source lowers confidence. Its subject is unverified, so it proves nothing alone."""
    if not keys:
        return
    if assessment["validity_state"] in {"unresolved", "undated"}:
        assessment["validity_state"] = "possible_withdrawal"
    reasons = [r for r in assessment["reasons"] if r != "no_withdrawal_found_in_bounded_view"]
    assessment["reasons"] = list(dict.fromkeys([*reasons, "withdrawal_outside_leading_passages"]))
    assessment["possible_withdrawal_keys"] = list(dict.fromkeys(
        [*keys, *assessment["possible_withdrawal_keys"]]
    ))[:MAX_KEYS]
