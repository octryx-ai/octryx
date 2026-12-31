import hashlib
import io

import httpx
import pytest

from octryx_claude import cli

WORKSPACE = "83e450e3-7631-4165-81c0-d344b30ae63d"


def invoke(path, origin):
    return cli.main(
        [
            "knowledge",
            "upload",
            str(path),
            "--base-url",
            origin,
            "--workspace",
            WORKSPACE,
            "--source-key",
            "manual",
            "--key-stdin",
        ]
    )


@pytest.mark.parametrize("origin", ["http://example.org", "https://a@b", "https://a/path", "https://a?key=x"])
def test_invalid_origin_refused_before_reading_key(tmp_path, origin, monkeypatch):
    stdin = io.StringIO("private")
    monkeypatch.setattr("sys.stdin", stdin)
    assert invoke(tmp_path, origin) == 1
    assert stdin.tell() == 0


@pytest.mark.parametrize("matches", [True, False])
def test_knowledge_upload_receipt(tmp_path, monkeypatch, capsys, matches):
    doc = tmp_path / "manual.pdf"
    doc.write_bytes(b"%PDF-test")
    monkeypatch.setattr("sys.stdin", io.StringIO("private"))

    def respond(self, url, **kwargs):
        assert url == f"https://example.org/api/v1/workspaces/{WORKSPACE}/knowledge/sources"
        assert not self.follow_redirects
        assert kwargs["headers"]["X-API-Key"] == "private"
        name, stream, mime = kwargs["files"]["file"]
        assert name == doc.name and mime == "application/pdf"
        assert stream.read() == doc.read_bytes()
        return httpx.Response(
            201,
            json={
                "revision_id": "revision",
                "workspace_id": WORKSPACE,
                "created": False,
                "source_key": "manual",
                "projection": "parsing",
                "byte_size": doc.stat().st_size,
                "extra": "private",
                "content_sha256": hashlib.sha256(doc.read_bytes()).hexdigest() if matches else "wrong",
            },
        )

    monkeypatch.setattr(httpx.Client, "post", respond)
    assert invoke(doc, "https://example.org/") == (0 if matches else 1)
    out, err = capsys.readouterr()
    assert "private" not in out + err
    assert ("parsing" in out) is matches
