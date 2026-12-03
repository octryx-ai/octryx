"""FastAPI routes across files: include_router chains from each app, full paths from the concatenated prefixes and
every dependency on the way as `auth`; a dependency the map cannot resolve is `unknown`, never left out."""

from __future__ import annotations

from typing import Any, NamedTuple

from ..schema import symbol_id
from .modules import Resolver

MAX_DEPTH = 16
# A route no app in the map reaches has guards the map cannot see (an include through a parameter or a wrapper call).
UNMOUNTED = {"via": "mount", "kind": "unknown", "unknown": "not reached from an app in the map"}


class Mount(NamedTuple):
    app: str | None
    pieces: tuple[tuple[str | None, str | None], ...]
    auth: tuple[dict[str, Any], ...]
    chain: tuple[str, ...]


def _path(pieces: tuple[tuple[str | None, str | None], ...]) -> tuple[str, bool]:
    text = "".join(value if value is not None else f"<{expression}>" for value, expression in pieces)
    return text, all(value is not None for value, _expression in pieces)


class Mounter:
    def __init__(self, facts: dict[str, dict[str, Any]], resolver: Resolver) -> None:
        self.facts, self.resolver = facts, resolver
        self.instances: dict[str, dict[str, Any]] = {}
        for path, found in sorted(facts.items()):
            for item in sorted(found.get("instances", []), key=lambda entry: (entry["line"], entry["var"])):
                self.instances[symbol_id(path, item["var"])] = {
                    "id": symbol_id(path, item["var"]), "file": path, "var": item["var"], "kind": item["kind"],
                    "line": item["line"], "prefix": item["prefix"], "prefix_text": item["prefix_text"],
                    "auth": self.auth(path, "", item["guards"])}

    def instance(self, path: str, scope: str, text: str | None) -> str | None:
        if not text:
            return None
        parts = text.split(".")
        own = symbol_id(path, parts[0])
        if len(parts) == 1 and own in self.instances and self.resolver.lookup(path, scope, parts[0]) is None:
            return own
        target = self.resolver.chain(path, scope, parts)
        found = symbol_id(target.path, target.qual) if target and not target.candidates and target.qual else None
        return found if found in self.instances else None

    def auth(self, path: str, scope: str, guards: list[dict[str, Any]]) -> list[dict[str, Any]]:
        found = []
        for guard in guards:
            parts = guard["chain"].split(".") if guard["chain"] else None
            symbol = self.resolver.symbol(self.resolver.chain(path, scope, parts)) if parts else None
            entry = {"symbol": symbol} if symbol else {"unknown": guard["text"]}
            found.append({"via": guard["via"], "kind": guard["kind"], **entry})
        return found

    def includes(self) -> list[dict[str, Any]]:
        found = []
        for path, facts in sorted(self.facts.items()):
            for item in facts.get("includes", []):
                found.append({"file": path, "line": item["line"],
                              "parent": self.instance(path, item["scope"], item["receiver"]),
                              "parent_text": item["receiver_text"],
                              "router": self.instance(path, item["scope"], item["router"]),
                              "router_text": item["router_text"], "prefix": item["prefix"],
                              "prefix_text": item["prefix_text"],
                              "auth": self.auth(path, item["scope"], item["guards"])})
        return found

    def _walk(self, pending: list[Mount], edges: dict[str, list[dict[str, Any]]]) -> dict[str, list[Mount]]:
        found: dict[str, list[Mount]] = {}
        pending = list(reversed(pending))
        while pending:
            mount = pending.pop()
            found.setdefault(mount.chain[-1], []).append(mount)
            for item in reversed(edges.get(mount.chain[-1], [])):
                child = self.instances[item["router"]]
                if child["id"] in mount.chain or len(mount.chain) >= MAX_DEPTH:
                    continue
                pieces = (*mount.pieces, (item["prefix"], item["prefix_text"]), (child["prefix"], child["prefix_text"]))
                auth = (*mount.auth, *item["auth"], *child["auth"])
                pending.append(Mount(mount.app, pieces, auth, (*mount.chain, child["id"])))
        return found

    def _partial_roots(self, includes: list[dict[str, Any]], edges: dict[str, list[dict[str, Any]]]) -> list[Mount]:
        included = {item["router"] for children in edges.values() for item in children}
        roots = []
        for key, router in sorted(self.instances.items()):
            if router["kind"] == "app" or key in included:
                continue
            own = ((router["prefix"], router["prefix_text"]),)
            # An include into something the map cannot name still tells its prefix and guards.
            outside = [item for item in includes if item["router"] == key and not item["parent"]]
            roots += [Mount(None, ((item["prefix"], item["prefix_text"]), *own),
                            (*item["auth"], *router["auth"]), (key,)) for item in outside] \
                or [Mount(None, own, tuple(router["auth"]), (key,))]
        return roots

    def mounts(self, includes: list[dict[str, Any]]) -> tuple[dict[str, list[Mount]], dict[str, list[Mount]]]:
        includes = sorted(includes, key=lambda entry: (entry["file"], entry["line"], entry["router_text"]))
        edges: dict[str, list[dict[str, Any]]] = {}
        for item in includes:
            if item["parent"] and item["router"]:
                edges.setdefault(item["parent"], []).append(item)
        apps = sorted(key for key, value in self.instances.items() if value["kind"] == "app")
        mounted = self._walk([Mount(app, (), tuple(self.instances[app]["auth"]), (app,)) for app in apps], edges)
        return mounted, self._walk(self._partial_roots(includes, edges), edges)

    def _route(self, path: str, route: dict[str, Any], method: str, owner: str | None,
               mount: Mount | None) -> dict[str, Any]:
        own = self.auth(path, "", route["guards"])
        piece = (route["path"], route["path_text"])
        router = self.instances.get(owner or "")
        if mount is not None:
            text, known = _path((*mount.pieces, piece))
            auth = [*mount.auth, *own]
        else:
            text, known = _path(((router["prefix"], router["prefix_text"]), piece) if router else (piece,))
            auth = [*(router["auth"] if router else []), *own]
        reached = mount is not None and mount.app is not None
        if not reached:
            auth.append(dict(UNMOUNTED))
        return {"method": method, "path": text, "path_known": known and reached, "handler": route["handler"],
                "file": path, "line": route["line"], "router": owner, "router_text": route["receiver"],
                "app": mount.app if mount else None, "mounted": reached,
                "mount": " > ".join(mount.chain) if mount else "", "auth": auth}

    def routes(self, mounted: dict[str, list[Mount]], partial: dict[str, list[Mount]]) -> list[dict[str, Any]]:
        found = []
        for path, facts in sorted(self.facts.items()):
            for route in facts.get("routes", []):
                owner = self.instance(path, "", route["receiver"])
                chains = mounted.get(owner or "") or partial.get(owner or "") or [None]
                found += [self._route(path, route, method, owner, mount)
                          for method in route["methods"] for mount in chains]
        return found


def mount(facts: dict[str, dict[str, Any]], resolver: Resolver) -> dict[str, list[dict[str, Any]]]:
    mounter = Mounter(facts, resolver)
    includes = mounter.includes()
    return {"routers": list(mounter.instances.values()), "router_includes": includes,
            "routes": mounter.routes(*mounter.mounts(includes))}


__all__ = ["mount"]
