from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

ALLOWED_CHANNEL_TYPES = {"email", "slack", "teams"}
DELIVERY_RETRY_DELAYS_SECONDS = [5, 30, 120]
