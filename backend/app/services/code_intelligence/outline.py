"""Outline and tree-sitter helpers for code intelligence."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.services.code_intelligence.process import _run_command
from app.services.code_intelligence.storage_capabilities import _find_binary
from app.services.code_intelligence.storage_runtime import _truncate
from app.services.process_output_redaction import redact_process_output


def _outline_from_symbols(*, symbols: list[dict[str, Any]], file_path: str) -> list[dict[str, Any]]:
    file_symbols = [item for item in symbols if str(item.get("path") or "") == file_path]
    return [
        {
            "name": str(item.get("name") or ""),
            "kind": str(item.get("kind") or "symbol"),
            "line": int(item.get("line") or 1),
            "end_line": int(item.get("line") or 1),
            "language": str(item.get("language") or ""),
            "signature": str(item.get("signature") or ""),
            "backend": "regex",
        }
        for item in sorted(file_symbols, key=lambda row: (int(row.get("line") or 1), str(row.get("name") or "")))
    ]


async def _tree_sitter_outline(file_path: Path) -> dict[str, Any] | None:
    binary = _find_binary("tree-sitter")
    if not binary:
        return None
    result = await _run_command([binary, "parse", str(file_path)], cwd=file_path.parent, timeout_sec=60)
    if result["exit_code"] != 0:
        # Parser stderr is diagnostics only: closed code and exit status.
        return {
            "backend": "tree-sitter",
            "status": "error",
            "raw_tree": "",
            "error_code": "tree_sitter_parse_failed",
            "exit_code": result["exit_code"],
        }
    # The parse tree is the outline result the agent reads: kept, through the redactor.
    return {
        "backend": "tree-sitter",
        "status": "ready",
        "raw_tree": _truncate(redact_process_output(result["stdout"]), max_chars=4000),
    }
