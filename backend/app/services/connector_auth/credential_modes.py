"""Credentials for products sharing the same sign-in protocol."""

from app.services.connector_auth.atlassian_modes import MODE_OIDC_CLIENT_CREDENTIALS as ATLASSIAN_OIDC
from app.services.connector_auth.atlassian_validation import mode_credential_fields as atlassian_mode_fields

from ..connector_auth.oidc_client_credentials import product_fields
from .atlassian_modes import SIGNINS

KindFields = dict[str, tuple[frozenset[str], frozenset[str]]]


def credentials(connector: str) -> KindFields:
    table: KindFields = {}
    for mode in SIGNINS[connector].MODES:
        required, optional = set(atlassian_mode_fields(connector, mode) or ()), set()
        if mode == ATLASSIAN_OIDC:
            oidc = product_fields(connector)
            required.add(oidc.token_url)
            optional |= {oidc.scope, oidc.audience, oidc.client_auth}
        table[mode] = (frozenset(required), frozenset(optional))
    return table
