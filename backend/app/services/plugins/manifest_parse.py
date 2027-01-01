"""Decoding ``octryx-plugin.yaml``; the plugin SDK checks the decoded data."""

from __future__ import annotations

import yaml
from octryx_plugins.manifest import MANIFEST_FILE, Manifest, ManifestError, issue
from octryx_plugins.manifest_parse import parse_manifest as parse_decoded_manifest


def parse_manifest(text: str) -> Manifest:
    try:
        raw = yaml.safe_load(text)
    except (yaml.YAMLError, ValueError) as error:  # ValueError: a scalar YAML resolves but Python cannot build
        raise ManifestError([issue("manifest_yaml_invalid", f"{MANIFEST_FILE} is not valid YAML: {error}")]) from None
    return parse_decoded_manifest(raw)


__all__ = ["parse_manifest"]
