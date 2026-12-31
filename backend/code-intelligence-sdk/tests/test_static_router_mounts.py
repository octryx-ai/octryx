"""Only registration paths proven by the supplied Python files are complete."""

import unittest

from octryx_code_intelligence.contract_evidence import contract_snapshot, read_sites

HANDLER = """from fastapi import APIRouter
router = APIRouter(prefix="/items")

@router.get("/{key}")
async def read(key): pass
"""
SERVER = """from fastapi import FastAPI
from .handlers import router as items
app = FastAPI()
app.include_router(items, prefix="/v1")
"""


def providers(server=SERVER, handler=HANDLER, **extra):
    files = {"pkg/server.py": server, "pkg/handlers.py": handler, **extra}
    snapshot = contract_snapshot("repo", "r1", files)
    sites, invalid = read_sites(snapshot)
    assert not invalid
    return [(s.route, s.operation, s.line) for s in sites if s.side == "provider" and s.complete]


class RouterTests(unittest.TestCase):
    def test_relative_alias_and_handler_location(self):
        self.assertEqual(providers(), [("/v1/items/{}", "read", 4)])

    def test_nested_import_and_repeated_prefix_are_not_deduplicated(self):
        parent = """from fastapi import APIRouter
from . import handlers as module
router = APIRouter(prefix="/v1")
router.include_router(module.router, prefix="/catalog")
"""
        server = SERVER.replace("from .handlers import router as items", "import pkg.group as routes").replace(
            "include_router(items", "include_router(routes.router"
        )
        self.assertEqual(providers(server, **{"pkg/group.py": parent}), [("/v1/v1/catalog/items/{}", "read", 4)])

    def test_no_graph_proof_for_missing_dynamic_ambiguous_or_conditional_mount(self):
        for server in (
            SERVER.replace(".handlers", ".missing"),
            SERVER.replace('"/v1"', "setting"),
            SERVER.replace("app.include", "if enabled: app.include"),
            SERVER.replace("items, prefix", "wrap(items), prefix"),
            SERVER.replace("app = FastAPI()", "app = FastAPI(root_path='/root')"),
            SERVER.replace("app = FastAPI()", "app = FastAPI()\nitems = unknown"),
            SERVER + 'app.include_router(items, prefix="/other")\n',
            SERVER + 'outer = FastAPI()\nouter.mount("/outer", app)\n',
            SERVER.replace("prefix=", "**opts, prefix="),
            SERVER.replace("app =", "FastAPI = unknown\napp ="),
            SERVER.replace("app.include", "items.routes.clear()\napp.include"),
            SERVER.replace("app.include", "items.routes[:] = []\napp.include"),
            SERVER.replace("from .handlers import router as items", "import pkg").replace(
                "include_router(items", "include_router(pkg.handlers.router"
            ),
        ):
            with self.subTest(server=server):
                self.assertEqual(providers(server), [])

    def test_local_handlers_must_be_unambiguous_and_run_before_include(self):
        for source in (
            HANDLER.replace('"/items"', "prefix"),
            HANDLER.replace('"/{key}"', "dynamic"),
            HANDLER + "def read(key): pass\n",
            HANDLER.replace("async def", "@wrap\nasync def"),
            HANDLER.replace("async def", "@guard()\nasync def"),
            HANDLER.replace('"/{key}"', '"no_slash"'),
            HANDLER + "router = APIRouter()\n",
            HANDLER.replace("@router", "if enabled:\n    @router").replace("async def", "    async def"),
        ):
            with self.subTest(source=source):
                self.assertEqual(providers(handler=source), [])

    def test_package_attribute_shadowing_a_module_is_not_a_static_import(self):
        server = SERVER.replace("from .handlers import router as items", "from . import handlers").replace(
            "include_router(items", "include_router(handlers.router"
        )
        self.assertEqual(providers(server, **{"pkg/__init__.py": "handlers = unknown\n"}), [])

    def test_same_module_include_before_registration_is_not_evidence(self):
        server = SERVER.replace(
            "from .handlers import router as items", "from fastapi import APIRouter\nitems = APIRouter()"
        )
        self.assertEqual(providers(server + '@items.get("/late")\ndef late(): pass\n'), [])
