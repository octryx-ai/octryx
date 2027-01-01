"""The metadata ``alembic/env.py`` hands to Alembic, read from the real env.py so that no test keeps its own model list."""

from __future__ import annotations

import io
from pathlib import Path

from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.script import ScriptDirectory
from sqlalchemy import MetaData

BACKEND_DIR = Path(__file__).resolve().parents[2]


def migration_metadata() -> MetaData:
    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic").replace("%", "%%"))
    config.set_main_option("path_separator", "os")
    # Offline mode with no revision to run: env.py configures its context and no database is opened.
    config.attributes["database_url"] = "sqlite://"
    script = ScriptDirectory.from_config(config)
    with EnvironmentContext(config, script, fn=lambda _revision, _context: [], as_sql=True,
                            output_buffer=io.StringIO()) as environment:
        script.run_env()
        return environment.get_context().opts["target_metadata"]


__all__ = ["migration_metadata"]
