from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from octryx_workflow import Location, Runtime, TurnHandle, TurnRefused, TurnRequest, dispatch


class RuntimeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.runtime = AsyncMock(spec=Runtime)
        self.request = TurnRequest(run_id="run", node_id="step", entry=1, session_id="thread",
                                   idempotency_key="key", prompt="private text")
        self.handle = TurnHandle(session_id="thread", job_id="job", turn_id="turn",
                                 engine="example", location=Location.SERVER)
        self.runtime.start.return_value = self.handle

    async def test_fresh_and_resumed_requests_are_forwarded_without_logging_content(self):
        for resume in ("", "private-session"):
            request = replace(self.request, resume_session_id=resume)
            self.assertNotIn("private", repr(request))
            self.assertIs(await dispatch(self.runtime, request), self.handle)
            self.runtime.start.assert_awaited_with(request)

    async def test_refusal_is_returned_without_retry(self):
        refusal = TurnRefused("offline")
        self.runtime.start.return_value = refusal
        self.assertIs(await dispatch(self.runtime, self.request), refusal)
        self.runtime.start.assert_awaited_once()

    async def test_unknown_outcome_is_not_retried(self):
        self.runtime.start.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            await dispatch(self.runtime, self.request)
        self.runtime.start.assert_awaited_once()

    async def test_wrong_session_is_rejected(self):
        self.runtime.start.return_value = replace(self.handle, session_id="other")
        with self.assertRaises(ValueError):
            await dispatch(self.runtime, self.request)

    def test_incomplete_addresses_and_invalid_entry_are_rejected(self):
        for field in ("session_id", "job_id", "turn_id", "engine"):
            with self.assertRaises(ValueError):
                replace(self.handle, **{field: ""})
        with self.assertRaises(ValueError):
            replace(self.request, entry=-1)
        with self.assertRaises(ValueError):
            replace(self.request, idempotency_key="")
