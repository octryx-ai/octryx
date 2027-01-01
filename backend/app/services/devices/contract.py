"""The fixed vocabulary of remote device sessions: scopes, limits, states and reason codes."""

from __future__ import annotations

from datetime import timedelta

# The device channel's OAuth scope; its audience is in ``oauth_provider.audiences``.
SCOPE_DEVICE_CONNECT = "device:connect"
# Connector writes require individual approval. Change tools still require workflow permissions.
DEVICE_JOB_SCOPES = frozenset({"model:invoke", "knowledge:read", "knowledge:write", "workflow:read",
                               "workflow:execute", "sessions:read", "tasks:read", "read"})

# No web-session requirement; 30 days idle (each refresh rotates and extends). The absolute lifetime and the reasons
# a grant is refused are in ``login_state.device_grant``.
DEVICE_GRANT_IDLE_TIMEOUT = timedelta(days=30)

PROFILE_GOVERNED = "governed"
PROFILE_SEAT = "seat"
PROFILES = (PROFILE_GOVERNED, PROFILE_SEAT)
# The client name the policy engine sees for a device job (seat decision, model picker).
DEVICE_POLICY_CLIENT = "octryx-claude-device"
OS_VALUES = ("macos", "linux", "wsl2")
MIN_PARALLEL_JOBS = 1
MAX_PARALLEL_JOBS = 8
MAX_FOLDERS = 50
MAX_FOLDER_CHARS = 500
MAX_NAME_CHARS = 80

STATE_DENIED = "denied"
STATE_NEEDS_CONFIGURATION = "needs_configuration"
STATE_UNAUTHORIZED = "unauthorized"

REASON_DEVICE_NOT_FOUND = "device_not_found"
REASON_DEVICE_NOT_OWNER = "device_target_not_owner"
REASON_DEVICE_NAME_TAKEN = "device_name_taken"
REASON_DEVICE_NAME_INVALID = "device_name_invalid"
REASON_DEVICE_OS_INVALID = "device_os_invalid"
REASON_DEVICE_KEY_INVALID = "device_public_key_invalid"
REASON_DEVICE_FOLDERS_INVALID = "device_folders_invalid"
REASON_DEVICE_PROFILES_INVALID = "device_profiles_invalid"
REASON_DEVICE_PARALLEL_INVALID = "device_parallel_jobs_invalid"
REASON_FOLDERS_WIDENING = "device_folders_platform_cannot_add"
REASON_LOGIN_REQUIRED = "device_login_required"
REASON_TOKEN_INVALID = "device_token_invalid"
REASON_SCOPE_MISSING = "device_scope_missing"
