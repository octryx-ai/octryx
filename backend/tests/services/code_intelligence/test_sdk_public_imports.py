"""The host builds on public Code Intelligence SDK names only."""

import ast
from pathlib import Path

import app


def test_host_imports_no_private_sdk_names():
    private = []
    for path in Path(app.__file__).parent.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "octryx_code_intelligence" not in text:
            continue
        for node in ast.walk(ast.parse(text)):
            if not isinstance(node, ast.ImportFrom) or not (node.module or "").startswith("octryx_code_intelligence"):
                continue
            names = [*node.module.split("."), *(alias.name for alias in node.names)]
            private += [f"{path.name}:{node.lineno}:{name}" for name in names if name.startswith("_")]
    assert private == []
