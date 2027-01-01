"""Other stores write, read and probe objects through the artifact store's public object interface."""

from __future__ import annotations

import io

import pytest
from botocore.exceptions import ClientError

from app.services.artifact_store import objects, service


class FakeS3:
    def __init__(self, probe_error: str = "404"):
        self.saved: dict[tuple[str, str], tuple[bytes, str]] = {}
        self.probe_error = probe_error

    def put_object(self, **kwargs):
        self.saved[kwargs["Bucket"], kwargs["Key"]] = (kwargs["Body"], kwargs["ContentType"])

    def get_object(self, **kwargs):
        return {"Body": io.BytesIO(self.saved[kwargs["Bucket"], kwargs["Key"]][0])}

    def head_object(self, **kwargs):
        if (kwargs["Bucket"], kwargs["Key"]) not in self.saved:
            raise ClientError({"Error": {"Code": self.probe_error}}, "HeadObject")
        return {}


class FakeGcs:
    def __init__(self):
        self.saved: dict[tuple[str, str], tuple[bytes, str]] = {}

    def bucket(self, bucket):
        client = self

        class Blob:
            def __init__(self, key):
                self.place = (bucket, key)

            def upload_from_string(self, payload, content_type):
                client.saved[self.place] = (payload, content_type)

            def download_as_bytes(self):
                return client.saved[self.place][0]

            def exists(self):
                return self.place in client.saved

        class Bucket:
            blob = staticmethod(Blob)

        return Bucket()


def _configure(monkeypatch, backend: str, bucket: str = "archive") -> None:
    monkeypatch.setattr(service.settings, "artifact_store_backend", backend)
    monkeypatch.setattr(service.settings, "artifact_store_bucket", bucket)


@pytest.mark.parametrize(("backend", "fake"), [("s3", FakeS3), ("gcs", FakeGcs)])
@pytest.mark.parametrize("injected", [True, False])
def test_an_object_round_trips_on_the_configured_backend(monkeypatch, backend, fake, injected):
    client = fake()
    _configure(monkeypatch, backend)
    factories = {f"{backend}_client_factory": lambda: client} if injected else {}
    if not injected:
        monkeypatch.setattr(service, f"_build_{backend}_client", lambda: client)

    assert objects.object_exists("a/b.txt", **factories) is False
    objects.write_object("a/b.txt", b"hello", content_type="text/plain", **factories)

    assert client.saved == {("archive", "a/b.txt"): (b"hello", "text/plain")}
    assert objects.object_exists("a/b.txt", **factories) is True
    assert objects.read_object("a/b.txt", **factories) == b"hello"


@pytest.mark.parametrize("backend", ["s3", "gcs"])
def test_a_missing_bucket_is_refused_before_a_client_is_built(monkeypatch, backend):
    _configure(monkeypatch, backend, bucket="")
    monkeypatch.setattr(service, f"_build_{backend}_client", lambda: pytest.fail("no client without a bucket"))
    with pytest.raises(RuntimeError, match=f"artifact_store_bucket is required when artifact_store_backend={backend}"):
        objects.write_object("a", b"x", content_type="text/plain")


def test_a_refused_probe_is_not_reported_as_absence(monkeypatch):
    _configure(monkeypatch, "s3")
    with pytest.raises(ClientError):
        objects.object_exists("a", s3_client_factory=lambda: FakeS3(probe_error="403"))


def test_the_filesystem_backend_has_no_object_client(monkeypatch):
    _configure(monkeypatch, "filesystem")
    with pytest.raises(RuntimeError, match="Unsupported object storage backend: filesystem"):
        objects.read_object("a")
