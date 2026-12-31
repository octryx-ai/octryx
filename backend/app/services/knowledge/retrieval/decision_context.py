"""Bounded context expansion over the same governed revisions as the search hits."""

from __future__ import annotations

from octryx_knowledge.assessment import add_possible_withdrawals
from octryx_knowledge.consolidation import current_day

from ..ledger.errors import EvidenceLedgerError
from ..temporal.decision_evidence import decision_context, mentions_withdrawal
from .decision_followup import later_evidence
from .research import follow_reference
from .scoped import scoped_read

LEADING_REVISIONS = 3
# Lower ranked revisions are read only when their own hit reports a withdrawal.
MAX_WITHDRAWAL_READS = 3


def _to_read(anchors, passages):
    # The leading revisions, then lower ranked hits that report a withdrawal under any title.
    leaders = list(anchors.values())[:LEADING_REVISIONS]
    leading = {key.partition(":")[0] for _, key in leaders}
    withdrawing = {}
    for key, text in passages.items():
        revision = key.partition(":")[0]
        if revision not in leading and revision not in withdrawing and mentions_withdrawal(key, text):
            withdrawing[revision] = (anchors[revision][0], key)
    return [*leaders, *list(withdrawing.values())[:MAX_WITHDRAWAL_READS]]


def _search_limits(result, *, found, verified):
    limits = ["passages_outside_read_window"]
    if found > verified:
        limits.append("revisions_not_read")
    if len(result.evidence) >= getattr(result, "limit", len(result.evidence) + 1):
        limits.append("search_limit_reached")
    # A missing reranker changes the order, not what was searched.
    states = getattr(result, "workspace_states", {}).values()
    if any(state != "ok" for modes in states for mode, state in modes.items() if mode != "rerank"):
        limits.append("partial_retrieval")
    return limits


async def _verified_passages(db, scope, result):
    titles = {}
    passages = {}
    anchors = {}
    related = {}
    for scoped in result.evidence:
        hit = scoped.hit.evidence
        titles[hit.evidence_key] = (scoped.workspace_id, getattr(hit, "source_title", ""))
        passages[hit.evidence_key] = hit.text
        anchors.setdefault(hit.evidence_key.partition(":")[0], (scoped.workspace_id, hit.evidence_key))
    verified = set()
    # A heading, a reason and the setting it explains can fall on opposite sides of a chunk boundary.
    for workspace, key in _to_read(anchors, passages):
        try:
            owner, read = await scoped_read(db, scope=scope, evidence_key=key, window=3)
        except EvidenceLedgerError:
            continue
        if owner != workspace or not read.current:
            continue
        verified.add(key.partition(":")[0])
        for neighbour, text in read.passages:
            if neighbour not in passages:
                titles[neighbour] = titles[key]
                related[neighbour] = key
                passages[neighbour] = text
    # Only refreshed revisions may contribute to a timeline, including direct search hits.
    passages = {k: text for k, text in passages.items() if k.partition(":")[0] in verified}
    return titles, passages, related, len(anchors), len(verified)


async def search_decisions(
    db, scope, result, as_of, *, runtime=None, products=None, version=None, observed_on=None
):
    # Assess decisions for ``as_of``, as known on ``observed_on``.
    # Neither day affects access: every contributing revision is read again under the current permissions.
    observed_on = observed_on or current_day()
    titles, passages, related, found, verified = await _verified_passages(db, scope, result)
    context = decision_context(passages.items(), as_of=as_of, observed_on=observed_on)
    limits = _search_limits(result, found=found, verified=verified)
    if context:
        _read_withdrawals_first(context, context["assessment"]["possible_withdrawal_keys"])
    link = None
    if runtime is not None:
        link = await follow_reference(
            db, scope=scope, runtime=runtime, passages=passages, titles=titles, products=products, version=version
        )
        if context:
            follow_limits, withdrawals = await later_evidence(
                db, scope=scope, runtime=runtime, products=products, version=version, context=context,
                passages=passages, titles=titles, as_of=as_of, observed_on=observed_on,
            )
            limits += follow_limits
            add_possible_withdrawals(context["assessment"], withdrawals)
            _read_withdrawals_first(context, withdrawals)
    else:
        limits.append("follow_up_not_run")
    if link:
        context = context or {"signals": [], "basis": "reference_only"}
        context["reference"] = link
        context["reference_guidance"] = (
            "Read both from_key and the linked original with knowledge_read. A mention does not establish "
            "cause. Distinguish symptoms in the original from explanations in subsequent records."
        )
    if context:
        context["coverage"] = {
            "complete": False, "revisions_found": found, "revisions_read": verified,
            "limits": list(dict.fromkeys(limits)),
        }
        for row in context["signals"]:
            key = row["evidence_key"]
            row["search_hit"] = related.get(key, key)
    return context


def _read_withdrawals_first(context, keys):
    review = context["review"]
    review["read_first"] = list(dict.fromkeys([*keys[:1], *review["read_first"]]))[:4]
