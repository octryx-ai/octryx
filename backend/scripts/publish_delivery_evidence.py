"""Operator bridge for signed CI records and scoped independent measurements."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
from datetime import datetime
from pathlib import Path

from app.services.code_intelligence.delivery_build import verify_build
from app.services.code_intelligence.delivery_refresh import document, feed_path
from scripts.install_delivery_policy import sample_index


def _ordered(previous, incoming):
    def key(sample):
        return sample["id"], json.dumps(sample["binding"], sort_keys=True), sample["change_commit"]

    old = {key(s): s for s in previous}
    new = {key(s): s for s in incoming}
    if len(new) != len(incoming):
        raise ValueError("Conflicting samples")
    for identity, sample in new.items():
        stamp = datetime.fromisoformat(sample["observed_at"])
        if stamp.tzinfo is None:
            raise ValueError("Expected offset timestamp")
        before = old.get(identity)
        if before and before != sample and stamp <= datetime.fromisoformat(before["observed_at"]):
            raise ValueError("Out-of-order observation")
    if old.keys() - new.keys():
        raise ValueError("Incomplete measurement replacement")


def publish(folder: Path, evidence: dict, *, digest: str | None = None) -> None:
    import fcntl  # noqa: PLC0415

    with (folder / ".publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        _publish(folder, evidence, digest=digest)


def _publish(folder: Path, evidence: dict, *, digest: str | None = None) -> None:
    policy = document(folder / "policy.json")
    if digest is not None:
        verified = verify_build(
            evidence, public_key_pem=policy["public_key"].encode(), image_repository=policy["image_repository"],
            source_repository=policy["scope"]["source_repository"], digest=digest,
        )
        if verified["status"] != "verified":
            raise ValueError("Invalid CI statement")
        path = folder / "builds" / (digest[7:] + ".json")
    else:
        if (not policy.get("measurement_feed") or evidence.get("scope") != policy["scope"]
                or set(evidence) != {"scope", "samples"} or not isinstance(evidence["samples"], list)
                or len(evidence["samples"]) > 100):
            raise ValueError("Invalid feed")
        samples = evidence["samples"]
        if not samples or any(s["binding"] != samples[0]["binding"] for s in samples):
            raise ValueError("Expected one execution")
        path = feed_path(folder, samples[0]["binding"])
        if path.exists():
            _ordered(document(path)["samples"], evidence["samples"])
        else:
            _ordered([], evidence["samples"])
    raw = json.dumps(evidence, allow_nan=False).encode()
    if len(raw) > 65536:
        raise ValueError("Oversized input")
    path.parent.mkdir(exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        try:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
            if digest is not None and path.exists() and document(path)["payload"] != evidence["payload"]:
                raise ValueError("Conflicting statement for this artifact")
            os.replace(out.name, path)
        finally:
            Path(out.name).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watch_key")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--digest")
    mode.add_argument("--measurements", action="store_true")
    parser.add_argument("--index-check", type=Path)
    args = parser.parse_args()
    try:
        from app.services.code_intelligence.storage_runtime import _code_intelligence_root  # noqa: PLC0415

        if not re.fullmatch("[a-f0-9]{64}", args.watch_key) or (args.index_check and not args.measurements):
            raise ValueError("Invalid target")
        folder = _code_intelligence_root() / "delivery-observations" / "watches" / args.watch_key
        raw = sys.stdin.buffer.read(65537)
        if len(raw) > 65536:
            raise ValueError("Invalid input")
        evidence = json.loads(raw)
        if args.index_check:
            policy = document(folder / "policy.json")
            policy["samples"] = []
            asyncio.run(sample_index(policy, document(args.index_check)))
            evidence["samples"].extend(policy["samples"])
        publish(folder, evidence, digest=args.digest)
    except Exception:
        sys.exit("Evidence rejected. Check scope, signature and producer configuration.")


if __name__ == "__main__":
    main()
