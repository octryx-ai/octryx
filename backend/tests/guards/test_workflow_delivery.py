"""A workflow records offers. Only the transport owns delivery after commit."""

from tests.guards._import_cycles import import_edges
from tests.guards._import_graph import app_sources, index_sources

_TRANSPORTS = {"app.services.devices.jobs_channel", "app.services.session.stream"}


def _direct_delivery(sources: dict[str, str]) -> set[tuple[str, str]]:
    index = index_sources(sources)
    return {
        (module, target)
        for module in index.trees if module.startswith("app.services.workflow_runs.")
        for target in import_edges(index, module, module_level_only=False) & _TRANSPORTS
    }


def test_workflow_never_imports_live_channels() -> None:
    sources = {path: text for path, text in app_sources().items()
               if path.startswith("app/services/workflow_runs/") or path[:-3].replace("/", ".") in _TRANSPORTS}
    assert not _direct_delivery(sources)


def test_local_and_aliased_transport_imports_are_detected() -> None:
    sources = {
        "app/services/devices/jobs_channel.py": "",
        "app/services/session/stream.py": "",
        "app/services/workflow_runs/turn.py": (
            "def send():\n"
            "    from ..devices import jobs_channel as channel\n"
            "    from app.services.session.stream import publish\n"
        ),
    }
    assert _direct_delivery(sources) == {("app.services.workflow_runs.turn", target) for target in _TRANSPORTS}
