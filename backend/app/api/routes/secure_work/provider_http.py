"""Every installed work router must enforce the same workspace scope as built-in routes."""

from ._secure_work_scope import require_secure_work_scope

__all__ = ["require_secure_work_scope"]
