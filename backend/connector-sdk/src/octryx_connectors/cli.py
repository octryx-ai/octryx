"""Create and validate connector packages without starting Octryx."""

import argparse
import json
from pathlib import Path

from . import Connector, Item, WorkFeed, discover


def scaffold(key: str, root: Path, *, full: bool = False) -> Path:
    label = key.replace("_", " ").title()
    Connector(key, label, "0.1.0", WorkFeed("list_items", Item))
    module = "octryx_connector_" + key
    package = root / module.replace("_", "-")
    package.mkdir()
    (package / "pyproject.toml").write_text(f'''[build-system]
requires = ["setuptools>=77"]
build-backend = "setuptools.build_meta"

[project]
name = "{package.name}"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = ["octryx-connectors>=0.1.0a1,<1"]

[project.entry-points."octryx.connectors"]
{key} = "{module}:CONNECTOR"

[tool.setuptools]
py-modules = ["{module}"]
''')
    features = ", Events, KnowledgeFeed, Operation" if full else ""
    declaration = 'WorkFeed("list_items", convert, path="/items")'
    if full:
        declaration = """WorkFeed("list_items", convert),
    operations=(
        Operation("list_items", "/items", mcp=True),
        Operation("acknowledge", "/acknowledge", "POST", parameters=("id",), mcp=True),
    ),
    knowledge=KnowledgeFeed("list_items", id="id", title="title", version="version", content="body"),
    events=Events("event.type", "event.id")"""
    (package / (module + ".py")).write_text(f'''from octryx_connectors import Connector, Item, WorkFeed{features}


def convert(record):
    key = record["id"]
    if type(key) not in (int, str):
        raise ValueError("Expected an integer or string id")
    return Item(key=str(key), title=record["title"], status=record["status"])


CONNECTOR = Connector(
    "{key}", "{label}", "0.1.0", {declaration},
)
''')
    return package


def _provider_commands(commands):
    provider = commands.add_parser("provider", help="Manage trusted native Python providers")
    actions = provider.add_subparsers(dest="action", required=True)
    actions.add_parser("check").add_argument("key", nargs="?")
    install = actions.add_parser("install")
    install.add_argument("wheel", type=Path)
    install.add_argument("--target", type=Path, required=True)
    install.add_argument("--sha256", required=True)
    remove = actions.add_parser("remove")
    remove.add_argument("key")
    remove.add_argument("--target", type=Path, required=True)


def _provider(args):
    from zipfile import BadZipFile

    from .contracts import check_installed
    from .local import install, remove

    try:
        if args.action == "install":
            print("Installed", install(args.wheel, args.target, args.sha256))
        elif args.action == "remove":
            remove(args.key, args.target)
            print("Removed", args.key)
        else:
            for spec in check_installed(args.key):
                print(spec.key, *(f"{e.point}@{e.version}" for e in spec.extensions))
    except (ValueError, OSError, BadZipFile, ImportError, AttributeError) as exc:
        raise SystemExit(f"Provider check failed: {exc}") from exc


def main():
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    _provider_commands(commands)
    init = commands.add_parser("init")
    init.add_argument("key")
    init.add_argument("--full", action="store_true", help="Include Knowledge, MCP, a write action and events")
    commands.add_parser("knowledge").add_argument("key")
    commands.add_parser("definition").add_argument("key")
    check = commands.add_parser("check")
    check.add_argument("key", nargs="?")
    check.add_argument("--records", type=Path, help="Validate a local JSON array without printing its contents")
    args = parser.parse_args()
    if args.command == "provider":
        return _provider(args)
    if args.command == "init":
        print(scaffold(args.key, Path.cwd(), full=args.full))
        return
    try:
        specs = discover()
    except ValueError as exc:
        parser.error(str(exc))
    if args.key and args.key not in specs:
        parser.error("Connector is not installed")
    if args.command == "knowledge":
        feed = specs[args.key].knowledge
        if not feed:
            parser.error("No Knowledge feed declared")
        print(json.dumps(feed.config(args.key), indent=2))
        return
    if args.command == "definition":
        try:
            print(json.dumps(specs[args.key].definition(), indent=2))
        except ValueError as exc:
            parser.error(str(exc))
        return
    if args.records and not args.key:
        parser.error("--records requires a connector key")
    for spec in [specs[args.key]] if args.key else specs.values():
        print(spec.key, spec.version, *spec.capabilities)
        if args.records:
            if not spec.work:
                parser.error("--records requires a Work feed")
            records = json.loads(args.records.read_text())
            if not isinstance(records, list) or not all(isinstance(r, dict) for r in records):
                parser.error("Expected an array of objects")
            try:
                items = spec.work.items(records)
            except Exception:
                parser.error("Mapping failed. Check required fields and unique record identifiers.")
            print(len(items), "records validated")


if __name__ == "__main__":
    main()
