"""Join already authorized decision evidence to a specific code location without inferring cause."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from .consolidation import eligible

__all__ = ["anchor_for", "decision_report"]


def anchor_for(node: Mapping[str, Any], history: Mapping[str, Any], *, title: str, text: str) -> dict | None:
    """Use exact identifiers only. A ticket cited in another source is a lead, not the original."""
    path = node.get("path") or ""
    symbol = node.get("name") if node.get("node_type") != "file" else None
    body = title + "\n" + text
    path_hit = bool(path and re.search(r"(?<![\w./-])" + re.escape(path) + r"(?![\w./-])", body))
    symbol_hit = bool(symbol and re.search(r"(?<!\w)" + re.escape(symbol) + r"(?!\w)", body))
    for commit in history.get("commits", []):
        for ref in commit["references"]:
            if ref.startswith("#"):
                continue  # local issue numbers collide across repositories
            if re.match(r"^\s*(?:#+\s*|\[)?" + re.escape(ref) + r"(?![\w-])", title, re.I):
                return {
                    "kind": "commit_ticket",
                    "reference": ref,
                    "commit": commit["commit"],
                    "commit_date": commit["date"],
                    "basis": commit["basis"],
                    "symbol_mentioned": symbol_hit,
                    "path_mentioned": path_hit,
                }
    if path_hit and (not symbol or symbol_hit):
        return {"kind": "path_and_symbol" if symbol else "file_path", "path": path}
    return None


def decision_report(context: dict | None, anchors: dict, *, observed_on, limits: list[str]) -> dict:
    """Keep the evidence for every record separate, including historical qualifications."""
    base = {
        "coverage": {"complete": False, "limits": list(dict.fromkeys(limits))},
        "guidance": "Verify each evidence_key with knowledge_read. A file change or ticket link alone cannot prove "
        "why a symbol was introduced. Keep historical, undated and withdrawn statements separate.",
        "records": [],
        "status": "no_linked_evidence",
    }
    if not anchors:
        return base
    context = context or {}
    assessment = context.get("assessment", {})
    base.update(status="no_rationale_found", possible_withdrawal_keys=assessment.get("possible_withdrawal_keys", []))
    chains = {c["revision_id"]: c for c in assessment.get("chains", [])}
    for rev, anchor in anchors.items():
        chain = chains.get(rev, {})
        records = []
        for row in context.get("signals", []):
            if row["evidence_key"].partition(":")[0] != rev:
                continue
            role = "context"
            if not eligible(row, observed_on):
                role = "outside_interval"
            elif "supersession" in row["signals"]:
                role = "withdrawal"
            elif "reason" in row["signals"]:
                role = "reason_candidate"
                base["status"] = "rationale_candidates"
            records.append({**row, "role": role})
        base["records"].append(
            {
                **anchor,
                "validity_state": chain.get("validity_state", "not_assessed"),
                "qualifications": chain.get("reasons", []),
                "signals": records,
            }
        )
    if context.get("truncated"):
        base["coverage"]["limits"].append("signal_limit")
    return base
