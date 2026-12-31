"""Verify signed CI statements using an operator-selected public key, independent of the record."""

from __future__ import annotations

import argparse
import base64
import json
import re
import sys

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key, load_pem_public_key

_MAX_PAYLOAD_BYTES = 2048
_MAX_PEM_BYTES = 4096
_SIGNATURE_BYTES = 64
_RECORD_KEYS = {"payload", "signature"}

_IMAGE_PART = r"[a-z0-9]+(?:[._-]+[a-z0-9]+)*"
# Maximum length and full-match pattern per field. An image repository carries neither tag nor digest;
# a source repository excludes "@", so an address with embedded credentials is refused.
_FIELDS = {
    "image_repository": (255, re.compile(rf"(?:{_IMAGE_PART}(?::[0-9]{{1,5}})?/)?{_IMAGE_PART}(?:/{_IMAGE_PART})*")),
    "digest": (71, re.compile(r"sha256:[0-9a-f]{64}")),
    "source_repository": (512, re.compile(r"[A-Za-z0-9][A-Za-z0-9._~:/-]*")),
    "commit": (40, re.compile(r"[0-9a-f]{40}")),
}


def _check_fields(fields: object) -> dict[str, str]:
    # Return the statement when it has exactly the expected, well-formed string fields.
    if not isinstance(fields, dict) or fields.keys() != _FIELDS.keys():
        raise ValueError("Unexpected build statement fields")
    for name, (max_length, pattern) in _FIELDS.items():
        value = fields[name]
        if not isinstance(value, str) or len(value) > max_length or not pattern.fullmatch(value):
            raise ValueError(f"Invalid build statement field: {name}")
    return fields


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate key in build statement")
    return result


def _decode_base64(value: object, max_bytes: int) -> bytes:
    # Decode bounded standard base64, accepting only its one canonical spelling.
    if not isinstance(value, str) or len(value) > 4 * ((max_bytes + 2) // 3):
        raise ValueError("Invalid base64 field")
    decoded = base64.b64decode(value, validate=True)
    if len(decoded) > max_bytes or base64.b64encode(decoded).decode("ascii") != value:
        raise ValueError("Invalid base64 field")
    return decoded


def _load_public_key(pem: bytes) -> Ed25519PublicKey:
    if not isinstance(pem, bytes) or len(pem) > _MAX_PEM_BYTES or pem.count(b"-----BEGIN ") != 1:
        raise ValueError("Expected exactly one PEM public key")
    key = load_pem_public_key(pem)
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError("Expected an Ed25519 public key")
    return key


def verify_build(
    record: dict, *, public_key_pem: bytes, image_repository: str, digest: str, source_repository: str,
) -> dict:
    # Return the signed commit only when signature, image, digest and source all match.
    # Every failure, including an unusable operator key, yields the same unverified result.
    try:
        if not isinstance(record, dict) or record.keys() != _RECORD_KEYS:
            raise ValueError("Unexpected build record fields")
        payload = _decode_base64(record["payload"], _MAX_PAYLOAD_BYTES)
        signature = _decode_base64(record["signature"], _SIGNATURE_BYTES)
        # Authenticate the exact bytes before interpreting them.
        _load_public_key(public_key_pem).verify(signature, payload)
        statement = _check_fields(json.loads(payload.decode("utf-8"), object_pairs_hook=_unique_object))
        expected = {
            "image_repository": image_repository, "digest": digest, "source_repository": source_repository,
        }
        if any(statement[name] != value for name, value in expected.items()):
            raise ValueError("Build statement is for another identity")
    except (InvalidSignature, UnsupportedAlgorithm, ValueError, RecursionError):
        return {"status": "unverified", "commit": None}
    return {"status": "verified", "commit": statement["commit"]}


def sign_build(
    private_key: Ed25519PrivateKey, *, image_repository: str, digest: str, source_repository: str, commit: str,
) -> dict[str, str]:
    if not isinstance(private_key, Ed25519PrivateKey):
        raise TypeError("Expected an Ed25519 private key")
    statement = _check_fields({
        "image_repository": image_repository,
        "digest": digest,
        "source_repository": source_repository,
        "commit": commit,
    })
    payload = json.dumps(statement, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "payload": base64.b64encode(payload).decode("ascii"),
        "signature": base64.b64encode(private_key.sign(payload)).decode("ascii"),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Sign the source commit of one pushed image digest with the unencrypted PEM key on stdin.",
    )
    for name in _FIELDS:
        parser.add_argument("--" + name.replace("_", "-"), required=True)
    statement = vars(parser.parse_args())
    try:
        key = load_pem_private_key(sys.stdin.buffer.read(_MAX_PEM_BYTES), password=None)
        record = sign_build(key, **statement)
    except (TypeError, ValueError, UnsupportedAlgorithm):
        sys.exit("Build not signed. Check the Ed25519 key and the statement fields.")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
