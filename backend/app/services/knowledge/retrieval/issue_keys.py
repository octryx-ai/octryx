"""Prefer exact ticket keys inside already authorized workspace results."""

from heapq import merge

from ..adapters.provider_hooks import record_providers


def _matchers():
    return (module for module in record_providers().values() if hasattr(module, "issue_pattern"))


def issue_keys(text):
    matches = (module.issue_pattern.finditer(text) for module in _matchers())
    keys = {}
    for match in merge(*matches, key=lambda m: m.start()):
        keys[match.group().upper()] = None
        if len(keys) == 3:
            break
    return tuple(keys)


def title_rank(text, keys):
    prefix = text[:64].lstrip("# ").partition(":")[0].upper()
    return keys.index(prefix) if prefix in keys else len(keys)


def issue_rank(item, keys):
    hit = item.evidence
    rank = title_rank(hit.source_title, keys)
    if rank < len(keys):
        key = keys[rank]
        url = (hit.source_url or "").rstrip("/")
        if any(m.issue_pattern.fullmatch(key) and m.matches_issue(key, url) for m in _matchers()):
            return rank, hit.span_ordinal != 1
    return len(keys), True
