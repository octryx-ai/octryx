"""The declared test environment of a repository and its apps: what a record may store and a run may prepare."""

from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

MAX_ENVIRONMENT_FILE_CHARS = 200
MAX_COMMANDS = 10
# The browser of the system tests on a device (``octryx-claude`` ``browser``): ``chrome``, the default, is the
# device's installed Google Chrome (nothing downloaded per repository or worktree, so a setup needs
# no ``playwright install chromium``); ``chromium`` asks for Playwright's bundled browser and keeps that step.
BROWSERS = ("chrome", "chromium")
MAX_COMMAND_CHARS = 1000
_GLOBAL_INSTALL = re.compile(
    r"(^|[\s;&|(])(sudo|doas|brew|apt|apt-get|yum|dnf|apk|port|choco|snap)\s|"
    r"\s(-g|--global|--user|--system)(\s|$)|\s--(prefix|target|root)[=\s]+(/|~|\$HOME)", re.IGNORECASE)
# The hands-on test: how the built app is served on the device, loopback only. ``command`` runs in
# the app folder and keeps running (a dev server, ``python3 -m http.server`` over a web build); the test opens ``url``
# once it answers, within ``ready_seconds`` (default 180, a first web build takes a while).
SERVE_URL = re.compile(r"^http://(127\.0\.0\.1|localhost):\d{2,5}(/[^\s]*)?$")
MAX_READY_SECONDS = 900

APP_ENVIRONMENT_FILE = ".octryx/environment.json"
# The record's apps: config_json["apps"], outside the admin's coding_setup, from the launcher's preparation report.
RECORD_APPS_KEY = "apps"
MAX_APPS = 50


def refused_command(command: str) -> str | None:
    text = str(command or "").strip()
    if not text:
        return "an empty command"
    if len(text) > MAX_COMMAND_CHARS:
        return "longer than 1000 characters"
    if _GLOBAL_INSTALL.search(text):
        return "it installs outside the repository folder (sudo, a system package manager, a global or user install)"
    return None


def command_list(value: Any) -> list[str]:
    values = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    return [str(item).strip() for item in values if isinstance(item, str) and str(item).strip()][:MAX_COMMANDS]


def _relative_dirs(value: Any) -> list[str]:
    dirs = []
    for item in command_list(value):
        path = PurePosixPath(item)
        if not path.is_absolute() and ".." not in path.parts and item not in (".", ""):
            dirs.append(path.as_posix())
    return dirs


def validate_environment(raw: Any) -> tuple[dict[str, Any] | None, list[str]]:
    if raw in (None, {}, ""):
        return None, []
    if not isinstance(raw, dict):
        return None, ["environment must be an object"]
    # Defaults let the work run: a key this platform does not know yet is a warning and
    # ignored, never a reason to refuse the file; only a known key with a wrong value is an error.
    unknown = set(raw) - {"setup", "test", "lint", "path", "check", "system_test", "browser", "serve"}
    errors: list[str] = []
    warnings = [f"unknown environment key ignored: {', '.join(sorted(unknown))} (a newer platform version?)"] \
        if unknown else []
    environment = {"setup": command_list(raw.get("setup")), "test": " ".join(command_list(raw.get("test"))[:1]),
                   "lint": " ".join(command_list(raw.get("lint"))[:1]), "path": _relative_dirs(raw.get("path")),
                   "check": command_list(raw.get("check")),
                   "system_test": " ".join(command_list(raw.get("system_test"))[:1])}
    browser = str(raw.get("browser") or "").strip().lower()
    if browser in BROWSERS:
        environment["browser"] = browser
    elif browser:
        errors.append(f"browser is one of: {', '.join(BROWSERS)}")
    if (serve := _serve(raw.get("serve"), errors, warnings)) is not None:
        environment["serve"] = serve
    if len(command_list(raw.get("path"))) != len(environment["path"]):
        errors.append("path entries are directories inside the repository folder (relative, no '..')")
    for command in [*environment["setup"], *environment["check"], environment["test"], environment["lint"],
                    environment["system_test"]]:
        if command and (why := refused_command(command)):
            errors.append(f"'{command[:80]}' is refused: {why}")
    if not environment["test"]:
        errors.append("environment.test (the test command) is required")
    if warnings:
        environment["warnings"] = warnings  # shown in the run (environment_file_warning), never blocking
    return environment, errors


def _serve(raw: Any, errors: list[str], warnings: list[str]) -> dict[str, Any] | None:
    if raw in (None, {}, ""):
        return None
    if not isinstance(raw, dict):
        errors.append("serve is an object with command, url, ready_seconds, parallel and persistent")
        return None
    if unknown := set(raw) - {"command", "url", "ready_seconds", "parallel", "persistent"}:
        warnings.append(f"unknown serve key ignored: {', '.join(sorted(unknown))} (a newer platform version?)")
    if "persistent" in raw and type(raw["persistent"]) is not bool:
        errors.append("serve.persistent is true or false (false: the app keeps no data across a restart)")
    if "parallel" in raw and type(raw["parallel"]) is not bool:
        errors.append("serve.parallel is true or false (false: the hands-on scenarios run one at a time)")
    command = " ".join(command_list(raw.get("command"))[:1])
    url = str(raw.get("url") or "").strip()
    ready = raw.get("ready_seconds", 180)
    if not command:
        errors.append("serve.command (how the app is started) is required")
    elif why := refused_command(command):
        errors.append(f"'{command[:80]}' is refused: {why}")
    if not SERVE_URL.match(url):
        errors.append("serve.url is a loopback address with its port, e.g. http://127.0.0.1:8080/")
    if type(ready) is not int or not 1 <= ready <= MAX_READY_SECONDS:
        errors.append(f"serve.ready_seconds is 1 to {MAX_READY_SECONDS}")
        ready = 180
    # parallel false: an app whose scenarios share a server's data runs them one at a time.
    return {"command": command, "url": url, "ready_seconds": ready,
            **({"parallel": False} if raw.get("parallel") is False else {}),
            # persistent false: the app keeps no data across a restart; scenarios seed in-session.
            **({"persistent": False} if raw.get("persistent") is False else {})}


def validate_environment_file(raw: Any) -> tuple[str | None, list[str]]:
    if raw in (None, ""):
        return None, []
    text = str(raw).strip() if isinstance(raw, str) else ""
    path = PurePosixPath(text)
    if not text or len(text) > MAX_ENVIRONMENT_FILE_CHARS or path.is_absolute() or ".." in path.parts or (
            "\\" in text) or not text.endswith(".json") or path.name == ".json":
        return None, ["environment_file is a repository-relative path to a .json file (no '..', at most 200 "
                      "characters), e.g. app/.octryx/environment.json"]
    return path.as_posix(), []


def app_folder(environment_file: str) -> str:
    parent = PurePosixPath(environment_file).parent
    folder = parent.parent if parent.name == ".octryx" else parent
    return folder.as_posix() or "."


def reported_apps(report: dict[str, Any]) -> list[dict[str, str]]:
    files = [validate_environment_file(name)[0] for name in list(report.get(RECORD_APPS_KEY) or [])[:MAX_APPS]
             if isinstance(name, str)]
    return [{"path": app_folder(file), "environment_file": file} for file in sorted({file for file in files if file})]


__all__ = ["APP_ENVIRONMENT_FILE", "BROWSERS", "MAX_COMMANDS", "MAX_ENVIRONMENT_FILE_CHARS", "RECORD_APPS_KEY",
           "app_folder", "command_list", "refused_command", "reported_apps", "validate_environment",
           "validate_environment_file"]
