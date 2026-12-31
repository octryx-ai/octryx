"""Bounded lexical follow-up for dated qualifications, never a recursive agent query."""

from __future__ import annotations

import re

from octryx_knowledge.consolidation import QUALIFIERS, REPORTS, current_day, eligible, event, event_day

from ..ledger.errors import EvidenceLedgerError
from ..sources.scope import normalize_products
from ..temporal.decision_evidence import mentions_withdrawal, passage_signals
from .evidence import retrieve_workspace_evidence
from .scoped import scoped_read

SAMPLE_LIMIT = 32
MAX_FOLLOW_UP_READS = 4

_WORD = re.compile(r"[^\W\d_][\w]{1,38}\b")
_COMMON = set("the for from this with plan change changes still open have need needs will should must "
              "implemented deployed enabled supported available applied decided possible everything fully "
              "and not only also new are was were been that must review issue missing status "
              "der die das ist und mit für eine nicht muss noch wird offen werden wurde".split())


def _words(text):
    return [w.casefold() for w in _WORD.findall(text) if w.casefold() not in _COMMON]


def subject(title, excerpt, related):
    # An anchor from the title and a concept repeated in an independent passage.
    words = _words(title.split(": ", 1)[-1])
    shared = set(_words(related))
    focus = next((w for w in _words(excerpt) if len(w) >= 4 and w in shared), None)
    if not focus:
        return None
    labels = [w for w in words if w != focus]
    if not labels:
        return None
    acronyms = {w.lower() for w in _WORD.findall(title) if w.isupper() and len(w) <= 6}
    return focus, next((w for w in labels if w in acronyms), labels[0])


def _candidates(hits, *, terms, own, passages):
    # One hit per revision, withdrawals first. A changed title still matches when the text names the subject.
    found = {}
    limits = []
    for hit in hits:
        revision = hit.evidence_key.partition(":")[0]
        text = getattr(hit, "text", "")
        withdrawal = mentions_withdrawal(hit.evidence_key, text)
        # The anchor's own revision can hold a withdrawal outside the window that was read.
        if revision == own and (not withdrawal or hit.evidence_key in passages):
            continue
        if not set(terms).issubset(_words(f"{hit.source_title} {text}")):
            if withdrawal:
                limits.append("withdrawal_with_unconfirmed_subject")
            continue
        if revision not in found or (withdrawal and not found[revision][0]):
            found[revision] = (withdrawal, hit)
    ordered = sorted(found.values(), key=lambda item: not item[0])
    if len(ordered) > MAX_FOLLOW_UP_READS:
        limits.append("follow_up_reads_exhausted")
    return [hit for _, hit in ordered[:MAX_FOLLOW_UP_READS]], limits


def _on_subject(row, terms, title, text):
    # "The decision was withdrawn" rarely repeats the subject, so its passage and title must name it.
    words = _words(f"{title} {text}")
    if "supersession" in row["signals"]:
        return set(terms).issubset(words)
    return terms[0] in _words(row["excerpt"]) and terms[1] in words


def _reported_day(group):
    # A withdrawal is compared with the report, not with a later open question about it.
    reports = [r for r in group["events"] if REPORTS.intersection(r["signals"])]
    return event_day((reports or group["events"])[-1])


def _follow_up_subject(histories, titles, passages):
    for group in sorted(histories, key=lambda g: (bool(g["withdrawal_key"]), not g["qualification_key"])):
        if not group["events"]:
            continue
        anchor = group["events"][-1]
        key = anchor["evidence_key"]
        owner, title = titles[key]
        related = " ".join(text for k, text in passages.items()
                           if k != key and k.partition(":")[0] == key.partition(":")[0])
        terms = subject(title, anchor["excerpt"], related)
        if terms:
            return group, anchor, key, owner, terms
    return None


def _follow_up_scope(scope, owner, products):
    authorized = scope.primary
    if owner != authorized.project_id:
        binding = scope.source_for(owner)
        if binding is None:
            return None
        narrowed = binding.products_for(tuple(normalize_products(products)) if products else ())
        if narrowed is None:
            return None
        products = list(narrowed) or None
        authorized = binding.authorized
    return authorized, products


async def later_evidence(
    db, *, scope, runtime, products, version, context, passages, titles, as_of, observed_on=None
):
    # At most one subject lookup plus a few validated reads, within the originating workspace.
    # Returns the limits of the follow-up and the keys of withdrawals found by it.
    observed_on = observed_on or current_day()
    limits = ["follow_up_same_workspace_only"]
    if products or version:
        limits.append("follow_up_uses_request_filters")
    histories = context.get("chronology", {}).get("histories", [])
    if len(histories) > 1:
        limits.append("other_histories_not_followed")
    subject_match = _follow_up_subject(histories, titles, passages)
    if subject_match is None:
        return [*limits, "follow_up_not_possible"], []
    group, anchor, key, owner, terms = subject_match
    selected = _follow_up_scope(scope, owner, products)
    if selected is None:
        return [*limits, "follow_up_not_possible"], []
    authorized, products = selected
    try:
        result = await retrieve_workspace_evidence(
            db, runtime=runtime, authorized=authorized, query_text=" ".join(terms),
            products=products, version=version, limit=SAMPLE_LIMIT,
        )
    except EvidenceLedgerError:
        group["follow_up"] = "unavailable"
        return [*limits, "follow_up_unavailable"], []
    if len(result.evidence) >= SAMPLE_LIMIT:
        limits.append("follow_up_sample_full")
    hits, skipped = _candidates(result.evidence, terms=terms, own=key.partition(":")[0], passages=passages)
    limits += skipped
    later = []
    undated = []
    for hit in hits:
        try:
            workspace, read = await scoped_read(db, scope=scope, evidence_key=hit.evidence_key, window=3)
        except EvidenceLedgerError:
            read = None
        if not read or workspace != owner or not read.current:
            limits.append("follow_up_unverified")
            continue
        for neighbour, text in read.passages:
            # The anchor's own passages were already assessed together with it.
            if neighbour in passages and neighbour.partition(":")[0] == key.partition(":")[0]:
                continue
            for row in passage_signals(neighbour, text, as_of):
                if not eligible(row, observed_on) or not _on_subject(row, terms, hit.source_title, text):
                    continue
                day = event_day(row)
                if "supersession" in row["signals"]:
                    if not day:
                        undated.append(neighbour)
                    elif day >= _reported_day(group):
                        later.append(event(row))
                elif day and day > event_day(anchor) and (REPORTS | QUALIFIERS).intersection(row["signals"]):
                    later.append(event(row))
    return _attach_follow_up(context, group, key, later, undated, limits)


def _attach_follow_up(context, group, key, later, undated, limits):
    if undated:
        group["undated_withdrawal_keys"] = list(dict.fromkeys(undated))[:3]
    if not later:
        group["follow_up"] = "undated_withdrawal_found" if undated else "no_verified_later_match_in_sample"
        return limits, list(dict.fromkeys(undated))
    later.sort(key=event_day, reverse=True)
    withdrawals = [r for r in later if "supersession" in r["signals"]]
    # Keep the latest withdrawal visible next to the latest evidence of any kind.
    leading = [later[0], *withdrawals[:1], *later[1:]]
    matches = [r for i, r in enumerate(leading) if r not in leading[:i]][:2]
    matches.sort(key=event_day, reverse=True)
    group["related_later_evidence"] = matches
    group["compare_in_order"] = [key, *dict.fromkeys(r["evidence_key"] for r in reversed(matches))]
    group["follow_up"] = "Compare these later passages with the qualification. Verify subject and scope before merging."
    review = context["review"]
    review["read_first"] = list(dict.fromkeys([
        matches[0]["evidence_key"], key, *review["read_first"],
    ]))[:4]
    return limits, list(dict.fromkeys([*(r["evidence_key"] for r in withdrawals), *undated]))
