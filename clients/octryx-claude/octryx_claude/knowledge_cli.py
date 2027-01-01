"""Upload an original document through the Workspace Knowledge API."""

from __future__ import annotations

import argparse
import getpass
import hashlib
import json
import mimetypes
import sys
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

import httpx


def add_parser(sub: argparse._SubParsersAction) -> None:
    knowledge = sub.add_parser("knowledge", help="manage Workspace Knowledge")
    upload = knowledge.add_subparsers(dest="action", required=True).add_parser("upload", help="submit an original file")
    upload.add_argument("file", type=Path)
    upload.add_argument("--base-url", required=True, help="HTTPS origin of the Octryx installation")
    upload.add_argument("--workspace", required=True, type=UUID)
    upload.add_argument("--source-key", required=True)
    upload.add_argument("--title")
    upload.add_argument("--products", help="comma-separated product keys")
    upload.add_argument("--version", help="subject version, requires --products")
    upload.add_argument("--key-stdin", action="store_true", help="read the Workspace API key from standard input")


def _fail(code: str) -> int:
    print(code, file=sys.stderr)
    return 1


def upload(args: argparse.Namespace) -> int:
    try:
        origin = urlsplit(args.base_url)
        if (
            origin.scheme != "https"
            or not origin.hostname
            or origin.username is not None
            or origin.path not in ("", "/")
            or origin.query
            or origin.fragment
            or "\\" in args.base_url
        ):
            return _fail("invalid_https_origin")
        if args.version and not args.products:
            return _fail("version_requires_products")
        url = f"https://{origin.netloc}/api/v1/workspaces/{args.workspace}/knowledge/sources"
        fields = {"source_key": args.source_key, "display_title": args.title or args.file.name}
        if args.products:
            fields["products"] = args.products
        if args.version:
            fields["version"] = args.version
        key = (sys.stdin.readline() if args.key_stdin else getpass.getpass("Workspace API key: ")).strip()
        if not key or not key.isascii() or not key.isprintable():
            return _fail("invalid_api_key")
        media = mimetypes.guess_type(args.file.name)[0] or "application/octet-stream"
        with args.file.open("rb") as stream, httpx.Client(timeout=180, follow_redirects=False) as client:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
            size = stream.seek(0, 2)
            stream.seek(0)
            response = client.post(
                url, headers={"X-API-Key": key}, data=fields, files={"file": (args.file.name, stream, media)}
            )
        if response.status_code != 201:
            return _fail(f"upload_http_{response.status_code}")
        result = response.json()
        if (
            not isinstance(result, dict)
            or result.get("content_sha256") != digest
            or result.get("byte_size") != size
            or result.get("workspace_id") != str(args.workspace)
            or result.get("source_key") != args.source_key
        ):
            return _fail("upload_receipt_mismatch")
        receipt = {
            field: result[field] for field in ("revision_id", "created", "projection", "byte_size", "content_sha256")
        }
        print(json.dumps(receipt))
        return 0
    except (httpx.HTTPError, httpx.InvalidURL, OSError, EOFError, ValueError, KeyError):
        return _fail("knowledge_upload_failed")
