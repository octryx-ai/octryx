import pytest

from octryx_claude import device_state
from octryx_claude.runner_identity import IdentityError, hold_identity
from octryx_claude.state import CREDENTIAL_SET_DEVICE, LocalState


def test_only_launcher_identity_survives_pod_change(tmp_path, monkeypatch):
    url = "https://example.test"
    identity = tmp_path / "disk"
    identity.mkdir()
    monkeypatch.setenv("OCTRYX_RUNNER_IDENTITY_DIR", str(identity))
    first = LocalState(tmp_path / "first").ensure()
    with hold_identity(first, url):
        key = device_state.generate_key(first)
        first.with_credential_set(CREDENTIAL_SET_DEVICE).write_credentials(
            {"base_url": url, "refresh_token": "test", "client_id": "example"})
        device_state.save_device(first, {"device_id": "example", "base_url": url, "runner": True})
        with pytest.raises(IdentityError), hold_identity(first, url):
            pytest.fail("concurrent lease")
    second = LocalState(tmp_path / "second").ensure()
    with hold_identity(second, url):
        assert device_state.existing_public_key(second) == key
        assert device_state.load_device(second)["device_id"] == "example"
        assert second.with_credential_set(CREDENTIAL_SET_DEVICE).credentials()["refresh_token"] == "test"
        assert second.credentials_path.parent == second.root
        assert not (first.root / device_state.KEY_FILE).exists()
    with pytest.raises(IdentityError), hold_identity(second, url + "/other"):
        pytest.fail("wrong platform")
    device_state.device_path(first).write_text("{}")
    with pytest.raises(IdentityError), hold_identity(second, url):
        pytest.fail("corrupt registration")
