from app.services.session_contracts.live_stream import session_stream_manager


async def clear_run_tracking(session_id: str) -> None:
    async with session_stream_manager._lock:
        session_stream_manager._active_run_tracking.pop(session_id, None)
