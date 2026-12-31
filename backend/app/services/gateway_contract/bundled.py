"""Location of the stack's optional gateway."""

import os

URL_ENV = "OCTRYX_BUNDLED_LITELLM_URL"


def bundled_url() -> str:
    return os.environ.get(URL_ENV, "").strip().rstrip("/")
