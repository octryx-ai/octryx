"""Builds the code map of a folder: lists and hashes its files, lets each language adapter parse the files it claims
(reusing an unchanged file's facts from a previous map) and link them, and merges what the adapters return."""

from __future__ import annotations

import json
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any

from . import files, registry, schema
from .adapter import IMPORT_FILE, SECTIONS, Adapter, LinkContext, cache_key, coverage_hook

READ_WORKERS = 8  # reading and hashing release the GIL; map() keeps the listing's order
OK = "ok"


def _cache(previous: dict[str, Any] | None, adapter: Adapter) -> dict[str, dict[str, Any]]:
    if not isinstance(previous, dict) or previous.get("version") != schema.MAP_VERSION:
        return {}
    facts = previous.get("facts", {}).get(cache_key(adapter))
    if not isinstance(facts, dict):
        return {}
    found = {record["path"]: {"sha256": record["sha256"], "parse": record["parse"], "symbols": [], "imports": [],
                              "facts": facts.get(record["path"], {})}
             for record in previous.get("files", []) if record.get("adapter") == adapter.name and record.get("parse")}
    for record in previous.get("symbols", []):
        if record["path"] in found:
            found[record["path"]]["symbols"].append(record)
    for record in previous.get("imports", []):
        if record[IMPORT_FILE] in found:
            found[record[IMPORT_FILE]]["imports"].append(record)
    return found


def _parse(adapter: Adapter, record: dict[str, Any], data: bytes, cache: dict[str, dict[str, Any]]) -> dict[str, Any]:
    path = record["path"]
    old = cache.get(path)
    if old and old["sha256"] == record["sha256"]:
        if old["parse"] != OK:
            return {"parse": old["parse"]}
        return {**adapter.restore(path, old["facts"], old["symbols"], old["imports"]), "parse": OK}
    if record["size"] > schema.MAX_PARSE_BYTES:
        return {"parse": "too_large"}
    return adapter.parse(path, data)


def _claimed(records: list[tuple[dict[str, Any], bytes]],
             adapters: Sequence[Adapter]) -> dict[str, list[tuple[dict[str, Any], bytes]]]:
    claimed: dict[str, list[tuple[dict[str, Any], bytes]]] = {adapter.name: [] for adapter in adapters}
    for record, data in records:
        adapter = next((item for item in adapters if item.matches(record["path"])), None)
        record["role"] = files.role(record, data, adapter.is_test(record["path"]) if adapter else None)
        if adapter is not None:
            record["adapter"], record["language"] = adapter.name, adapter.language
            claimed[adapter.name].append((record, data))
    return claimed


def _linked(adapter: Adapter, parsed: dict[str, dict[str, Any]], context: LinkContext) -> dict[str, list]:
    sections = adapter.link(parsed, context)
    unknown = set(sections) - set(SECTIONS)
    if unknown:
        raise ValueError(f"adapter {adapter.name} returned sections the map does not have: {sorted(unknown)}")
    return sections


# Reading the report file is generic; its format belongs to the adapter whose coverage hook reads it.
def _report(coverage: dict[str, Any] | str | Path | None) -> dict[str, Any]:
    if coverage is None or isinstance(coverage, dict):
        return coverage or {}
    try:
        data = json.loads(Path(coverage).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def build_map(root: str | Path, *, previous: dict[str, Any] | None = None, coverage: Any = None,
              adapters: Sequence[Adapter] | None = None) -> dict[str, Any]:
    base = Path(root)
    chosen = tuple(registry.ADAPTERS if adapters is None else adapters)
    listed, mode = files.list_files(base)
    kept, left_out = listed[:schema.MAX_FILES], listed[schema.MAX_FILES:]
    with ThreadPoolExecutor(max_workers=READ_WORKERS) as pool:
        records = [found for found in pool.map(partial(files.describe, base), kept) if found]
    claimed = _claimed(records, chosen)
    context = LinkContext(root_name=base.resolve().name)
    sections: dict[str, list] = {key: [] for key in SECTIONS}
    symbols: list[dict[str, Any]] = []
    facts: dict[str, dict[str, Any]] = {}
    report = _report(coverage)
    for adapter in chosen:
        cache = _cache(previous, adapter)
        parsed = {}
        for record, data in claimed[adapter.name]:
            parsed[record["path"]] = _parse(adapter, record, data, cache)
            record["parse"] = parsed[record["path"]]["parse"]
        for key, items in _linked(adapter, parsed, context).items():
            sections[key] += items
        symbols += [record for item in parsed.values() for record in item.get("symbols", [])]
        if parsed:
            facts[cache_key(adapter)] = {path: item["facts"] for path, item in parsed.items() if item.get("facts")}
        hook = coverage_hook(adapter)
        if report and hook is not None:
            sections["test_edges"] += hook(report, base, [record for item in parsed.values()
                                                          for record in item.get("symbols", [])],
                                           {record["path"] for record, _data in claimed[adapter.name]
                                            if record["role"] == "test"})
    code_map: dict[str, Any] = {
        "version": schema.MAP_VERSION, "schema_version": schema.MAP_VERSION,
        "fingerprint": files.fingerprint(base, mode, {record["path"]: record["sha256"] for record, _data in records}),
        "listing": mode, "cut": bool(left_out), "files": [record for record, _data in records], "symbols": symbols,
        **sections, "facts": facts}
    if left_out:
        code_map["left_out"] = {"files": len(left_out), "first": left_out[0],
                                "rule": f"files after the first {schema.MAX_FILES} in path order"}
    return schema.canonical(code_map)


__all__ = ["build_map"]
