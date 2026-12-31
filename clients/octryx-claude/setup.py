"""Include the same redaction and import helpers in source distributions and directly built wheels."""

from pathlib import Path
from shutil import copyfile

from setuptools import setup
from setuptools.command.build_py import build_py
from setuptools.command.sdist import sdist

ROOT = Path(__file__).resolve().parent
VENDORED = Path("octryx_claude") / "_platform_scripts"
SCRIPTS = ("ingest_claude_session.py", "mcp_session_ingest_common.py", "secret_patterns.py", "transcript_secrets.py")


def copy_helpers(destination: Path) -> None:
    source = ROOT / VENDORED
    if not source.is_dir():
        source = ROOT.parents[1] / "backend" / "scripts"
    target = destination / VENDORED
    target.mkdir(parents=True, exist_ok=True)
    for script in SCRIPTS:
        copyfile(source / script, target / script)


class LauncherBuild(build_py):
    def run(self):
        super().run()
        copy_helpers(Path(self.build_lib))


class LauncherSource(sdist):
    def make_release_tree(self, base_dir, files):
        super().make_release_tree(base_dir, files)
        copy_helpers(Path(base_dir))


setup(cmdclass={"build_py": LauncherBuild, "sdist": LauncherSource})
