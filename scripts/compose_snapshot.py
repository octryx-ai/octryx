"""Cold backup and isolated recovery for Octryx's single-host Compose deployment."""

import argparse
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

REQUIRED = {"postgres_data", "secrets", "runner_join", "object_store_data", "app_data", "app_uploads"}
OPTIONAL = {"ollama_data"}
PROJECT = "com.docker.compose.project"
VOLUME = "com.docker.compose.volume"
SERVICE = "com.docker.compose.service"


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def validate_project(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        raise ValueError("Use the exact lowercase Compose project name.")
    return name


def volumes(project):
    names = docker("volume", "ls", "-q", "--filter", f"label={PROJECT}={project}").splitlines()
    result = {}
    for name in names:
        volume = json.loads(docker("volume", "inspect", name))[0]
        key = volume["Labels"][VOLUME]
        if name != f"{project}_{key}" or volume["Driver"] != "local" or volume.get("Options"):
            raise ValueError("Custom volume configuration requires a separate recovery plan.")
        result[key] = name
    return result


def check_keys(keys):
    if not REQUIRED <= set(keys) <= REQUIRED | OPTIONAL:
        raise ValueError("Missing or unrecognized volumes. Check the project and deployment version.")


def stopped(project, names):
    if docker("ps", "-q", "--filter", f"label={PROJECT}={project}"):
        raise ValueError("Stop the entire Compose project before taking a snapshot.")
    for name in names:
        if docker("ps", "-q", "--filter", f"volume={name}"):
            raise ValueError(f"Volume {name} is still mounted by a running container.")


def postgres_image(project):
    ids = docker("ps", "-aq", "--filter", f"label={PROJECT}={project}", "--filter", f"label={SERVICE}=postgres")
    if len(ids.splitlines()) != 1:
        raise ValueError("Expected one stopped PostgreSQL container. Use compose stop, not down.")
    state = json.loads(docker("inspect", "--format", "{{json .State}}", ids))
    if state["Status"] != "exited" or state["ExitCode"] != 0:
        raise ValueError("PostgreSQL did not shut down cleanly.")
    mounts = json.loads(docker("inspect", "--format", "{{json .Mounts}}", ids))
    expected = {"/var/lib/postgresql/data": "postgres_data", "/run/octryx-secrets": "secrets"}
    actual = {mount["Destination"]: mount.get("Name") for mount in mounts}
    if any(actual.get(path) != f"{project}_{key}" for path, key in expected.items()):
        raise ValueError("PostgreSQL mounts do not match the standard project volumes.")
    return docker("inspect", "--format", "{{.Image}}", ids)


def transfer(image, volume, stream, *, restore):
    mode = "" if restore else ",readonly"
    mount = f"type=volume,src={volume},dst=/snapshot,volume-nocopy{mode}"
    args = ["docker", "run", "--pull=never", "--rm", "-i", "--network", "none", "--read-only",
            "--mount", mount, "--entrypoint", "tar", image, "--numeric-owner", "-C", "/snapshot"]
    if restore:
        subprocess.run([*args, "-xpf", "-"], stdin=stream, check=True)
    else:
        subprocess.run([*args, "-cpf", "-", "."], stdout=stream, stdin=subprocess.DEVNULL, check=True)


def checksum(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def backup(project, folder):
    names = volumes(project)
    check_keys(names)
    stopped(project, names.values())
    image = postgres_image(project)
    folder.mkdir(mode=0o700)
    hashes = {}
    for key, volume in sorted(names.items()):
        path = folder / f"{key}.tar"
        with path.open("xb") as stream:
            transfer(image, volume, stream, restore=False)
        hashes[key] = checksum(path)
    stopped(project, names.values())
    manifest = {"version": 1, "source": project, "postgres_image": image, "sha256": hashes}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def verify(folder):
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    hashes = manifest["sha256"]
    if manifest["version"] != 1 or not isinstance(hashes, dict):
        raise ValueError("Unsupported backup format.")
    validate_project(manifest["source"])
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", manifest["postgres_image"]):
        raise ValueError("Invalid PostgreSQL image ID.")
    check_keys(hashes)
    for key, expected in hashes.items():
        path = folder / f"{key}.tar"
        if path.is_symlink() or not path.is_file() or checksum(path) != expected:
            raise ValueError(f"Backup verification failed for {key}.")
    return manifest


def restore(project, folder):
    manifest = verify(folder)
    if project == manifest["source"] or volumes(project) or docker("ps", "-aq", "--filter", f"label={PROJECT}={project}"):
        raise ValueError("Restore requires a new, unused project name.")
    names = {key: f"{project}_{key}" for key in manifest["sha256"]}
    if set(docker("volume", "ls", "-q").splitlines()) & set(names.values()):
        raise ValueError("A target volume already exists.")
    image = manifest["postgres_image"]
    docker("image", "inspect", "--format", "{{.Id}}", image)
    owner = secrets.token_hex(16)
    for key, name in names.items():
        docker("volume", "create", "--label", f"{PROJECT}={project}", "--label", f"{VOLUME}={key}",
               "--label", f"org.octryx.restore={owner}", name)
        if docker("volume", "inspect", "--format", '{{index .Labels "org.octryx.restore"}}', name) != owner:
            raise ValueError("Target volume ownership changed during restore.")
    stopped(project, names.values())
    for key, name in names.items():
        with (folder / f"{key}.tar").open("rb") as stream:
            transfer(image, name, stream, restore=True)
    stopped(project, names.values())


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("backup", "verify", "restore"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--project", type=validate_project)
    args = parser.parse_args()
    if args.action == "verify":
        verify(args.directory)
    elif not args.project:
        parser.error("--project is required for backup and restore")
    else:
        (backup if args.action == "backup" else restore)(args.project, args.directory)
    print(f"{args.action} complete")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        sys.exit(f"Snapshot operation failed: {error}")
