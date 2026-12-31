"""Stores a notification and queues its outbound deliveries in the caller's transaction; sending them is
``notification_delivery``'s job. Any service may use this package, so it imports only database and leaf modules."""

from .best_effort import queue_best_effort
from .preferences import delivery_allowed_by_preferences, notification_preferences
from .queueing import enqueue_outbound_notification_deliveries, enqueue_project_notification_deliveries
from .rendering import TEMPLATE_ENV, render_template, select_template
from .store import create_notification

__all__ = [
    "TEMPLATE_ENV",
    "create_notification",
    "delivery_allowed_by_preferences",
    "enqueue_outbound_notification_deliveries",
    "enqueue_project_notification_deliveries",
    "notification_preferences",
    "queue_best_effort",
    "render_template",
    "select_template",
]
