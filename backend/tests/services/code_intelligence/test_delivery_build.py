"""A build commit is trusted only from an exact statement signed by the operator-approved CI key."""

import base64
import io
import json

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

from app.services.code_intelligence.delivery_build import main, sign_build, verify_build

KEY = Ed25519PrivateKey.generate()
COMMIT = "a" * 40
IDENTITY = {
    "image_repository": "registry.example.com:5000/team/service",
    "digest": "sha256:" + "1" * 64,
    "source_repository": "https://git.example.com/team/service",
}
STATEMENT = {**IDENTITY, "commit": COMMIT}
UNVERIFIED = {"status": "unverified", "commit": None}


def _pem(key) -> bytes:
    return key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _signed(payload: bytes, key=KEY) -> dict:
    # Sign arbitrary bytes, so a rejection proves the payload check and not the signature check.
    return {"payload": _b64(payload), "signature": _b64(key.sign(payload))}


def _verify(record, **changes) -> dict:
    return verify_build(record, **{"public_key_pem": _pem(KEY), **IDENTITY, **changes})


def test_produced_record_verifies_and_has_only_the_wire_fields():
    record = sign_build(KEY, **STATEMENT)
    assert record.keys() == {"payload", "signature"}
    assert json.loads(base64.b64decode(record["payload"])) == STATEMENT
    assert _verify(json.loads(json.dumps(record))) == {"status": "verified", "commit": COMMIT}


def test_signature_covers_exact_bytes_so_other_json_formatting_is_accepted():
    payload = json.dumps(STATEMENT, indent=2).encode()
    assert _verify(_signed(payload)) == {"status": "verified", "commit": COMMIT}


@pytest.mark.parametrize("changes", [
    {"image_repository": "registry.example.com:5000/team/other"},
    {"image_repository": "registry.example.com/team/service"},
    {"digest": "sha256:" + "2" * 64},
    {"digest": "SHA256:" + "1" * 64},
    {"source_repository": "https://git.example.com/other/service"},
    {"source_repository": "https://git.example.com/team/service/"},
    {"source_repository": None},
])
def test_wrong_expected_identity_is_unverified(changes):
    assert _verify(sign_build(KEY, **STATEMENT), **changes) == UNVERIFIED


def test_record_signed_by_another_key_is_unverified():
    other = Ed25519PrivateKey.generate()
    record = sign_build(other, **STATEMENT)
    assert _verify(record) == UNVERIFIED
    assert _verify(record, public_key_pem=_pem(other))["status"] == "verified"


def test_record_cannot_supply_its_own_key():
    other = Ed25519PrivateKey.generate()
    record = sign_build(other, **STATEMENT)
    assert _verify({**record, "public_key_pem": _pem(other).decode()}) == UNVERIFIED
    payload = json.dumps({**STATEMENT, "public_key": _pem(other).decode()}).encode()
    assert _verify(_signed(payload, other)) == UNVERIFIED


def test_changed_payload_or_signature_is_unverified():
    record = sign_build(KEY, **STATEMENT)
    changed = json.dumps({**STATEMENT, "commit": "b" * 40}, sort_keys=True, separators=(",", ":")).encode()
    assert _verify({**record, "payload": _b64(changed)}) == UNVERIFIED
    signature = bytearray(base64.b64decode(record["signature"]))
    signature[0] ^= 1
    assert _verify({**record, "signature": _b64(bytes(signature))}) == UNVERIFIED
    assert _verify({**record, "signature": _b64(bytes(signature[:-1]))}) == UNVERIFIED


@pytest.mark.parametrize("statement", [
    {**STATEMENT, "commit": "A" * 40},
    {**STATEMENT, "commit": "a" * 39},
    {**STATEMENT, "commit": "a" * 40 + "\n"},
    {**STATEMENT, "commit": "a" * 64},
    {**STATEMENT, "commit": None},
    {**STATEMENT, "commit": [COMMIT]},
    {**STATEMENT, "extra": "value"},
    IDENTITY,
    [STATEMENT],
    None,
])
def test_signed_but_malformed_statement_is_unverified(statement):
    assert _verify(_signed(json.dumps(statement).encode())) == UNVERIFIED


@pytest.mark.parametrize(("field", "value"), [
    ("digest", "sha256:" + "A" * 64),
    ("digest", "sha256:" + "1" * 63),
    ("digest", "1" * 64),
    ("image_repository", "registry.example.com/team/service:latest"),
    ("image_repository", "registry.example.com/team/service@sha256:" + "1" * 64),
    ("image_repository", "registry.example.com/Team/service"),
    ("image_repository", ""),
    ("image_repository", "a" * 256),
    ("source_repository", "https://user:secret@git.example.com/team/service"),
    ("source_repository", " team/service"),
    ("source_repository", "team/s\u0435rvice"),
    ("source_repository", "a" * 513),
])
def test_ambiguous_identity_is_refused_even_when_both_sides_agree(field, value):
    payload = json.dumps({**STATEMENT, field: value}).encode()
    assert _verify(_signed(payload), **{field: value}) == UNVERIFIED
    with pytest.raises(ValueError, match=field):
        sign_build(KEY, **{**STATEMENT, field: value})


@pytest.mark.parametrize("payload", [
    json.dumps(STATEMENT).replace("{", '{"commit": "' + "b" * 40 + '", ', 1).encode(),
    json.dumps(STATEMENT).replace("{", '{"\\u0063ommit": "' + COMMIT + '", ', 1).encode(),
    json.dumps(STATEMENT).encode("utf-16"),
    b"\xef\xbb\xbf" + json.dumps(STATEMENT).encode(),
    json.dumps(STATEMENT).encode() + b" {}",
    json.dumps(STATEMENT).encode() + b" " * 2048,
    b"[" * 2048,
    b"\xff",
    b"",
], ids=["duplicate", "escaped-duplicate", "utf16", "bom", "trailing", "oversized", "nested", "not-utf8", "empty"])
def test_signed_but_ambiguous_payload_is_unverified(payload):
    assert _verify(_signed(payload)) == UNVERIFIED


def test_noncanonical_base64_is_unverified():
    record = sign_build(KEY, **STATEMENT)
    signature = record["signature"]
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    # A 64-byte signature leaves four unused bits in the last character before the padding.
    loose = signature[:-3] + alphabet[alphabet.index(signature[-3]) + 1] + "=="
    assert base64.b64decode(loose) == base64.b64decode(signature)
    for value in (loose, signature + "\n", signature.rstrip("="), " " + signature, "\u00e9" * 88):
        assert _verify({**record, "signature": value}) == UNVERIFIED


@pytest.mark.parametrize("record", [
    None, [], {}, {"payload": "e30="}, {"payload": 1, "signature": 2}, {"payload": b"e30=", "signature": None},
])
def test_malformed_record_is_unverified(record):
    assert _verify(record) == UNVERIFIED


def test_unusable_operator_key_is_unverified():
    record = sign_build(KEY, **STATEMENT)
    private_pem = KEY.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    wrong_type = _pem(ec.generate_private_key(ec.SECP256R1()))
    for pem in (b"", b"not a key", private_pem, wrong_type, _pem(KEY) * 2, _pem(KEY) + b"\n" * 4096, None):
        assert _verify(record, public_key_pem=pem) == UNVERIFIED


def test_producer_refuses_bad_commit_and_other_key_types():
    with pytest.raises(ValueError, match="commit"):
        sign_build(KEY, **{**STATEMENT, "commit": "main"})
    with pytest.raises(TypeError):
        sign_build(ec.generate_private_key(ec.SECP256R1()), **STATEMENT)


def _run_command(monkeypatch, key, **changes):
    pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    options = [part for name, value in {**STATEMENT, **changes}.items()
               for part in ("--" + name.replace("_", "-"), value)]
    monkeypatch.setattr("sys.argv", ["delivery_build", *options])
    monkeypatch.setattr("sys.stdin", io.TextIOWrapper(io.BytesIO(pem)))
    main()


def test_ci_command_prints_a_record_that_verifies(monkeypatch, capsys):
    _run_command(monkeypatch, KEY)
    assert _verify(json.loads(capsys.readouterr().out)) == {"status": "verified", "commit": COMMIT}


@pytest.mark.parametrize(("key", "changes"), [
    (KEY, {"commit": "main"}), (ec.generate_private_key(ec.SECP256R1()), {}),
])
def test_ci_command_refuses_bad_input_without_a_record(monkeypatch, capsys, key, changes):
    with pytest.raises(SystemExit, match="Build not signed"):
        _run_command(monkeypatch, key, **changes)
    assert capsys.readouterr().out == ""
