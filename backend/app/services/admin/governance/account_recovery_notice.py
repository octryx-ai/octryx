"""The admin import path of the account recovery notices; ``app.services.account_recovery_notice`` owns them."""

from __future__ import annotations

from ...account_recovery_notice import notify_email_changed, notify_password_reset

__all__ = ["notify_email_changed", "notify_password_reset"]
