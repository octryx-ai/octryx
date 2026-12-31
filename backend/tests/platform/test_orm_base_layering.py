"""The models stand on ``app.orm`` alone: loading only them gives every session its hooks and no engine. The runtime
cases run in an interpreter of their own, where no other test loaded the database package first."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tests.fresh_interpreter_support import run_python_probe
from tests.guards._import_cycles import package_of
from tests.guards._import_graph import app_sources, index_sources, module_name
from tests.guards.module_boundaries import python_edges

BACKEND = Path(__file__).resolve().parents[2]

# A plain synchronous engine: nothing here goes through app.db.
_MODELS_ONLY = """
import json, sys
from datetime import datetime, timedelta, timezone

from app import models
from app.data_viewer import ViewerNotSetError, as_viewer
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

database_loaded = [name for name in sys.modules if name == "app.db" or name.startswith("app.db.")]
engine = create_engine("sqlite://")
models.Project.metadata.create_all(engine)


def refused(read):
    try:
        read()
    except Exception as error:
        return type(error).__name__
    return "read"


def show(seen):
    print("PROBE " + json.dumps({"database_loaded": database_loaded, **seen}))
"""

_FIRST_SESSION = _MODELS_ONLY + """
with Session(engine) as db:
    seen = {
        "orm": refused(lambda: db.execute(select(models.Project))),
        "text": refused(lambda: db.execute(text("SELECT id FROM projects"))),
    }
    with as_viewer(None):
        seen["core"] = refused(lambda: db.execute(select(models.Project.__table__.c.id)))
show(seen)
"""

_FIRST_FLUSH = _MODELS_ONLY + """
from app.metrics.agent_series import SESSIONS

with Session(engine, expire_on_commit=False) as db:
    owner, other = (models.User(username=name, email=f"{name}@example.test", password_hash="x")
                    for name in ("owner", "other"))
    db.add_all([owner, other])
    db.flush()
    private = models.Project(name="Private", access_mode="private", owner_user_id=owner.id)
    private.created_at = datetime(2026, 1, 1, 12, tzinfo=timezone(timedelta(hours=2)))
    shared = models.Project(name="Shared")
    db.add_all([private, shared])
    db.flush()
    db.add(models.Session(user_id=owner.id, project_id=private.id, origin="chat"))
    before_commit = sum(SESSIONS.series.values())
    db.commit()
    seen = {"stored": private.created_at.isoformat(), "counted": [before_commit, sum(SESSIONS.series.values())]}
    db.expunge_all()
    names = select(models.Project.name).order_by(models.Project.name)
    for viewer in (owner, other):
        with as_viewer(viewer.id):
            seen[viewer.username] = list(db.scalars(names))
    with as_viewer(other.id):
        # The hidden Workspaces are remembered per transaction; a changed Workspace must drop them at its flush.
        db.get(models.Project, shared.id).access_mode = "private"
        db.flush()
        seen["after_change"] = list(db.scalars(names))
        db.rollback()
        seen["after_rollback"] = list(db.scalars(names))
show(seen)
"""

_ORDER = """
import json, sys

FIRST, SECOND = {order!r}
__import__(FIRST)
__import__(SECOND)
import app.db.core, app.db.read_filter, app.db.workspace_bound, app.models, app.orm.read_filter
from app import db, models, orm
from sqlalchemy import event
from sqlalchemy.orm import Session


def hooks():
    listeners = Session().dispatch
    return {{name: len(list(getattr(listeners, name))) for name in
            ("do_orm_execute", "before_flush", "after_flush", "after_commit", "after_transaction_end")}}


installed = hooks()
orm.install_session_hooks()
app.db.read_filter.install()
print("PROBE " + json.dumps({{
    "base": db.Base is orm.Base and app.db.core.Base is orm.Base and issubclass(models.Project, db.Base),
    "bound": app.db.workspace_bound.WorkspaceBound is orm.WorkspaceBound,
    "filter": app.db.read_filter.hidden_workspace_ids is app.orm.read_filter.hidden_workspace_ids,
    "one_filter": installed["do_orm_execute"] == 1, "unchanged_by_a_second_install": hooks() == installed,
    "tables": "projects" in db.Base.metadata.tables,
}}))
"""


def _probe(code: str, directory: Path) -> dict:
    env = {**os.environ, "DATABASE_URL": f"sqlite+aiosqlite:///{directory / 'probe.db'}"}
    result = run_python_probe(code, cwd=BACKEND, env=env)
    assert result.returncode == 0, result.stderr[-3000:]
    [line] = [line for line in result.stdout.splitlines() if line.startswith("PROBE ")]
    return json.loads(line.removeprefix("PROBE "))


def test_the_first_session_after_loading_only_the_models_refuses_unfiltered_reads(tmp_path):
    assert _probe(_FIRST_SESSION, tmp_path) == {
        "database_loaded": [], "orm": "ViewerNotSetError", "text": "UnfilteredReadError",
        "core": "UnfilteredReadError"}


def test_the_first_flush_after_loading_only_the_models_runs_every_hook(tmp_path):
    assert _probe(_FIRST_FLUSH, tmp_path) == {
        "database_loaded": [], "stored": "2026-01-01T10:00:00", "counted": [0, 1],
        "owner": ["Private", "Shared"], "other": ["Shared"], "after_change": [], "after_rollback": ["Shared"]}


@pytest.mark.parametrize("order", [("app.models", "app.db"), ("app.db", "app.models")])
def test_either_import_order_gives_one_base_and_one_set_of_hooks(tmp_path, order):
    assert set(_probe(_ORDER.format(order=order), tmp_path).values()) == {True}


def test_the_models_and_their_base_never_import_the_database_package():
    layers = {"app.db", "app.models", "app.orm"}
    sources = {path: text for path, text in app_sources().items() if package_of(module_name(Path(path))) in layers}
    graph, _private = python_edges(index_sources(sources))
    assert graph["app.models"] == {"app.orm"}
    assert graph["app.orm"] == set()
    assert graph["app.db"] == {"app.models", "app.orm"}
