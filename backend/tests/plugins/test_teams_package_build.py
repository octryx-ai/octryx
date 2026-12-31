"""``bots/teams/build_package.sh`` offline: a copy in a temporary folder, placeholder values, nothing uploaded."""

from __future__ import annotations

import json
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

TEAMS = Path(__file__).resolve().parents[3] / "bots" / "teams"
APP_ID = "00000000-0000-0000-0000-000000000000"
HOST = "octryx.example.com"

pytestmark = pytest.mark.skipif(not (shutil.which("bash") and shutil.which("zip")), reason="needs bash and zip")


def _build(folder: Path, name: str, *, confirm: str = "Y") -> subprocess.CompletedProcess[str]:
    shutil.copytree(TEAMS / "manifest", folder / "manifest")
    shutil.copy(TEAMS / "build_package.sh", folder)
    answers = [name, "", APP_ID, f"https://{HOST}/", "bot.zip", confirm]  # an empty App ID is asked for again
    return subprocess.run(["bash", "build_package.sh"], cwd=folder, input="\n".join(answers) + "\n", text=True,
                          capture_output=True, timeout=30, check=False)


@pytest.mark.parametrize("name", ["Octryx", "R&D / Support", 'The "Desk" bot', "Back\\slash"])
def test_the_package_holds_a_valid_manifest_and_its_icons_for_any_bot_name(tmp_path, name):
    built = _build(tmp_path, name)
    assert built.returncode == 0, built.stderr
    with zipfile.ZipFile(tmp_path / "bot.zip") as package:
        assert package.testzip() is None
        assert sorted(package.namelist()) == ["color.png", "manifest.json", "outline.png"]
        text = package.read("manifest.json").decode()
        for icon in ("color.png", "outline.png"):
            assert package.read(icon) == (TEAMS / "manifest" / icon).read_bytes()
    assert "{{" not in text
    manifest = json.loads(text)
    assert manifest["name"] == {"short": name, "full": f"{name} AI Assistant"}
    assert manifest["id"] == manifest["bots"][0]["botId"] == APP_ID
    assert manifest["validDomains"] == [HOST]
    assert {url for key, url in manifest["developer"].items() if key.endswith("Url")} == {
        f"https://{HOST}", f"https://{HOST}/privacy", f"https://{HOST}/terms"}
    assert manifest["icons"] == {"color": "color.png", "outline": "outline.png"}


def test_declining_the_confirmation_builds_nothing(tmp_path):
    assert _build(tmp_path, "Octryx", confirm="n").returncode == 0
    assert not (tmp_path / "bot.zip").exists()
