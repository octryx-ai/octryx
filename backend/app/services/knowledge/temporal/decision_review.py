"""Prioritize conflicting decision signals and their supporting passages for review."""

from octryx_knowledge.consolidation import eligible as is_eligible


def review_signals(rows, ranks, observed_on):
    # Flag competing signals within a revision, without inferring that claims concern the same subject.
    groups = {}
    for row in rows:
        revision = row["evidence_key"].partition(":")[0]
        group = groups.setdefault(revision, {})
        for role in row["signals"]:
            group.setdefault(role, row["evidence_key"])
    pairs = []
    for roles in groups.values():
        for claim in ("implementation_report", "choice", "proposal"):
            for caveat in ("limitation", "supersession", "open"):
                if claim in roles and caveat in roles:
                    pair = [roles[claim], roles[caveat]]
                    if pair not in pairs:
                        pairs.append(pair)
    eligible = sorted(
        (r for r in rows if is_eligible(r, observed_on)),
        key=lambda r: r["recorded_on"] or "", reverse=True,
    )
    # Keep date order within a revision. An unrelated, newer record must not outrank the best hit.
    eligible.sort(key=lambda row: ranks[row["evidence_key"].partition(":")[0]])
    targets = []
    for role in ("mechanism", "reason", "limitation", "supersession", "implementation_report",
                 "choice", "open", "workaround"):
        match = next((r for r in eligible if role in r["signals"]
                      and ranks[r["evidence_key"].partition(":")[0]] < 3), None)
        if match and match["evidence_key"] not in targets:
            targets.append(match["evidence_key"])
    return {
        "read_first": targets[:4],
        "compare_before_concluding": pairs[:3],
        "guidance": (
            "Use knowledge_read on read_first with window 2. Compare flagged passages for the same subject "
            "and effective date. These are possible tensions, not confirmed conflicts. Explain the causal "
            "sequence, separate current and historical evidence and explicitly label unsupported claims."
        ),
    }
