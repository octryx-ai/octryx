"""Plugin authors keep the documented host import path; the host itself takes the contracts from the SDK."""

import ast
import html
import importlib
import re
from pathlib import Path

import app

APP = Path(app.__file__).parent
COMPATIBILITY = "app.plugins.core.base"
CONTRACTS = {"BasePlugin", "ChannelPlugin", "PluginMetadata", "PluginToolDefinition"}


def _base_importers() -> set[str]:
    found = set()
    for path in APP.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        if not any(name in source for name in CONTRACTS):
            continue
        package = ["app", *path.relative_to(APP).parent.parts]
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ImportFrom):
                parent = package[: len(package) - node.level + 1] if node.level else []
                if ".".join([*parent, node.module or ""]) == COMPATIBILITY:
                    found.add(path.relative_to(APP).as_posix())
    return found


def test_only_the_public_package_goes_through_the_compatibility_path():
    assert _base_importers() == {"plugins/core/__init__.py"}


def test_every_public_host_path_still_names_the_sdk_contracts():
    sdk = importlib.import_module("octryx_plugins")
    for path in (COMPATIBILITY, "app.plugins.core", "app.plugins"):
        module = importlib.import_module(path)
        assert all(getattr(module, name) is getattr(sdk, name) for name in CONTRACTS)


def test_the_services_keep_no_copy_of_the_sdk_modules():
    copies = [name for name in ("manifest", "events_version") if (APP / f"services/plugins/{name}.py").exists()]
    assert copies == []


def test_the_documented_example_offers_its_tool():
    page = (APP / "web/templates/plugins.html").read_text(encoding="utf-8")
    example = html.unescape(re.search(r"# In __init__\.py:\n(.*?)</code>", page, re.DOTALL).group(1))
    namespace: dict = {}
    exec(compile(example, "plugins.html", "exec"), namespace)
    [tool] = namespace["MyPlugin"]().get_tools()
    assert tool.risk
