"""Conservative file-level hints for SQL reference matching."""

import re

_DIALECTS = {"postgresql": "postgres", "postgres": "postgres", "pgsql": "postgres",
             "mssql": "sqlserver", "sqlserver": "sqlserver", "tsql": "sqlserver",
             "oracle": "oracle", "mysql": "mysql", "mariadb": "mariadb", "sqlite": "sqlite", "db2": "db2"}


def dialect_labels(path: str) -> set[str]:
    # Only whole directory names and delimited filename suffixes are dialect labels.
    *folders, filename = path.lower().split("/")
    suffix = re.split(r"[-_.]", filename.removesuffix(".sql"))[-1]
    return {_DIALECTS[label] for label in (*folders, suffix) if label in _DIALECTS}
