"""Bounded second-pass retrieval for decision questions. Never recurse on source text."""

from __future__ import annotations

import re
from dataclasses import replace

from ..ledger.errors import EvidenceLedgerError
from .issue_keys import issue_keys, issue_rank
from .scoped import scoped_evidence

# Normalise common engineering vocabulary independently of the source or workspace.
_TERMS = {
    "änderung": "change", "änderungen": "changes", "datenbank": "db", "database": "db",
    "datenbankänderung": "db change", "datenbankänderungen": "db changes",
    "laufzeit": "runtime", "sperre": "lock", "sperren": "locks", "prüfung": "check",
    "vorfall": "incident", "ursache": "cause", "fehler": "error", "begründung": "reason",
    "entscheidung": "decision", "abhängigkeit": "dependency", "speicher": "memory",
    "speicherlimit": "memory limit", "grenze": "limit", "erhöhung": "increase",
    "zugriff": "access", "berechtigungen": "permissions", "ausfall": "outage",
    "konfiguration": "configuration", "bereitstellung": "deployment", "abfrage": "query",
    "zurücksetzen": "rollback", "verzögerung": "delay", "anfrage": "request",
}
_NOISE = set("a an the for of in on why how is was to and or der die das für mit und oder warum wieso wie ist "
             "bei von".split())
_INTENT = set("why warum wieso reason cause decision rationale workaround incident rollback failure change changes "
              "migration deployment release problem error outage fix alternative requirement proposal".split())


def reformulate(query, workspace):
    if len(query) > 500 or issue_keys(query) or any(c in query for c in '/"='):
        return None
    words = re.findall(r"\w+", query.casefold())
    if len(words) < 3:
        return None
    skip = _NOISE.union(workspace.casefold().split())
    terms = list(dict.fromkeys(
        term for word in words if word not in skip for term in _TERMS.get(word, word).split()
    ))
    if not _INTENT.intersection(words) and not _INTENT.intersection(terms) and not _TERMS.keys() & set(words):
        return None
    # Keep the subject and remove generic intent words when the first pass was already in English.
    if terms == words:
        terms = [t for t in terms if t not in {"why", "reason", "cause", "incident", "problem", "decision"}]
    variant = " ".join(terms[:8])
    return variant if len(terms) >= 2 and variant != " ".join(words) else None


async def supplement(db, *, runtime, scope, result, products, version):
    if result.limit < 2 or not (variant := reformulate(result.query_text, scope.primary_name)):
        return result, None
    try:
        extra = await scoped_evidence(
            db, runtime=runtime, scope=scope, query_text=variant,
            limit=min(result.limit, 5), products=products, version=version,
        )
    except EvidenceLedgerError:
        return result, {"variant": "unavailable"}
    original = list(result.evidence)
    seen = {x.hit.evidence.evidence_key for x in original[:1]}
    additions = []
    for item in extra.evidence:
        key = item.hit.evidence.evidence_key
        if key not in seen:
            seen.add(key)
            additions.append(item)
        if len(additions) >= min(2, result.limit - 1):
            break
    merged = original[:1] + additions + [x for x in original[1:] if x.hit.evidence.evidence_key not in seen]
    return replace(result, evidence=tuple(merged[:result.limit])), {
        "variant": "searched", "variant_hits": [x.hit.evidence.evidence_key for x in additions],
        "partial": any(state != "ok" for modes in extra.workspace_states.values() for state in modes.values()),
    }


async def follow_reference(db, *, scope, runtime, passages, titles, products, version):
    candidates = []
    for key, text in passages.items():
        owner, title = titles[key]
        own = issue_keys(title.partition(":")[0])
        if not own:
            continue
        for line in text.splitlines():
            for ref in issue_keys(line):
                if ref not in own:
                    causal = re.search(
                        r"\b(cause[ds]?|prevent|recurrence|due to|see|related|siehe|aufgrund|wegen)\b", line, re.I
                    )
                    candidates.append((not causal, key, owner, ref))
    if not candidates:
        return None
    _, key, owner, ref = min(candidates, key=lambda item: item[0])
    try:
        matches = await scoped_evidence(db, scope=scope, runtime=runtime, query_text=ref,
                                        limit=4, products=products, version=version)
    except EvidenceLedgerError:
        return {"state": "unverified", "from_key": key}
    for item in matches.evidence:
        if item.workspace_id == owner and issue_rank(item.hit, (ref,))[0] == 0:
            return {"state": "original_found", "from_key": key, "evidence_key": item.hit.evidence.evidence_key}
    return {"state": "unverified", "from_key": key}
