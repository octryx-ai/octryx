"""The SDK executes real graphs with in-memory host callbacks."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from octryx_workflow import WAIT, Edge, Halt, LoopProgress, Node, drive, next_round, select_exit


class MachineTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.start = Node("start", "start")
        self.check = Node("check", "gate")
        self.nodes = {node.id: node for node in (self.start, self.check)}
        self.edges = [Edge("begin", "start", "check"), Edge("retry", "check", "start", "loop", "retry", 1)]
        self.resolve = Mock(side_effect=lambda node, result: select_exit(self.edges, node.id, result))
        self.take = AsyncMock(side_effect=lambda edge: self.nodes[edge.target])
        self.activate = AsyncMock(return_value=WAIT)

    async def step(self, node, value, budget=1):
        return await drive(node, value, resolve=self.resolve, take=self.take, activate=self.activate,
                           max_transitions=budget)

    async def test_yield_at_boundary_then_resume_with_fresh_budget(self):
        first = await self.step(self.start, None)
        self.assertEqual((first.node, first.reason, first.transitions), (self.check, Halt.SUSPENDED, 1))
        second = await self.step(first.node, "retry")
        self.assertEqual((second.node, second.reason, second.transitions), (self.start, Halt.SUSPENDED, 1))
        self.assertEqual(self.take.await_count, 2)

    async def test_another_transition_is_blocked_before_resolving_or_writing(self):
        self.activate.return_value = "retry"
        step = await self.step(self.start, None)
        self.assertEqual((step.node, step.reason, step.transitions), (self.check, Halt.LIMIT, 1))
        self.resolve.assert_called_once_with(self.start, None)
        self.take.assert_awaited_once_with(self.edges[0])

    async def test_resume_after_limit_does_not_activate_a_node_twice(self):
        self.activate.side_effect = ["retry", WAIT]
        first = await self.step(self.start, None)
        self.assertEqual((first.reason, first.value), (Halt.LIMIT, "retry"))
        second = await self.step(first.node, first.value)
        self.assertEqual((second.reason, second.node), (Halt.SUSPENDED, self.start))
        self.assertEqual([call.args[0] for call in self.activate.await_args_list], [self.check, self.start])

    async def test_zero_budget_does_not_override_a_wait(self):
        self.assertIs((await self.step(self.start, WAIT, 0)).reason, Halt.SUSPENDED)
        self.assertIs((await self.step(self.start, None, 0)).reason, Halt.LIMIT)
        self.resolve.assert_not_called()

    async def test_missing_result_is_reported_without_taking_another_route(self):
        step = await self.step(self.check, "unmatched")
        self.assertEqual((step.reason, step.value), (Halt.NO_EXIT, "unmatched"))
        self.take.assert_not_awaited()

    async def test_paused_edge_never_activates_its_target(self):
        self.take.side_effect = None
        self.take.return_value = None
        self.assertIs((await self.step(self.start, None)).reason, Halt.SUSPENDED)
        self.activate.assert_not_awaited()

    async def test_exception_reaches_the_host_without_retry(self):
        self.take.side_effect = RuntimeError("write failed")
        with self.assertRaisesRegex(RuntimeError, "write failed"):
            await self.step(self.start, None)
        self.take.assert_awaited_once()
        self.activate.assert_not_awaited()

    def test_loop_resume_after_raising_limit(self):
        self.assertIsNone(next_round(0, 0))
        self.assertEqual(next_round(0, 1), LoopProgress(1, 2))
        self.assertIsNone(next_round(1, 1))
        self.assertIsNone(next_round(2, 1))
        self.assertEqual(next_round(1, 2), LoopProgress(2, 3))
        for invalid in (True, -1, 1.5):
            with self.assertRaises(ValueError):
                next_round(invalid, 2)
