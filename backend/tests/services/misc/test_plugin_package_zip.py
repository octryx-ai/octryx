"""A zipped plugin package goes through the archive checks of the skill catalog."""

from __future__ import annotations

import io
import stat
import zipfile

import pytest

from app.services.plugins.package import PackageError, files_from_zip


def _zip(*entries: tuple[str, bytes, int]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content, mode in entries:
            info = zipfile.ZipInfo(name)
            info.external_attr = mode << 16
            archive.writestr(info, content)
    return buffer.getvalue()


FILE = stat.S_IFREG | 0o644


def test_a_zip_is_read_from_its_one_top_level_folder():
    from octryx_plugins.manifest import MANIFEST_FILE

    data = _zip((f"demo/{MANIFEST_FILE}", b"id: demo", FILE), ("demo/run.sh", b"echo", stat.S_IFREG | 0o755),
                ("__MACOSX/demo/x", b"junk", FILE))
    assert files_from_zip(data) == {MANIFEST_FILE: b"id: demo", "run.sh": b"echo"}


@pytest.mark.parametrize("data, code", [
    (b"not a zip", "skill_archive_invalid"),
    (_zip(("demo/link", b"/etc/passwd", stat.S_IFLNK | 0o777)), "skill_archive_symlink"),
])
def test_an_unsafe_archive_is_refused_as_a_package_error(data, code):
    with pytest.raises(PackageError) as refused:
        files_from_zip(data)
    assert refused.value.issues[0]["code"] == code
