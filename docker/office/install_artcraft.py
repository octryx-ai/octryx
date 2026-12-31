"""Install only the pinned offline converters and their upstream notices."""

import hashlib
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

RELEASES = {'deckcraft': {'aarch64': '3dd23f9e44a1aa2e45976d81ad7e3b2ef3ce1aff6f7a6984ee101d2adf668ab5',
               'version': '0.21.0',
               'x86_64': 'd2a1687892d614aa22e727b9b90d459ce563fc2709c7a3f47462cf70e164a65e'},
 'gridcraft': {'aarch64': '34afda8d11522185d13c54e2ca9d6d7d28d54be5c1e1894ab90fd928c36bcf53',
               'version': '0.20.0',
               'x86_64': 'c990bb81168d50382ac5194b09cb93db4cd37a21ccd517c190f5557f57233165'},
 'wordcraft': {'aarch64': 'dd4889b9b2feeea6515319d38c1a5137030a5fa758e5cd7c9fed003fed7353da',
               'version': '0.22.0',
               'x86_64': '44e619c10939af38dc94b10a5092f3d427899b1dafad6119a5b82aea800d6293'}}


def install(name: str, arch: str, root: Path) -> None:
    release = RELEASES[name]
    version = release["version"]
    stem = f"{name}-{version}-linux-{arch}"
    url = f"https://github.com/storytold/{name}/releases/download/v{version}/{stem}.tar.gz"
    binary = f"bin/{name}-cli"
    with tempfile.TemporaryFile() as stream:
        with urllib.request.urlopen(url, timeout=120) as response:
            shutil.copyfileobj(response, stream)
        stream.seek(0)
        if hashlib.file_digest(stream, "sha256").hexdigest() != release[arch]:
            raise ValueError(f"Unexpected digest for {name}")
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:gz") as archive:
            for item in archive:
                if not item.isfile() or not item.name.startswith(stem + "/"):
                    continue
                relative = item.name.removeprefix(stem + "/")
                if relative != binary and not relative.startswith(f"share/doc/{name}/"):
                    continue
                if ".." in Path(relative).parts:
                    raise ValueError("Invalid archive path")
                target = root / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.extractfile(item) as source, target.open("wb") as dest:
                    shutil.copyfileobj(source, dest)
    (root / binary).chmod(0o755)


if __name__ == "__main__":
    for tool in RELEASES:
        install(tool, {"arm64": "aarch64", "amd64": "x86_64"}[sys.argv[1]], Path("/export"))
