"""Late, repeated or ambiguous results must not pass as current ones."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import UUID

from octryx_workflow import WAIT, Checkpoint, Delivery, Edge, EventStream, Halt, Node, drive, select_exit

CLAIM = {"run_id": "run", "key": "work#1", "token": "claim", "state_version": 3, "node_id": "work", "entry": 1}


class CheckpointTests(IsolatedAsyncioTestCase):
    def changes(self, pinned, current):
        observed = {name: value for name, value in CLAIM.items() if name != "key"}
        return Checkpoint(**CLAIM, facts={"pin": pinned}).changes(**observed, active=True, facts={"pin": current})

    def test_a_claim_without_identity_cannot_match_a_retired_claim(self):
        for field, value in (("run_id", ""), ("key", ""), ("token", ""), ("token", None),
                             ("state_version", None), ("state_version", True), ("state_version", -1)):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                Checkpoint(**{**CLAIM, field: value})

    def test_a_nested_definition_revision_is_compared_as_strictly_as_a_top_level_one(self):
        for pinned, current in (({"revision": 1}, {"revision": True}), ([{"revision": 1}], [{"revision": 1.0}]),
                                (({"revision": 0},), ({"revision": False},)), ({1: "a"}, {True: "a"})):
            with self.subTest(pinned=pinned):
                self.assertEqual(self.changes(pinned, current), ["fact:pin"])

    def test_equal_nested_facts_match_regardless_of_key_order(self):
        self.assertEqual(self.changes({"a": [1, None], "b": {"c": 2}}, {"b": {"c": 2}, "a": [1, None]}), [])
        for current in ({"a": [1]}, {"a": [1, None], "b": 1}, {"b": [1, None]}):
            self.assertEqual(self.changes({"a": [1, None]}, current), ["fact:pin"])


class ReplayTests(IsolatedAsyncioTestCase):
    async def test_an_acknowledged_event_cannot_return_at_a_later_position(self):
        send = AsyncMock()
        batch = [Delivery("one", "001", {}), Delivery("one", "003", {})]
        with self.assertRaises(ValueError):
            await EventStream(UUID(int=1), width=3).replay("001", batch, send)
        send.assert_not_awaited()


class ResumeTests(IsolatedAsyncioTestCase):
    async def test_a_suspended_step_fed_back_keeps_waiting(self):
        nodes = {key: Node(key, "step") for key in ("start", "work", "end")}
        edges = [Edge("begin", "start", "work"), Edge("finish", "work", "end")]
        for paused in (False, True):
            async def take(edge, paused=paused):
                return None if paused else nodes[edge.target]

            async def step(node, value, take=take):
                return await drive(node, value, resolve=lambda n, v: select_exit(edges, n.id, v), take=take,
                                   activate=AsyncMock(return_value=WAIT), max_transitions=1)

            with self.subTest(paused=paused):
                held = await step(nodes["start"], None)
                again = await step(held.node, held.value)
                self.assertEqual((again.reason, again.node, again.transitions), (Halt.SUSPENDED, held.node, 0))
