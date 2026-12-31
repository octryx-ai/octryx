"""Policy mode for decision telemetry without a dependency on the Cedar evaluator."""

from collections.abc import Callable

DEFAULT_MODE = "shadow"
_reader: Callable[[], str] | None = None


def bind_mode_reader(reader: Callable[[], str]) -> None:
    global _reader
    _reader = reader


def active_mode() -> str:
    return _reader() if _reader is not None else DEFAULT_MODE
