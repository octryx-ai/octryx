"""The image default must never enrol a launcher without an authenticated sidecar."""

import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


@pytest.fixture
def launcher(monkeypatch):
    path = Path(__file__).resolve().parents[3] / "docker/runner/split.py"
    spec = importlib.util.spec_from_file_location("runner_startup", path)
    module = importlib.util.module_from_spec(spec)
    with monkeypatch.context() as patch:
        patch.setattr("os.umask", lambda mask: 0o077)
        spec.loader.exec_module(module)
    module.os = SimpleNamespace(umask=MagicMock(), getuid=lambda: 10001, makedirs=lambda *a, **kw: None, environ={})
    module.sys = SimpleNamespace(argv=["entry", "launcher"], path=[])
    module.time = SimpleNamespace(sleep=lambda seconds: None)
    module.socket = MagicMock()
    runner = MagicMock()
    monkeypatch.setitem(sys.modules, "octryx_claude", SimpleNamespace(runner=runner))
    return module, runner


def test_missing_agent_stops_before_enrollment(launcher):
    module, runner = launcher
    module.socket.socket.return_value.__enter__.return_value.connect.side_effect = FileNotFoundError
    with pytest.raises(SystemExit, match="agent unavailable"):
        module.main()
    runner.main.assert_not_called()


@pytest.mark.parametrize("uid", [10001, 10002])
def test_launcher_requires_the_agent_identity(launcher, uid):
    module, runner = launcher
    channel = module.socket.socket.return_value.__enter__.return_value
    channel.getsockopt.return_value = module.struct.pack("3i", 1, uid, 10002)
    if uid != 10002:
        with pytest.raises(PermissionError):
            module.main()
        runner.main.assert_not_called()
        return
    module.main()
    runner.main.assert_called_once_with()
    module.os.umask.assert_called_once_with(0o007)
    assert module.os.environ == {"OCTRYX_AGENT_UID": "10002", "OCTRYX_SPLIT_RUNNER": "1", "OCTRYX_SHARED_STATE": "1"}
