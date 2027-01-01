"""Runtime capabilities follow installed distributions, never a browser preference."""

from importlib.util import find_spec

OFFICE_AVAILABLE = find_spec("octryx_office") is not None
