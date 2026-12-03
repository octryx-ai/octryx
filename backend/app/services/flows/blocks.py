"""What a flow is made of in the editor: a straight line of blocks, each a registered kind with its fields and the
step it becomes. The compiler adds Start, Done and Stopped; a failed step or a declined approval stops the flow."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException

BLOCKS_KEY = "blocks"  # the editor's own copy of the line, kept in the definition next to the nodes it compiles to
MAX_BLOCKS = 12
_ID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
_RESERVED = frozenset({"start", "done", "stopped"})
CONFIRMATION = "user_confirmation"


@dataclass(frozen=True, slots=True)
class BlockField:
    name: str
    label: str
    kind: str  # "text", "choice" (options from options_path) or "query" (the source contract's query)
    options_path: str = ""
    required: bool = True


@dataclass(frozen=True, slots=True)
class BlockSpec:
    kind: str
    title: str
    fields: tuple[BlockField, ...]
    step: Callable[[dict[str, Any]], dict[str, Any]]  # the block's values -> the node's "type", "label", "config"
    consumes: tuple[str, ...] = ()
    # At least one of these must be made before the block (a brief writes from read items, from trends, or both).
    consumes_any: tuple[str, ...] = ()
    produces: tuple[str, ...] = ()
    max_count: int | None = None
    check: Callable[[dict[str, Any]], str | None] | None = None  # the values' own rule; answers what is wrong
    # A node this kind would have made -> its values, so a flow made before the editor existed opens in it.
    read: Callable[[dict[str, Any]], dict[str, Any] | None] | None = None

    def view(self) -> dict[str, Any]:
        return {"kind": self.kind, "title": self.title, "max_count": self.max_count, "consumes": list(self.consumes),
                "consumes_any": list(self.consumes_any), "produces": list(self.produces),
                "fields": [{"name": item.name, "label": item.label, "kind": item.kind, "required": item.required,
                            **({"options_path": item.options_path} if item.options_path else {})}
                           for item in self.fields]}


_BLOCKS: dict[str, BlockSpec] = {}
_BUILTIN_LOADED: list[bool] = []


def _registry() -> dict[str, BlockSpec]:
    # The built-in blocks register on first use, so importing the flows package never pulls in the run engine; a
    # first load that failed is tried again on the next use instead of leaving the editor without blocks.
    if not _BUILTIN_LOADED:
        from .builtin_blocks import register_builtin_blocks

        register_builtin_blocks()
        _BUILTIN_LOADED.append(True)
    return _BLOCKS


def register_block(spec: BlockSpec) -> None:
    _BLOCKS[spec.kind] = spec


def unregister_block(kind: str) -> None:
    _BLOCKS.pop(kind, None)


def block_specs() -> list[BlockSpec]:
    return list(_registry().values())


def refusal(message: str, *, index: int | None = None) -> HTTPException:
    return HTTPException(status_code=422, detail={"code": "flow_blocks_invalid", "message": message,
                                                  **({"block": index} if index is not None else {})})


def _values(spec: BlockSpec, raw: dict[str, Any], index: int) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for item in spec.fields:
        value = raw.get(item.name)
        if item.kind == "query":
            value = dict(value or {}) if isinstance(value, dict) or value is None else None
            if value is None:
                raise refusal(f"Block {index + 1}: {item.label} is a set of query fields.", index=index)
        elif value is not None and not isinstance(value, str):
            raise refusal(f"Block {index + 1}: {item.label} is text.", index=index)
        elif item.required and not str(value or "").strip():
            raise refusal(f"Block {index + 1} ({spec.title}): fill in {item.label}.", index=index)
        values[item.name] = value.strip()[:2000] if isinstance(value, str) else value
    return values


def _makers(names: Any) -> str:
    # The refusal names the blocks a person can add, not the internal name of what they make.
    titles = [spec.title for spec in _registry().values() if set(spec.produces) & set(names)]
    return " or ".join(f"'{title}'" for title in titles) or "a block that makes " + ", ".join(names)


def _normalized(blocks: Any, *, checked: bool = True) -> list[dict[str, Any]]:
    if not isinstance(blocks, list) or not 1 <= len(blocks) <= MAX_BLOCKS:
        raise refusal(f"A flow has 1 to {MAX_BLOCKS} blocks.")
    seen_ids: set[str] = set()
    counts: dict[str, int] = {}
    available: set[str] = set()
    line = []
    for index, raw in enumerate(blocks):
        spec = _registry().get(str(dict(raw or {}).get("kind") or "")) if isinstance(raw, dict) else None
        if spec is None:
            raise refusal(f"Block {index + 1} is not a kind of block this editor has.", index=index)
        counts[spec.kind] = counts.get(spec.kind, 0) + 1
        if spec.max_count is not None and counts[spec.kind] > spec.max_count:
            raise refusal(f"A flow has at most {spec.max_count} '{spec.title}' block(s).", index=index)
        if missing := [name for name in spec.consumes if name not in available]:
            raise refusal(f"'{spec.title}' needs {_makers(missing[:1])} before it.", index=index)
        if spec.consumes_any and not available & set(spec.consumes_any):
            raise refusal(f"'{spec.title}' needs {_makers(spec.consumes_any)} before it.", index=index)
        block_id = str(raw.get("id") or f"{spec.kind}_{counts[spec.kind]}")
        if not _ID.match(block_id) or block_id in seen_ids or block_id in _RESERVED:
            raise refusal(f"Block {index + 1} needs its own id (a-z, 0-9, _).", index=index)
        seen_ids.add(block_id)
        available.update(spec.produces)
        values = _values(spec, raw, index)
        if checked and spec.check is not None and (problem := spec.check(values)):
            raise refusal(f"Block {index + 1} ({spec.title}): {problem}", index=index)
        line.append({"id": block_id, "kind": spec.kind, **values})
    return line


def compile_blocks(blocks: Any, *, checked: bool = True) -> dict[str, Any]:
    line = _normalized(blocks, checked=checked)
    nodes: list[dict[str, Any]] = [{"id": "start", "type": "start", "label": "Start"}]
    nodes += [{"id": block["id"], **_BLOCKS[block["kind"]].step(block)} for block in line]
    edges: list[dict[str, Any]] = [{"id": "e_start", "source_node_id": "start", "target_node_id": line[0]["id"]}]
    for index, block in enumerate(line):
        following = line[index + 1]["id"] if index + 1 < len(line) else "done"
        if nodes[index + 1]["type"] == CONFIRMATION:
            edges += [{"id": f"e_{block['id']}_{when}", "source_node_id": block["id"],
                       "target_node_id": following if when == "confirmed" else "stopped", "when": when}
                      for when in ("confirmed", "changed", "stopped")]
        else:
            edges += [{"id": f"e_{block['id']}_ok", "source_node_id": block["id"], "target_node_id": following,
                       "when": "succeeded"},
                      {"id": f"e_{block['id']}_failed", "source_node_id": block["id"], "target_node_id": "stopped",
                       "when": "failed"}]
    nodes += [{"id": "done", "type": "outcome", "label": "Done", "config": {"outcome": "done"}},
              {"id": "stopped", "type": "outcome", "label": "Stopped", "config": {"outcome": "blocked"}}]
    return {"execution_kind": "phased", "nodes": nodes, "edges": edges, BLOCKS_KEY: line}


def _read_line(definition: dict[str, Any]) -> list[dict[str, Any]] | None:
    nodes = {str(node.get("id")): node for node in definition.get("nodes") or [] if isinstance(node, dict)}
    onward = {str(edge.get("source_node_id")): str(edge.get("target_node_id")) for edge in definition.get("edges") or []
              if isinstance(edge, dict) and edge.get("when") in (None, "succeeded", "confirmed")}
    line, at = [], onward.get("start")
    while at and at != "done" and len(line) <= MAX_BLOCKS:
        node = nodes.get(at) or {}
        found = next(((spec.kind, values) for spec in _registry().values() if spec.read is not None
                      and (values := spec.read(node)) is not None), None)
        if found is None:
            return None
        line.append({"id": at, "kind": found[0], **found[1]})
        at = onward.get(at)
    return line


def blocks_of(definition: dict[str, Any] | None) -> list[dict[str, Any]] | None:
    # Only a definition its blocks still compile to opens in the editor; one changed elsewhere is not overwritten.
    # The shape alone decides: a value a block's check now refuses (a query its source no longer takes) still opens,
    # so it can be fixed there, while saving and publishing check it.
    line = dict(definition or {}).get(BLOCKS_KEY)
    if line is None and definition:
        line = _read_line(definition)
    try:
        compiled = compile_blocks(line, checked=False)
    except HTTPException:
        return None
    same = all(compiled[key] == dict(definition or {}).get(key) for key in ("nodes", "edges"))
    return compiled[BLOCKS_KEY] if same else None


__all__ = ["BLOCKS_KEY", "BlockField", "BlockSpec", "block_specs", "blocks_of", "compile_blocks", "refusal",
           "register_block", "unregister_block"]
