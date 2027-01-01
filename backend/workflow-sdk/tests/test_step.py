from dataclasses import FrozenInstanceError, replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from octryx_workflow import AgentStep, Location, StepExecutor, TurnHandle, TurnRefused, TurnSubmitted, execute


class AgentStepTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.step = AgentStep(run_id="run", node_id="node", entry=2, session_id="thread")
        self.executor = AsyncMock(spec=StepExecutor)
        self.executor.bind.return_value = None
        self.handle = TurnHandle(session_id="thread", job_id="job", turn_id="turn", engine="example",
                                 location=Location.DEVICE)
        self.executor.start.return_value = self.handle

    async def test_the_executor_is_bound_before_the_turn_starts(self):
        order = []
        self.executor.bind.side_effect = lambda step: order.append(("bind", step))
        self.executor.start.side_effect = lambda request: order.append(("start", request)) or self.handle
        result = await execute(self.step, self.executor, prompt="private", idempotency_key="key",
                               resume_session_id="earlier")
        self.assertIs(result, self.handle)
        self.assertEqual(order, [("bind", self.step), ("start", self.step.request(
            prompt="private", idempotency_key="key", resume_session_id="earlier"))])

    async def test_a_step_owned_elsewhere_never_starts(self):
        self.executor.bind.return_value = refusal = TurnRefused("step_superseded")
        self.assertIs(await execute(self.step, self.executor, prompt="p", idempotency_key="key"), refusal)
        self.executor.start.assert_not_awaited()

    async def test_a_submission_without_a_bound_runner_is_accepted_for_its_own_thread_only(self):
        self.executor.start.return_value = submitted = TurnSubmitted("thread")
        self.assertIs(await execute(self.step, self.executor, prompt="p", idempotency_key="key"), submitted)
        self.executor.start.return_value = TurnSubmitted("other")
        with self.assertRaises(ValueError):
            await execute(self.step, self.executor, prompt="p", idempotency_key="key")

    def test_a_step_is_an_immutable_complete_address(self):
        for name in ("run_id", "node_id", "session_id"):
            with self.assertRaises(ValueError):
                replace(self.step, **{name: ""})
        for entry in (-1, True, None):
            with self.assertRaises(ValueError):
                replace(self.step, entry=entry)
        with self.assertRaises(FrozenInstanceError):
            self.step.entry = 3
        with self.assertRaises(ValueError):
            TurnSubmitted("")
