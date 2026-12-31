"""Call resolution of the native code graph: same-name targets, import hints and false positives."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from app.services.code_intelligence.graph_extractor import build_native_code_graph_payload

LANGUAGES = {".py": "python", ".ts": "typescript", ".js": "javascript", ".java": "java"}
HELPER = "def helper():\n    return 1\n"


def _payload(root: Path, files: dict[str, str]) -> dict[str, Any]:
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")
    items = [{"path": path, "language": LANGUAGES[Path(path).suffix]} for path in files]
    return build_native_code_graph_payload(repo_root=root, snapshot={"files": items})


def _calls(payload: dict[str, Any], label: str) -> list[tuple[str, str, str]]:
    nodes = {node["id"]: node for node in payload["nodes"]}
    return [
        (nodes[edge["target"]]["path"], nodes[edge["target"]]["qualified_name"], edge["confidence"])
        for edge in payload["edges"]
        if edge["kind"] == "calls" and edge["label"] == label
    ]


def _reasons(payload: dict[str, Any], label: str) -> list[str]:
    return [
        item["unresolved_reason"]
        for item in payload["unresolved_references"]
        if item["reference_kind"] == "call" and item["symbol_text"] == label
    ]


@pytest.mark.parametrize(
    "caller",
    [
        "from pkg.a import helper\ndef run():\n    return helper()\n",
        "from pkg.a import helper as chosen\ndef run():\n    return chosen()\n",
        "from .a import helper\ndef run():\n    return helper()\n",
        "from . import a\ndef run():\n    return a.helper()\n",
        "import pkg.a\ndef run():\n    return pkg.a.helper()\n",
        "import pkg.a as chosen\ndef run():\n    return chosen.helper()\n",
        "def run():\n    from pkg.a import helper\n    return helper()\n",
        "from pkg import helper\ndef run():\n    return helper()\n",
        "from pkg.a import *\ndef run():\n    return helper()\n",
    ],
)
def test_python_import_selects_one_of_several_same_name_functions(tmp_path: Path, caller: str) -> None:
    payload = _payload(
        tmp_path,
        {"pkg/__init__.py": "from .a import helper\n", "pkg/a.py": HELPER, "pkg/b.py": HELPER, "pkg/run.py": caller},
    )
    targets = _calls(payload, "helper") + _calls(payload, "chosen")
    assert targets == [("pkg/a.py", "helper", "EXTRACTED")]


@pytest.mark.parametrize(
    "caller",
    [
        "def run():\n    return helper()\n",
        "def run(helper):\n    return helper()\n",
        "from pkg.a import helper\ndef run(helper):\n    return helper()\n",
        "try:\n    from pkg.a import helper\nexcept ImportError:\n    from pkg.b import helper\n"
        "def run():\n    return helper()\n",
        "from vendor_sdk import helper\ndef run():\n    return helper()\n",
        "def run(item):\n    return item.helper()\n",
    ],
)
def test_python_uncertain_same_name_call_stays_unresolved(tmp_path: Path, caller: str) -> None:
    payload = _payload(tmp_path, {"pkg/__init__.py": "", "pkg/a.py": HELPER, "pkg/b.py": HELPER, "pkg/run.py": caller})
    assert _calls(payload, "helper") == []
    assert _reasons(payload, "helper") == ["ambiguous_call_target"]


@pytest.mark.parametrize(
    "caller",
    [
        "from vendor_sdk import helper\ndef run():\n    return helper()\n",
        "import vendor_sdk\ndef run():\n    return vendor_sdk.helper()\n",
        "def run(helper):\n    return helper()\n",
        "from pkg import a\ndef run(item):\n    return item.helper()\n",
    ],
)
def test_python_unique_name_is_not_enough_evidence(tmp_path: Path, caller: str) -> None:
    payload = _payload(tmp_path, {"pkg/__init__.py": "", "pkg/a.py": HELPER, "pkg/run.py": caller})
    assert _calls(payload, "helper") == []
    assert _reasons(payload, "helper") == ["unproven_call_target"]


def test_python_receiver_and_base_class_select_the_method(tmp_path: Path) -> None:
    payload = _payload(
        tmp_path,
        {
            "base.py": "class Base:\n    def load(self):\n        return 1\n",
            "other.py": "class Other:\n    def load(self):\n        return 2\n    def save(self):\n        return 3\n",
            "child.py": "from base import Base\nclass Child(Base):\n    def save(self):\n        return self.load()\n"
            "    def run(self):\n        return self.save()\n",
        },
    )
    assert _calls(payload, "load") == [("base.py", "Base.load", "EXTRACTED")]
    assert _calls(payload, "save") == [("child.py", "Child.save", "EXTRACTED")]


def test_python_unknown_receiver_needs_a_unique_imported_method(tmp_path: Path) -> None:
    files = {
        "service.py": "class Service:\n    def submit_order(self):\n        return 1\n"
        "    def get(self):\n        return 2\n",
        "run.py": "from service import Service\n"
        "def run(item: Service, options):\n    options.get('x')\n    return item.submit_order()\n",
        "stranger.py": "def run(item):\n    return item.submit_order()\n",
    }
    payload = _payload(tmp_path, files)
    assert _calls(payload, "submit_order") == [("service.py", "Service.submit_order", "INFERRED")]
    assert _reasons(payload, "submit_order") == ["unproven_call_target"]
    assert _calls(payload, "get") == []


def test_python_source_root_of_the_caller_selects_the_module(tmp_path: Path) -> None:
    files = {f"{root}/app/util.py": HELPER for root in ("one", "two")}
    caller = "from app.util import helper\ndef run():\n    return helper()\n"
    payload = _payload(tmp_path, {**files, "one/tests/check.py": caller, "tools/check.py": caller})
    assert _calls(payload, "helper") == [("one/app/util.py", "helper", "EXTRACTED")]
    assert _reasons(payload, "helper") == ["ambiguous_call_target"]


SCRIPT_HELPER = "export function helper() { return 1; }\n"


@pytest.mark.parametrize(
    "caller",
    [
        "import { helper } from './a';\nexport const run = () => helper();\n",
        "import { helper as chosen } from './a';\nexport const run = () => chosen();\n",
        "import * as api from './a';\nexport const run = () => api.helper();\n",
        "import { helper } from './index';\nexport const run = () => helper();\n",
        "import { helper } from '@/a';\nexport const run = () => helper();\n",
        "const { helper } = require('./a');\nconst run = () => helper();\n",
    ],
)
def test_script_import_selects_one_of_several_same_name_functions(tmp_path: Path, caller: str) -> None:
    payload = _payload(
        tmp_path,
        {
            "src/a.ts": SCRIPT_HELPER,
            "src/b.ts": SCRIPT_HELPER,
            "src/index.ts": "export { helper } from './a';\n",
            "src/run.ts": caller,
        },
    )
    targets = _calls(payload, "helper") + _calls(payload, "chosen")
    assert targets == [("src/a.ts", "helper", "EXTRACTED")]


@pytest.mark.parametrize(
    "body",
    ["() => helper()", "(helper) => helper()", "(item) => item.helper()", "() => vendorHelper()"],
)
def test_script_call_without_import_evidence_stays_unresolved(tmp_path: Path, body: str) -> None:
    caller = f"import {{ helper as vendorHelper }} from 'vendor-sdk';\nexport const run = {body};\n"
    payload = _payload(tmp_path, {"src/a.ts": SCRIPT_HELPER, "src/run.ts": caller})
    assert [edge for edge in payload["edges"] if edge["kind"] == "calls"] == []


def test_script_declarations_comments_and_strings_are_not_calls(tmp_path: Path) -> None:
    text = SCRIPT_HELPER + "function run() { return 'helper()'; /* helper() */ } // helper()\n"
    payload = _payload(tmp_path, {"src/a.ts": text})
    assert [edge for edge in payload["edges"] if edge["kind"] == "calls"] == []


def _java_store(package: str) -> str:
    return f"package {package};\npublic class Store {{\n  public static int load() {{\n    return 1;\n  }}\n}}\n"


@pytest.mark.parametrize(
    ("header", "call"),
    [
        ("import one.Store;", "Store.load()"),
        ("import static one.Store.load;", "load()"),
        ("import one.Store;", "store.load()"),
        ("", "one.Store.load()"),
    ],
)
def test_java_import_and_qualifier_select_the_method(tmp_path: Path, header: str, call: str) -> None:
    field = "  private Store store;\n" if call.startswith("store") else ""
    caller = f"package app;\n{header}\nclass Run {{\n{field}  int run() {{\n    return {call};\n  }}\n}}\n"
    files = {"one/Store.java": _java_store("one"), "two/Store.java": _java_store("two"), "app/Run.java": caller}
    assert _calls(_payload(tmp_path, files), "load") == [("one/Store.java", "Store.load", "EXTRACTED")]


def test_java_ambiguous_receiver_and_declarations_add_no_edge(tmp_path: Path) -> None:
    caller = "package app;\nclass Run {\n  int run(Object store) {\n    return store.load();\n  }\n}\n"
    files = {"one/Store.java": _java_store("one"), "two/Store.java": _java_store("two"), "app/Run.java": caller}
    payload = _payload(tmp_path, files)
    assert [edge for edge in payload["edges"] if edge["kind"] == "calls"] == []
    assert _reasons(payload, "load") == ["ambiguous_call_target"]
