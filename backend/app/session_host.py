"""Install the session adapters in an API or worker runtime."""

from .services.session_execution.host import SessionHost


def build_session_host() -> SessionHost:
    from .services.session import handover_pool, message_dispatch
    from .services.session.children import ended

    return SessionHost(message_dispatch, ended, handover_pool)
