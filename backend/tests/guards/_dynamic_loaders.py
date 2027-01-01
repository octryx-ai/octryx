from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass

from tests.guards._import_graph import ModuleIndex, call_name, literal_import_targets, resolved_names

GETATTR = "module __getattr__"
COMPUTED_IMPORT = "computed import_module"
FILE_LOADER = "spec_from_file_location"
COMPUTED_DUNDER_IMPORT = "computed __import__"
PACKAGE_SCAN = "package scan"


def detected_sites(index: ModuleIndex) -> set[tuple[str, str]]:
    sites: set[tuple[str, str]] = set()
    for module in index.app_modules:
        tree = index.trees[module]
        names = resolved_names(index, module)
        if any(
            (isinstance(node, ast.FunctionDef) and node.name == "__getattr__")
            or (isinstance(node, ast.Assign)
                and any(isinstance(t, ast.Name) and t.id == "__getattr__" for t in node.targets))
            for node in tree.body
        ):
            sites.add((module, GETATTR))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = names.loader(node)
            if name == "import_module" and literal_import_targets(index, module, node) is None:
                sites.add((module, COMPUTED_IMPORT))
            elif name == "spec_from_file_location":
                sites.add((module, FILE_LOADER))
            elif name == "__import__" and literal_import_targets(index, module, node) is None:
                sites.add((module, COMPUTED_DUNDER_IMPORT))
            elif name in {"walk_packages", "iter_modules"}:
                sites.add((module, PACKAGE_SCAN))
    return sites


def _assigned_value(index: ModuleIndex, module: str, target: str, *, anywhere: bool = False) -> ast.expr:
    nodes = ast.walk(index.trees[module]) if anywhere else iter(index.trees[module].body)
    for node in nodes:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == target for t in node.targets):
            return node.value
        if isinstance(node, ast.AnnAssign) and getattr(node.target, "id", None) == target and node.value:
            return node.value
    raise LookupError(f"{module}: no assignment to {target}")


def constant(index: ModuleIndex, module: str, target: str, *, anywhere: bool = False):
    value = _assigned_value(index, module, target, anywhere=anywhere)
    if isinstance(value, ast.Call) and call_name(value) in {"frozenset", "set", "tuple", "list"} and value.args:
        value = value.args[0]
    return ast.literal_eval(value)


def _absolute(package: str, relative: str) -> str:
    level = len(relative) - len(relative.lstrip("."))
    base = package
    for _ in range(level - 1):
        base = base.rpartition(".")[0]
    return f"{base}.{relative.lstrip('.')}" if level else relative


def _submodules(module: str, table: str) -> Callable[[ModuleIndex], set[str]]:
    return lambda index: {f"{module}.{name}" for name in constant(index, module, table)}


def _table_values(module: str, *tables: str, relative_to: str | None = None,
                  prefix: str = "") -> Callable[[ModuleIndex], set[str]]:
    def targets(index: ModuleIndex) -> set[str]:
        values = {prefix + value for table in tables for value in constant(index, module, table).values()}
        return {_absolute(relative_to, value) if relative_to else value for value in values}

    return targets


def _nothing(index: ModuleIndex) -> set[str]:
    return set()


def _plugin_classes(index: ModuleIndex) -> set[str]:
    return {_absolute("app.plugins", row[1]) for row in constant(index, "app.plugins", "_to_register", anywhere=True)}


def _plugin_directory(index: ModuleIndex) -> set[str]:
    return {
        name for name in index.app_modules
        if name.rpartition(".")[0] == "app.plugins" and not name.rpartition(".")[2].startswith("_")
    }


def _provider_manifests(index: ModuleIndex) -> set[str]:
    return {name for name in index.app_modules if name.rpartition(".")[0] == "app.connector_packs"
            and name.rpartition(".")[2] != "settings"}


def _provider_targets(index: ModuleIndex) -> set[str]:
    targets = _provider_manifests(index)
    components = set()
    for module in index.app_modules:
        for call in ast.walk(index.trees[module]):
            if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name):
                continue
            # Follow the host adapter at its call sites, where the fallback is a literal.
            if module == "app.services" and call.func.id == "provider_modules" and call.args and isinstance(
                call.args[0], ast.Name
            ) and call.args[0].id == "component":
                continue
            if (call.func.id == "provider_modules" and len(call.args) == 1) or (
                call.func.id == "service_extensions" and len(call.args) == 2
            ):
                arg = call.args[-1]
                component = constant(index, module, arg.id) if isinstance(arg, ast.Name) else ast.literal_eval(arg)
                components.update(f"{name}.{component}" for name in targets)
            if call.func.id != "contributions" or len(call.args) != 2:
                continue
            root, kind = call.args
            package = index.package_of(module) if isinstance(root, ast.Name) and root.id == "__package__" else ast.literal_eval(root)
            suffix = ast.literal_eval(kind)
            components.update(f"{package}.{name.rsplit('.', 1)[1]}_{suffix}" for name in targets)
    for name in tuple(targets):
        for node in ast.walk(index.trees[name]):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "Extension":
                target = node.args[1] if len(node.args) > 1 else next(k.value for k in node.keywords if k.arg == "module")
                targets.add(f"{name}.{ast.literal_eval(target)}")
            if isinstance(node, ast.keyword) and node.arg in {
                "settings", "preset", "descriptor", "registration", "knowledge", "events", "connection_test",
                "admin_router", "work_router", "ledger_registration", "workflow_sources", "reporter",
                "scopes", "auth_fields", "validate_field", "validate_auth", "workflow_actions", "workspace_tool",
                "repository_host",
            }:
                targets.add(ast.literal_eval(node.value).partition(":")[0])
            if isinstance(node, ast.keyword) and node.arg in {"definitions", "poll", "governed_read"}:
                targets.add(ast.literal_eval(node.value)[-1].partition(":")[0])
            if isinstance(node, ast.keyword) and node.arg == "normalizers":
                targets.update(row[1].partition(":")[0] for row in ast.literal_eval(node.value))
            if isinstance(node, ast.keyword) and node.arg == "tools":
                targets.update(row[2].partition(":")[0] for row in ast.literal_eval(node.value))
    return targets | (components & index.app_modules)


def _intake_sources(index: ModuleIndex) -> set[str]:
    sources = {"app.services.secure_work.intake.sdk_source"}
    for name in _provider_manifests(index):
        for node in ast.walk(index.trees[name]):
            if isinstance(node, ast.keyword) and node.arg == "work":
                sources.add(ast.literal_eval(node.value)[1].partition(":")[0])
    return sources


def _on_done_callbacks(index: ModuleIndex) -> set[str]:
    targets = set()
    for module in index.app_modules:
        for node in ast.walk(index.trees[module]):
            if not isinstance(node, ast.keyword) or node.arg != "on_done":
                continue
            value = node.value
            if isinstance(value, ast.Name):
                try:
                    value = ast.Constant(constant(index, module, value.id))
                except LookupError:
                    continue
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                targets.add("app.services." + value.value.partition(":")[0])
    return targets


@dataclass(frozen=True)
class Loader:
    module: str
    kinds: frozenset[str]
    targets: Callable[[ModuleIndex], set[str]]
    note: str


def _loader(module: str, kinds: set[str], targets: Callable[[ModuleIndex], set[str]], note: str) -> Loader:
    return Loader(module, frozenset(kinds), targets, note)


# A lazy package counts as loading its whole table: once it is reached, any of its names can be asked for.
LOADERS: tuple[Loader, ...] = (
    _loader("app.web", {GETATTR}, _nothing, "router built on first access; its routers load by literal name"),
    _loader("app.tools", {GETATTR}, _nothing, "registry exports load '.registry' by literal name"),
    _loader("app.services.worker", {GETATTR}, _nothing, "exports load '.service' by literal name"),
    _loader("app.services.system_config", {GETATTR}, _nothing, "one name, imported statically inside"),
    _loader("app.services.stt", {GETATTR}, _nothing, "cloud services, imported statically inside"),
    _loader("app.services.observability", {GETATTR, COMPUTED_IMPORT},
            _table_values("app.services.observability", "_EXPORTS", relative_to="app.services.observability"),
            "_EXPORTS: name -> module relative to the package"),
    _loader("app.services.session", {GETATTR, COMPUTED_IMPORT},
            _submodules("app.services.session", "_PUBLIC_MODULES"), "_PUBLIC_MODULES: submodules"),
    _loader("app.services.office", {GETATTR, COMPUTED_IMPORT},
            _submodules("app.services.office", "_PUBLIC_MODULES"), "_PUBLIC_MODULES: submodules"),
    _loader("app.services.code_intelligence", {GETATTR, COMPUTED_IMPORT},
            lambda index: _submodules("app.services.code_intelligence", "_PUBLIC_MODULES")(index)
            | _table_values("app.services.code_intelligence", "_PUBLIC_FUNCTION_MODULES")(index),
            "_PUBLIC_MODULES: submodules; _PUBLIC_FUNCTION_MODULES: name -> module"),
    _loader("app.plugins", {COMPUTED_IMPORT}, _plugin_classes, "_to_register: the known channel plugin classes"),
    _loader("app.plugins.core.manager", {COMPUTED_IMPORT, FILE_LOADER}, _plugin_directory,
            "discover_plugins: scans the app/plugins directory"),
    _loader("app.tools.runtime_impl._runtime_code_service_resolvers", {COMPUTED_IMPORT},
            _table_values("app.tools.runtime_impl._runtime_code_service_resolvers",
                          "_CODE_INTELLIGENCE_OWNERS", "_RUNTIME_SERVICE_OWNERS"),
            "service name -> owning module tables"),
    _loader("app.services.workflow_runs.documentation.s1_graph", {COMPUTED_IMPORT},
            _table_values("app.services.workflow_runs.documentation.s1_graph", "INTERFACES",
                          prefix="app.services.workflow_runs.documentation."),
            "INTERFACES: name -> module of the documentation package"),
    _loader("app.services.workflow_runs.review.spec_evidence", {COMPUTED_IMPORT},
            lambda index: {constant(index, "app.services.workflow_runs.review.spec_evidence", "RESOLVER_MODULE")},
            "RESOLVER_MODULE constant"),
    _loader("app.services.design_delivery_sync", {GETATTR}, _nothing,
            "Public aliases delegate to the installed delivery sources"),
    _loader("app.services.design_delivery_sync.service", {GETATTR}, _nothing,
            "Public aliases delegate to the installed delivery sources"),
    _loader("app.services.design_delivery_sync.scm_common", {GETATTR}, _nothing,
            "Public aliases delegate to the installed delivery sources"),
    _loader("app.services.design_delivery_sync.sources", {COMPUTED_IMPORT},
            lambda index: {f"app.services.design_delivery_sync.{m.rsplit('.', 1)[1]}_fetch"
                           for m in _provider_manifests(index)} & index.app_modules,
            "Installed delivery source modules"),
    _loader("app.connector_registry", {COMPUTED_IMPORT, PACKAGE_SCAN}, _provider_targets,
            "Installed provider manifest packages"),
    _loader("app.services.secure_work.intake.registry", {COMPUTED_IMPORT}, _intake_sources,
            "Provider.work rows: '<module>:<attribute>'"),
    _loader("app.services.devices.tool_jobs", {COMPUTED_IMPORT}, _on_done_callbacks,
            "on_done='<module>:<name>' of the job producers, under app.services"),
    *(_loader(f"app.services.named_connections.descriptors.{name}", {GETATTR}, _nothing,
              "a pack's connection.DESCRIPTOR, loaded by app.connector_registry")
      for name in ("aws", "ci", "cloud", "kubernetes", "observability", "scm")),
    _loader("app.secret_text", {FILE_LOADER}, _nothing, "loads backend/scripts/secret_patterns.py"),
    _loader("app.stored_masking", {FILE_LOADER}, _nothing,
            "loads backend/scripts/transcript_secrets.py"),
)


def modelled_sites() -> set[tuple[str, str]]:
    return {(loader.module, kind) for loader in LOADERS for kind in loader.kinds}


def dynamic_edges(index: ModuleIndex) -> dict[str, set[str]]:
    edges: dict[str, set[str]] = {}
    for loader in LOADERS:
        if loader.module not in index.trees:
            continue
        targets = loader.targets(index)
        missing = sorted(target for target in targets if target not in index.trees)
        if missing:
            raise LookupError(f"{loader.module}: modelled targets are not modules: {missing}")
        edges[loader.module] = targets
    return edges
