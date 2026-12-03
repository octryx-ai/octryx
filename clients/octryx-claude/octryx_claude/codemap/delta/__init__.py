"""The map delta: deterministic review facts from a base map and a changed map (guards, callers, tests), never
rebuilt from source; each fact kind is capped and a cut says so."""

from __future__ import annotations

import json
from collections import defaultdict
from typing import Any

from .. import schema
from ..schema import dump
from .routes import route_facts, route_id
from .symbols import base_test_id, caller_facts, changed_symbols, files_changed, test_facts, unparsed_files

MAX_FACTS_PER_KIND = 200


def _cap(facts: list[dict[str, Any]], limit: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_kind: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fact in facts:
        by_kind[fact["kind"]].append(schema.canonical(fact))
    kept, cut = [], []
    for kind, items in sorted(by_kind.items()):
        unique = sorted({json.dumps(item, sort_keys=True): item for item in items}.items())
        kept += [item for _text, item in unique[:limit]]
        if len(unique) > limit:
            cut.append({"kind": kind, "total": len(unique), "kept": limit,
                        "rule": f"the first {limit} {kind} facts in canonical order"})
    return kept, cut


def delta(base_map: dict[str, Any], changed_map: dict[str, Any], *, changed_files: list[str] | None = None,
          ran_tests: list[str] | None = None, max_facts_per_kind: int = MAX_FACTS_PER_KIND) -> dict[str, Any]:
    version = changed_map.get("schema_version")
    if base_map.get("schema_version") != version:
        raise ValueError(f"map schema versions differ: {base_map.get('schema_version')} and {version}")
    changed = set(changed_files) if changed_files is not None else files_changed(base_map, changed_map)
    subjects = changed_symbols(base_map, changed_map)
    facts = route_facts(base_map, changed_map) + caller_facts(base_map, changed_map, changed) + \
        test_facts(changed_map, subjects, ran_tests) + \
        [{"kind": "file_not_parsed", "path": path, "parse": state}
         for path, state in sorted(unparsed_files(base_map, changed_map).items())]
    kept, cut = _cap(facts, max_facts_per_kind)
    return schema.canonical({"schema_version": version, "facts": kept, "cut": cut,
                             "inputs_cut": bool(base_map.get("cut") or changed_map.get("cut"))})


__all__ = ["MAX_FACTS_PER_KIND", "base_test_id", "delta", "dump", "route_id"]
