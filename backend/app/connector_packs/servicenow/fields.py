from __future__ import annotations

from app.services.connector_auth.servicenow import AUTH_MODES as SERVICENOW_AUTH_MODES
from app.services.connector_auth.servicenow import MODE_OIDC_CLIENT_CREDENTIALS as SERVICENOW_OIDC
from app.services.connector_auth.servicenow import OIDC_FIELDS as SERVICENOW_OIDC_FIELDS
from app.services.connector_auth.servicenow import mode_credential_fields as servicenow_mode_fields
from app.services.servicenow_record_limit import (
    GROUPS_FIELD,
    MODE_FIELD,
    SERVICES_FIELD,
    normalize_entries,
    normalize_mode,
)


def credentials():
    oidc = SERVICENOW_OIDC_FIELDS
    return {mode: (frozenset(servicenow_mode_fields(mode) or ()),
                   frozenset({oidc.scope, oidc.audience, oidc.client_auth}) if mode == SERVICENOW_OIDC else frozenset())
            for mode in SERVICENOW_AUTH_MODES}


def validate(name, value):
    if name == MODE_FIELD:
        normalize_mode(value)
    elif name in (GROUPS_FIELD, SERVICES_FIELD):
        normalize_entries(value, field=name)
